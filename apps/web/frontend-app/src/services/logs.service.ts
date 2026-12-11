import { config } from "../lib/config";
import { ApiError, httpClient } from "../lib/http-client";
import { simulateNetworkDelay } from "../lib/mock-utils";
import { readLogFixtures } from "../mocks/mock-store";
import type {
  DashboardRequest,
  DashboardResponse,
  LogDetailRequest,
  LogDetailResponse,
  LogEvent,
  LogVolumeBucket,
  Priority,
  RankedLogRow,
  ReportScope,
  SourceOptions,
} from "../types/logs.dto";
import { missing, paginate, withQuery } from "./read-utils";
import { requireMockWorkspace } from "./write-utils";

const ranks: (Priority | "unassessed")[] = ["P1", "P2", "P3", "P4"];
const sourceKeys = [
  "cluster",
  "namespace",
  "node",
  "pod",
  "container",
] as const;

export function defaultReportRange(): Pick<ReportScope, "from" | "to"> {
  if (config.useMocks) return readLogFixtures().scope;
  const end = Math.floor(Date.now() / 60_000) * 60_000;
  return {
    from: new Date(end - 3_600_000).toISOString(),
    to: new Date(end).toISOString(),
  };
}

export function selectMockReport(scope: ReportScope) {
  const from = Date.parse(scope.from);
  const to = Date.parse(scope.to);
  if (
    !(from < to) ||
    !scope.from.endsWith("Z") ||
    !scope.to.endsWith("Z") ||
    (scope.priority && !([...ranks, "unassessed"] as string[]).includes(scope.priority)) ||
    (scope.minEventsPerMinute !== undefined &&
      (!Number.isFinite(scope.minEventsPerMinute) ||
        scope.minEventsPerMinute < 0))
  ) {
    throw new ApiError(422, {
      code: "INVALID_SCOPE",
      message: "Choose a valid UTC time range, priority and event rate.",
    });
  }

  const { events, templates, assessments } = readLogFixtures();
  const byAssessment = new Map(assessments.map((item) => [item.id, item]));
  const priorityOf = (event: LogEvent) =>
    byAssessment.get(event.assessmentId ?? "")!.priority;
  let sources = events;
  const sourceOptions: SourceOptions = {
    clusters: [],
    namespaces: [],
    nodes: [],
    pods: [],
    containers: [],
    services: [...new Set(events.map((event) => event.source.service))].sort(),
  };
  for (const key of sourceKeys) {
    sourceOptions[`${key}s`] = [
      ...new Set(sources.map((event) => event.source[key])),
    ].sort();
    if (scope[key])
      sources = sources.filter((event) => event.source[key] === scope[key]);
  }
  const query = scope.search?.trim().toLowerCase();
  const matching = sources.filter((event) => {
    const time = Date.parse(event.timestamp);
    return (
      time >= from &&
      time < to &&
      (!scope.service || event.source.service === scope.service) &&
      (!scope.priority || priorityOf(event) === scope.priority)
    );
  });
  const groups = templates.flatMap((template) => {
    const patternMatches =
      !query || template.normalizedPattern.toLowerCase().includes(query);
    const events = matching.filter(
      (event) =>
        event.templateId === template.id &&
        (patternMatches || event.originalText.toLowerCase().includes(query)),
    );
    const eventsPerMinute = events.length / ((to - from) / 60_000);
    if (!events.length || eventsPerMinute < (scope.minEventsPerMinute ?? 0))
      return [];
    const row: RankedLogRow = {
      template,
      eventCount: events.length,
      eventsPerMinute,
      firstObservedAt: events[0].timestamp,
      lastObservedAt: events[events.length - 1].timestamp,
      priority: ranks.find((priority) =>
        events.some((event) => priorityOf(event) === priority),
      )!,
    };
    return [{ row, events }];
  });
  groups.sort(
    (a, b) =>
      ranks.indexOf(a.row.priority) - ranks.indexOf(b.row.priority) ||
      b.row.eventCount - a.row.eventCount ||
      a.row.template.id.localeCompare(b.row.template.id),
  );
  return {
    from,
    to,
    groups,
    templates,
    assessments,
    priorityOf,
    sourceOptions,
  };
}

export async function getDashboard({
  page,
  pageSize,
  ...scope
}: DashboardRequest): Promise<DashboardResponse> {
  if (!config.useMocks)
    return httpClient.get(
      withQuery("/dashboard", { ...scope, page, pageSize }),
    );
  await simulateNetworkDelay();
  requireMockWorkspace();
  const { from, to, groups, priorityOf, sourceOptions } =
    selectMockReport(scope);
  const rows = groups.map((group) => group.row);
  const secondsPerDay = 86_400;
  const targetInterval = (to - from) / 1000 / 24;
  const intervalSeconds =
    [
      60, 300, 900, 1800, 3600, 10800, 21600, 43200, 86400, 259200, 604800,
      2592000,
    ].find((seconds) => seconds >= targetInterval) ??
    Math.ceil(targetInterval / secondsPerDay) * secondsPerDay;
  const intervalMs = intervalSeconds * 1000;
  const buckets: LogVolumeBucket[] = Array.from(
    { length: Math.ceil((to - from) / intervalMs) },
    (_, index) => ({
      startAt: new Date(from + index * intervalMs).toISOString(),
      counts: { P1: 0, P2: 0, P3: 0, P4: 0 },
    }),
  );
  for (const { events } of groups) {
    for (const event of events) {
      buckets[Math.floor((Date.parse(event.timestamp) - from) / intervalMs)]
        .counts[priorityOf(event)]++;
    }
  }
  return {
    scope,
    intervalSeconds,
    buckets,
    sourceOptions,
    metrics: {
      matchingEvents: rows.reduce((sum, row) => sum + row.eventCount, 0),
      criticalPatterns: rows.filter((row) => row.priority === "P1").length,
      highPriorityPatterns: rows.filter((row) => row.priority === "P2").length,
      reportingServices: new Set(rows.map((row) => row.template.service)).size,
    },
    ranked: paginate(rows, { page, pageSize }),
  };
}

export async function getLogDetail({
  templateId,
  page,
  pageSize,
  ...scope
}: LogDetailRequest): Promise<LogDetailResponse> {
  if (!config.useMocks)
    return httpClient.get(
      withQuery("/templates/" + encodeURIComponent(templateId), {
        ...scope,
        page,
        pageSize,
      }),
    );
  await simulateNetworkDelay();
  requireMockWorkspace();
  const { groups, templates, assessments } = selectMockReport(scope);
  const template =
    templates.find((item) => item.id === templateId) ?? missing("Log pattern");
  const group = groups.find((item) => item.row.template.id === templateId);
  const events = paginate(group?.events ?? [], { page, pageSize });
  const assessmentIds = new Set(
    events.items.map((event) => event.assessmentId),
  );
  return {
    template,
    row: group?.row ?? null,
    events,
    assessments: assessments.filter((item) => assessmentIds.has(item.id)),
  };
}
