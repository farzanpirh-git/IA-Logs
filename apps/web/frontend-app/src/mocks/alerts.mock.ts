import type {
  AlertDigest,
  AlertRecipient,
  AlertRule,
  DefaultAlertRule,
  Incident,
} from "../types/alerts.dto";
import { logTemplatesMock } from "./logs.mock";

export const defaultAlertRuleMock: DefaultAlertRule = {
  priority: "P1",
  threshold: 5,
  windowMinutes: 5,
};

export const alertRulesMock: AlertRule[] = logTemplatesMock.map(({ id }) => ({
  templateId: id,
  policy: "default",
}));

export const alertRecipientsMock: AlertRecipient[] = [
  { id: "recipient-oncall", email: "oncall@example.test" },
  { id: "recipient-sre", email: "sre-team@example.test" },
];

export const incidentsMock: Incident[] = [
  {
    id: "INC-1042",
    title: "Payment API replica outage",
    templateId: "payments",
    cluster: "eks-production",
    namespace: "commerce",
    status: "open",
    openedAt: "2026-11-27T09:41:00Z",
    lastSeenAt: "2026-11-27T09:58:45Z",
    resolvedAt: null,
    resolvedBy: null,
    rootCause: null,
    resolution: null,
  },
  {
    id: "INC-1031",
    title: "Payment API outage after rollout",
    templateId: "payments",
    cluster: "eks-production",
    namespace: "commerce",
    status: "resolved",
    openedAt: "2026-11-26T14:07:00Z",
    lastSeenAt: "2026-11-26T14:14:00Z",
    resolvedAt: "2026-11-26T14:19:00Z",
    resolvedBy: "user-sre-admin",
    rootCause: "A readiness probe targeted the wrong port.",
    resolution:
      "The on-call engineer restored the previous configuration and verified the replicas returned to Ready.",
  },
  {
    id: "INC-1025",
    title: "Authentication gateway upstream failures",
    templateId: "auth",
    cluster: "eks-production",
    namespace: "commerce",
    status: "resolved",
    openedAt: "2026-11-25T09:20:00Z",
    lastSeenAt: "2026-11-25T09:29:00Z",
    resolvedAt: "2026-11-25T09:33:00Z",
    resolvedBy: "user-sre-admin",
    rootCause: "The upstream configuration was invalid.",
    resolution:
      "The on-call engineer rolled back the upstream configuration and verified connectivity.",
  },
];

export const alertDigestsMock: AlertDigest[] = [
  {
    id: "digest-1042-1",
    incidents: [{ id: "INC-1042", title: "Payment API replica outage" }],
    priority: "P1",
    recipientSnapshot: ["oncall@example.test", "sre-team@example.test"],
    status: "sent",
    createdAt: "2026-11-27T09:41:00Z",
    sentAt: "2026-11-27T09:41:12Z",
    lastError: null,
  },
  {
    id: "digest-1031",
    incidents: [{ id: "INC-1031", title: "Payment API outage after rollout" }],
    priority: "P1",
    recipientSnapshot: ["oncall@example.test"],
    status: "sent",
    createdAt: "2026-11-26T14:07:00Z",
    sentAt: "2026-11-26T14:07:30Z",
    lastError: null,
  },
  {
    id: "digest-1025",
    incidents: [
      { id: "INC-1025", title: "Authentication gateway upstream failures" },
    ],
    priority: "P2",
    recipientSnapshot: ["oncall@example.test"],
    status: "failed",
    createdAt: "2026-11-25T09:20:00Z",
    sentAt: null,
    lastError: "Delivery temporarily unavailable.",
  },
];
