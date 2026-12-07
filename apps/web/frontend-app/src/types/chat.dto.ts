import type { EntityId, PageRequest, UtcDateTime } from "./common.dto";
import type { ReportScope } from "./logs.dto";
import type { ChatPrompt } from "./settings.dto";
import type { Incident } from "./alerts.dto";

export type InvestigationScope =
  | { kind: "dashboard"; report: ReportScope; templateIds: EntityId[] }
  | { kind: "incident"; incidentId: EntityId };

export interface CreateChatThreadRequest {
  scope: InvestigationScope;
}

export interface ChatThread {
  id: EntityId;
  title: string;
  scope: InvestigationScope;
  prompt: ChatPrompt;
  createdAt: UtcDateTime;
}

export interface ChatThreadListRequest extends PageRequest {
  incidentId?: EntityId;
  templateIds?: EntityId[];
}

export interface ChatThreadSummary extends ChatThread {
  incident: Pick<Incident, "id" | "status" | "rootCause" | "resolution"> | null;
}

export type ChatRole = "user" | "assistant";

export interface ChatEvidence {
  templateId: EntityId;
  eventId: EntityId;
}

export interface ChatMessage {
  id: EntityId;
  role: ChatRole;
  content: string;
  createdAt: UtcDateTime;
  evidence: ChatEvidence[];
  generation?: {
    finishReason: string | null;
    responseFormat?: string;
    rawContent?: string;
    usage: { promptTokens: number | null; completionTokens: number | null; totalTokens: number | null } | null;
    requestedMaxTokens: number;
    contextTokens: number;
    inputTokens: number;
    truncated: boolean;
  } | null;
}

export interface CreateChatMessageRequest {
  /** Trimmed, non-empty text up to 500 characters. */
  content: string;
}

export interface ChatTurnResponse {
  userMessage: ChatMessage;
  assistantMessage: ChatMessage;
}

export interface ChatThreadResponse {
  thread: ChatThread;
  messages: ChatMessage[];
}
