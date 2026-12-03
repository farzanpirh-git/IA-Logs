import { config } from "../lib/config";
import { httpClient } from "../lib/http-client";
import { simulateNetworkDelay } from "../lib/mock-utils";
import { updateMockStore } from "../mocks/mock-store";
import type {
  ChatEndpointTestResponse,
  ChatPrompt,
  EmailSettings,
  RetentionSettings,
  ScoringQuestions,
  SettingsResponse,
  UpdateChatEndpointRequest,
  UpdateChatPromptRequest,
  UpdateEmailSettingsRequest,
  UpdateRetentionSettingsRequest,
  UpdateScoringQuestionsRequest,
} from "../types/settings.dto";
import {
  invalid,
  isPositiveInteger,
  normalizeEmail,
  requireMockWorkspace,
} from "./write-utils";

export async function getSettings(): Promise<SettingsResponse> {
  if (!config.useMocks) return httpClient.get("/settings");
  await simulateNetworkDelay();
  return requireMockWorkspace().settings;
}

export async function updateRetention(
  payload: UpdateRetentionSettingsRequest,
): Promise<RetentionSettings> {
  if (!config.useMocks) return httpClient.put("/settings/retention", payload);
  await simulateNetworkDelay();
  requireMockWorkspace();
  if (
    [payload.rawDays, payload.parquetDays, payload.sqliteDays].some(
      (days) => days !== null && !isPositiveInteger(days),
    )
  ) {
    invalid("Retention must be a positive whole number of days or blank.");
  }
  return updateMockStore(
    ({ settings }) => (settings.retention = { ...payload }),
  );
}

export async function updateEmailSettings(
  payload: UpdateEmailSettingsRequest,
): Promise<EmailSettings> {
  if (!config.useMocks) return httpClient.put("/settings/email", payload);
  await simulateNetworkDelay();
  requireMockWorkspace();
  const region = payload.region.trim();
  if (!/^[a-z]{2}(?:-[a-z]+)+-\d+$/.test(region))
    invalid("Enter a valid AWS region, such as us-east-1.");
  const sender = normalizeEmail(payload.sender);
  return updateMockStore(
    ({ settings }) => (settings.email = { region, sender }),
  );
}

function approvedMockEndpoint(value: string): string {
  const endpoints = [
    "http://host.docker.internal:8080/v1",
    "http://chat-llm.inference.svc.cluster.local:8000/v1",
  ];
  const approved = endpoints.find(
    (endpoint) => endpoint === value.trim().replace(/\/+$/, ""),
  );
  return approved ?? invalid("Choose an approved chat base URL.");
}

export async function updateChatEndpoint(
  payload: UpdateChatEndpointRequest,
): Promise<UpdateChatEndpointRequest> {
  if (!config.useMocks)
    return httpClient.put("/settings/chat-endpoint", payload);
  await simulateNetworkDelay();
  requireMockWorkspace();
  const baseUrl = approvedMockEndpoint(payload.baseUrl);
  return updateMockStore(
    ({ settings }) => (settings.chatEndpoint = { baseUrl }),
  );
}

export async function testChatEndpoint(
  payload: UpdateChatEndpointRequest,
): Promise<ChatEndpointTestResponse> {
  if (!config.useMocks)
    return httpClient.post("/settings/chat-endpoint/test", payload);
  await simulateNetworkDelay();
  requireMockWorkspace();
  approvedMockEndpoint(payload.baseUrl);
  return { status: "reachable", simulated: true };
}

export async function updateChatPrompt(
  payload: UpdateChatPromptRequest,
): Promise<ChatPrompt> {
  if (!config.useMocks) return httpClient.put("/settings/chat-prompt", payload);
  await simulateNetworkDelay();
  requireMockWorkspace();
  const instructions = payload.instructions.trim();
  return updateMockStore(({ settings }) => {
    if (settings.chatPrompt?.instructions === instructions)
      return settings.chatPrompt;
    const version = (settings.chatPrompt?.version ?? 0) + 1;
    return (settings.chatPrompt = {
      id: "prompt-" + version,
      version,
      instructions,
    });
  });
}

export async function updateScoringQuestions(
  payload: UpdateScoringQuestionsRequest,
): Promise<ScoringQuestions> {
  if (!config.useMocks)
    return httpClient.put("/settings/scoring-questions", payload);
  await simulateNetworkDelay();
  requireMockWorkspace();
  const questions = payload.questions
    .map((question) => question.trim())
    .filter(Boolean);
  if (!questions.length) invalid("Enter at least one scoring question.");
  return updateMockStore(({ settings }) => {
    if (
      settings.scoringQuestions &&
      JSON.stringify(settings.scoringQuestions.questions) ===
        JSON.stringify(questions)
    ) {
      return settings.scoringQuestions;
    }
    const version = (settings.scoringQuestions?.version ?? 0) + 1;
    return (settings.scoringQuestions = {
      id: "questions-" + version,
      version,
      questions,
    });
  });
}
