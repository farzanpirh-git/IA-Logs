import type { ChatMessage, ChatThreadResponse } from "../types/chat.dto";
import { defaultReportScopeMock } from "./logs.mock";
import { chatPromptMock } from "./settings.mock";

export const chatThreadsMock: ChatThreadResponse[] = [
  {
    thread: {
      id: "thread-1042",
      title: "Initial outage triage",
      createdAt: "2026-11-27T09:47:00Z",
      scope: { kind: "incident", incidentId: "INC-1042" },
      prompt: chatPromptMock,
    },
    messages: [
      {
        id: "message-1042-1",
        role: "user",
        createdAt: "2026-11-27T09:47:00Z",
        evidence: [],
        content: "When did the replica outage begin?",
      },
      {
        id: "message-1042-2",
        role: "assistant",
        createdAt: "2026-11-27T09:47:03Z",
        evidence: [{ templateId: "payments", eventId: "payments-5-1" }],
        content:
          "The sample first records unavailable payment replicas shortly after 09:25 UTC. Check rollout and readiness events around that time.",
      },
    ],
  },
  {
    thread: {
      id: "thread-1031",
      title: "Readiness probe investigation",
      createdAt: "2026-11-26T14:20:00Z",
      scope: { kind: "incident", incidentId: "INC-1031" },
      prompt: chatPromptMock,
    },
    messages: [
      {
        id: "message-1031-1",
        role: "user",
        createdAt: "2026-11-26T14:20:00Z",
        evidence: [],
        content: "Why did the previous rollout fail?",
      },
      {
        id: "message-1031-2",
        role: "assistant",
        createdAt: "2026-11-26T14:20:03Z",
        evidence: [],
        content:
          "The previous issue was traced to a readiness probe targeting the wrong port. The on-call engineer restored the earlier configuration and verified replica readiness.",
      },
    ],
  },
  {
    thread: {
      id: "thread-orders",
      title: "Order processing delays",
      createdAt: "2026-11-27T10:05:00Z",
      scope: {
        kind: "dashboard",
        report: defaultReportScopeMock,
        templateIds: ["orders-timeout"],
      },
      prompt: chatPromptMock,
    },
    messages: [],
  },
];

export const chatPreviewMock: Pick<ChatMessage, "content"> & {
  suggestedQuestion: string;
  sampleReply: string;
} = {
  content:
    "Ask a question about the logs. I can summarize the sample evidence or suggest what to check next.",
  suggestedQuestion: "What should I check first?",
  sampleReply:
    "Review the service timeline, compare the first failure with recent changes, and check dependency health. The sample evidence leaves the cause uncertain.",
};
