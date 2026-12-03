import type {
  DashboardResponse,
  LogAssessment,
  LogDetailResponse,
  LogEvent,
  LogTemplate,
  LogVolumeBucket,
  Priority,
  RankedLogRow,
  ReportScope,
  SourceOptions,
} from "../types/logs.dto";

interface LogSample {
  template: LogTemplate;
  assessment: LogAssessment;
  counts: number[];
}

function sample(
  id: string,
  service: string,
  pattern: string,
  priority: Priority,
  reason: string,
  counts: number[],
): LogSample {
  return {
    template: { id, service, normalizedPattern: pattern, logStream: "stdout" },
    assessment: {
      id: "assessment-" + id,
      templateId: id,
      priority,
      reason,
      modelVersion: "demo-model-1",
      scoringSetVersion: 2,
      score: null,
      confidence: null,
    },
    counts,
  };
}

const samples: LogSample[] = [
  sample(
    "payments",
    "payment-api",
    "All critical service replicas unavailable",
    "P1",
    "Demo rule matched a critical availability event.",
    [0, 0, 0, 0, 0, 2, 12, 31, 40, 28, 10, 3],
  ),
  sample(
    "auth",
    "auth-gateway",
    "Upstream connection refused",
    "P2",
    "Repeated upstream connection failures.",
    [0, 3, 1, 3, 5, 10, 15, 22, 25, 14, 7, 2],
  ),
  sample(
    "orders-timeout",
    "order-service",
    "Database query timed out",
    "P2",
    "Repeated database timeouts in the sample window.",
    [2, 3, 2, 4, 2, 3, 6, 9, 14, 12, 7, 4],
  ),
  sample(
    "orders-retry",
    "order-service",
    "Queue retry scheduled",
    "P3",
    "A recoverable retry was recorded.",
    [2, 5, 3, 6, 7, 5, 7, 12, 10, 4, 6, 4],
  ),
  sample(
    "health",
    "payment-api",
    "Health check completed",
    "P4",
    "Successful health check event.",
    [15, 22, 17, 25, 19, 19, 20, 24, 22, 25, 27, 21],
  ),
];

export const defaultReportScopeMock: ReportScope = {
  from: "2026-11-27T09:00:00Z",
  to: "2026-11-27T10:00:00Z",
};
const start = Date.parse(defaultReportScopeMock.from);
const intervalSeconds = 300;
const iso = (time: number) => new Date(time).toISOString();

function expand({ template, assessment, counts }: LogSample): LogEvent[] {
  return counts.flatMap((count, slot) =>
    Array.from({ length: count }, (_, index) => {
      const replica = (index % 3) + 1;
      const staging = replica === 3;
      const { id, logStream, service, normalizedPattern } = template;
      const offset =
        slot * intervalSeconds +
        Math.floor(((index + 1) * intervalSeconds) / (count + 1));
      return {
        id: [id, slot, index + 1].join("-"),
        templateId: id,
        assessmentId: assessment.id,
        timestamp: iso(start + offset * 1000),
        originalText: normalizedPattern,
        source: {
          cluster: staging ? "eks-staging" : "eks-production",
          namespace: staging
            ? "sandbox"
            : service === "order-service"
              ? "fulfillment"
              : "commerce",
          node: staging ? "staging-node-01" : "production-node-0" + replica,
          pod: service + "-" + replica,
          container: service,
          service,
          logStream,
        },
      };
    }),
  );
}

export const logTemplatesMock: LogTemplate[] = samples.map(
  ({ template }) => template,
);
const previousPaymentAssessment: LogAssessment = {
  ...samples[0].assessment,
  id: "assessment-payments-v1",
  scoringSetVersion: 1,
};

export const logAssessmentsMock: LogAssessment[] = [
  ...samples.map(({ assessment }) => assessment),
  previousPaymentAssessment,
];

const hourlyGroups = samples.map((sample) =>
  expand(sample).map((event, index) =>
    event.templateId === previousPaymentAssessment.templateId && index < 2
      ? { ...event, assessmentId: previousPaymentAssessment.id }
      : event,
  ),
);
const hourlyEvents = hourlyGroups.flat();

export const logEventsMock: LogEvent[] = [
  ...[61, 35, 18, 2].flatMap((days) =>
    hourlyEvents
      .filter((_, index) => index % 8 === 0)
      .map((event) => ({
        ...event,
        id: event.id + "-history-" + days,
        timestamp: iso(Date.parse(event.timestamp) - days * 86_400_000),
      })),
  ),
  ...hourlyEvents,
].sort((first, second) => first.timestamp.localeCompare(second.timestamp));

const rankedRows: RankedLogRow[] = samples.map(
  ({ template, assessment }, index) => {
    const events = hourlyGroups[index];
    return {
      template,
      priority: assessment.priority,
      firstObservedAt: events[0].timestamp,
      lastObservedAt: events[events.length - 1].timestamp,
      eventCount: events.length,
      eventsPerMinute: events.length / 60,
    };
  },
);

const buckets: LogVolumeBucket[] = Array.from({ length: 12 }, (_, index) => {
  const counts: Record<Priority, number> = { P1: 0, P2: 0, P3: 0, P4: 0 };
  for (const sample of samples)
    counts[sample.assessment.priority] += sample.counts[index];
  return { startAt: iso(start + index * intervalSeconds * 1000), counts };
});

function options(field: keyof LogEvent["source"]): string[] {
  return [...new Set(hourlyEvents.map((event) => event.source[field]))].sort();
}

const sourceOptions: SourceOptions = {
  clusters: options("cluster"),
  namespaces: options("namespace"),
  nodes: options("node"),
  pods: options("pod"),
  containers: options("container"),
  services: options("service"),
};

export const dashboardMock: DashboardResponse = {
  scope: defaultReportScopeMock,
  metrics: {
    matchingEvents: hourlyEvents.length,
    criticalPatterns: rankedRows.filter((row) => row.priority === "P1").length,
    highPriorityPatterns: rankedRows.filter((row) => row.priority === "P2")
      .length,
    reportingServices: sourceOptions.services.length,
  },
  intervalSeconds,
  buckets,
  ranked: { items: rankedRows, page: 1, pageSize: 5, total: rankedRows.length },
  sourceOptions,
};

export const logDetailsMock: LogDetailResponse[] = rankedRows.map(
  (row, index) => {
    const events = hourlyGroups[index].slice(0, 25);
    const assessmentIds = new Set(events.map((event) => event.assessmentId));
    return {
      template: row.template,
      row,
      assessments: logAssessmentsMock.filter(({ id }) => assessmentIds.has(id)),
      events: { items: events, page: 1, pageSize: 25, total: row.eventCount },
    };
  },
);
