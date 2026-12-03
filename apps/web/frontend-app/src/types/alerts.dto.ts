import type { EntityId, UtcDateTime } from "./common.dto";
import type { LogTemplate, Priority } from "./logs.dto";

export type AlertPolicy =
  | { policy: "default" }
  | { policy: "always_eligible"; threshold: number; windowMinutes: number }
  | { policy: "muted" };

export type UpdateAlertRuleRequest = AlertPolicy;
export type AlertRule = AlertPolicy & { templateId: EntityId };

export interface DefaultAlertRule {
  priority: "P1";
  threshold: number;
  windowMinutes: number;
}

export interface AlertRulesResponse {
  defaults: DefaultAlertRule;
  templates: { template: LogTemplate; priority: Priority; rule: AlertRule }[];
}

export interface AlertRulePreviewResponse {
  qualifies: boolean;
  peakMatchingEvents: number;
  recipients: string[];
}

export interface AlertRecipient {
  id: EntityId;
  email: string;
}

export interface CreateAlertRecipientRequest {
  email: string;
}

interface IncidentSummary {
  id: EntityId;
  templateId: EntityId;
  title: string;
  cluster: string;
  namespace: string;
  openedAt: UtcDateTime;
  lastSeenAt: UtcDateTime;
}

export type Incident =
  | (IncidentSummary & {
      status: "open";
      resolvedAt: null;
      resolvedBy: null;
      rootCause: null;
      resolution: null;
    })
  | (IncidentSummary & {
      status: "resolved";
      resolvedAt: UtcDateTime;
      resolvedBy: EntityId;
      rootCause: string | null;
      resolution: string | null;
    });

export type IncidentStatus = Incident["status"];

export interface UpdateIncidentRequest {
  status: "resolved";
  resolution: string;
  rootCause?: string;
}

export type DigestStatus = "pending" | "sent" | "failed";

export interface AlertDigest {
  id: EntityId;
  incidents: Pick<Incident, "id" | "title">[];
  priority: Priority;
  recipientSnapshot: string[];
  status: DigestStatus;
  createdAt: UtcDateTime;
  sentAt: UtcDateTime | null;
  lastError: string | null;
}
