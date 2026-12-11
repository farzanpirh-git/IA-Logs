import type {
  EntityId,
  PageRequest,
  PaginatedResponse,
  UtcDateTime,
} from "./common.dto";

export type Priority = "P1" | "P2" | "P3" | "P4";

export type AssessmentState = "assessed" | "unassessed" | "mixed";
export type PriorityFilter = Priority | "unassessed";
export interface InvestigationSuggestion {
  priority: "P2";
  label: string;
  ruleId: string;
  source: string;
  backend: string;
  reason: string;
  customerImpact: "unknown";
  rootCause: "unknown";
}

export interface LogSource {
  cluster: string;
  namespace: string;
  node: string;
  pod: string;
  container: string;
  service: string;
  logStream: string;
}

export interface ReportScope {
  /** Inclusive start and exclusive end, with from strictly before to. */
  from: UtcDateTime;
  to: UtcDateTime;
  cluster?: string;
  namespace?: string;
  node?: string;
  pod?: string;
  container?: string;
  service?: string;
  priority?: PriorityFilter;
  minEventsPerMinute?: number;
  search?: string;
}

export interface LogTemplate {
  id: EntityId;
  service: string;
  logStream: string;
  normalizedPattern: string;
}

export interface LogAssessment {
  id: EntityId;
  templateId: EntityId;
  priority: Priority;
  provisional?: boolean;
  assessmentState?: AssessmentState;
  reason: string | null;
  modelVersion: string;
  scoringSetVersion: number;
  score: number | null;
  /** Between 0 and 1 inclusive when available. */
  confidence: number | null;
}

export interface LogEvent {
  id: EntityId;
  templateId: EntityId;
  assessmentId?: EntityId;
  finalPriority?: PriorityFilter;
  timestamp: UtcDateTime;
  originalText: string;
  source: LogSource;
  investigationSuggestion?: InvestigationSuggestion | null;
}

export interface RankedLogRow {
  template: LogTemplate;
  /** Final priority among matching events; Unassessed is distinct from P4. */
  priority: PriorityFilter;
  finalReason?: string;
  provisional?: boolean;
  assessmentState?: AssessmentState;
  unassessedEventCount?: number;
  investigationSuggestion?: InvestigationSuggestion | null;
  firstObservedAt: UtcDateTime;
  lastObservedAt: UtcDateTime;
  eventCount: number;
  eventsPerMinute: number;
}

export interface DashboardMetrics {
  matchingEvents: number;
  criticalPatterns: number;
  highPriorityPatterns: number;
  reportingServices: number;
  unassessedEvents?: number;
  unassessedPatterns?: number;
  investigationSuggestions?: number;
}

export interface LogVolumeBucket {
  startAt: UtcDateTime;
  counts: Record<Priority, number> & { unassessed?: number };
}

export interface SourceOptions {
  clusters: string[];
  namespaces: string[];
  nodes: string[];
  pods: string[];
  containers: string[];
  services: string[];
}

export interface DashboardResponse {
  scope: ReportScope;
  metrics: DashboardMetrics;
  intervalSeconds: number;
  buckets: LogVolumeBucket[];
  ranked: PaginatedResponse<RankedLogRow>;
  sourceOptions: SourceOptions;
}

export interface DashboardRequest extends ReportScope, PageRequest {}

export interface LogDetailRequest extends ReportScope, PageRequest {
  templateId: EntityId;
}

export interface LogDetailResponse {
  template: LogTemplate;
  row: RankedLogRow | null;
  /** Distinct historical assessments referenced by events on this page. */
  assessments: LogAssessment[];
  events: PaginatedResponse<LogEvent>;
}
