import type { EntityId } from "./common.dto";

export interface LogStorageSettings {
  readonly bucket: string;
  readonly rawPrefix: string;
  readonly processedPrefix: string;
}

/** Positive whole days or null to disable expiry. */
export interface RetentionSettings {
  rawDays: number | null;
  parquetDays: number | null;
  sqliteDays: number | null;
}

export type UpdateRetentionSettingsRequest = RetentionSettings;

export interface UpdateEmailSettingsRequest {
  region: string;
  sender: string;
}

export interface EmailSettings {
  region: string | null;
  sender: string | null;
}

export interface UpdateChatEndpointRequest {
  baseUrl: string;
}

export type ChatEndpointTestResponse =
  | { status: "reachable"; simulated?: true }
  | { status: "unreachable"; message: string };

export interface UpdateChatPromptRequest {
  instructions: string;
}

export interface ChatPrompt extends UpdateChatPromptRequest {
  id: EntityId;
  version: number;
}

export interface UpdateScoringQuestionsRequest {
  questions: string[];
}

export interface ScoringQuestionDefinition {
  id: string;
  question: string;
  weight: number;
}

export interface ScoringQuestions extends UpdateScoringQuestionsRequest {
  definitions?: ScoringQuestionDefinition[];
  id: EntityId;
  version: number;
}

export interface SettingsResponse {
  storage: LogStorageSettings;
  retention: RetentionSettings;
  email: EmailSettings;
  chatEndpoint: UpdateChatEndpointRequest | null;
  chatPrompt: ChatPrompt | null;
  scoringQuestions: ScoringQuestions | null;
}
