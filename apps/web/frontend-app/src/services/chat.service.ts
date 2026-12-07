import { config } from "../lib/config";
import { httpClient } from "../lib/http-client";
import { simulateNetworkDelay } from "../lib/mock-utils";
import { updateMockStore } from "../mocks/mock-store";
import type {
  ChatThreadSummary,
  ChatThreadListRequest,
  ChatThreadResponse,
  ChatTurnResponse,
  CreateChatMessageRequest,
  CreateChatThreadRequest,
  InvestigationScope,
} from "../types/chat.dto";
import type { Incident } from "../types/alerts.dto";
import type { EntityId, PaginatedResponse } from "../types/common.dto";
import { selectMockReport } from "./logs.service";
import { missing, paginate, withQuery } from "./read-utils";
import { invalid, requireMockWorkspace } from "./write-utils";

export async function getChatThreads(
  params: ChatThreadListRequest,
): Promise<PaginatedResponse<ChatThreadSummary>> {
  if (!config.useMocks)
    return httpClient.get(withQuery("/chat/threads", params));
  await simulateNetworkDelay();
  const { threads, incidents } = requireMockWorkspace();
  const items = threads
    .map(({ thread }) => thread)
    .filter(({ scope }) => {
      if (params.incidentId)
        return (
          scope.kind === "incident" && scope.incidentId === params.incidentId
        );
      if (!params.templateIds?.length) return true;
      const ids =
        scope.kind === "dashboard"
          ? scope.templateIds
          : incidents
              .filter((item) => item.id === scope.incidentId)
              .map((item) => item.templateId);
      return params.templateIds.some((id) => ids.includes(id));
    });
  return paginate(
    items.map((thread) => {
      const scope = thread.scope;
      const incident =
        scope.kind === "incident"
          ? incidents.find((item) => item.id === scope.incidentId)
          : undefined;
      return {
        ...thread,
        incident: incident
          ? {
              id: incident.id,
              status: incident.status,
              rootCause: incident.rootCause,
              resolution: incident.resolution,
            }
          : null,
      };
    }),
    params,
  );
}

export async function getChatThread(id: EntityId): Promise<ChatThreadResponse> {
  if (!config.useMocks)
    return httpClient.get("/chat/threads/" + encodeURIComponent(id));
  await simulateNetworkDelay();
  return (
    requireMockWorkspace().threads.find(({ thread }) => thread.id === id) ??
    missing("Investigation")
  );
}

export async function renameChatThread(id: EntityId, title: string): Promise<ChatThreadResponse> {
  if (!config.useMocks)
    return httpClient.patch("/chat/threads/" + encodeURIComponent(id), { title });
  await simulateNetworkDelay();
  requireMockWorkspace();
  const trimmed = title.trim();
  if (!trimmed || trimmed.length > 120) invalid("Enter a name between 1 and 120 characters.");
  return updateMockStore((state) => {
    const detail = state.threads.find(({ thread }) => thread.id === id) ?? missing("Investigation");
    detail.thread.title = trimmed;
    return detail;
  });
}

function evidenceFor(scope: InvestigationScope, incidents: Incident[]) {
  if (scope.kind === "incident") {
    const incident =
      incidents.find((item) => item.id === scope.incidentId) ??
      missing("Incident");
    const { groups } = selectMockReport({
      from: incident.openedAt,
      to: new Date(Date.parse(incident.lastSeenAt) + 1000).toISOString(),
      cluster: incident.cluster,
      namespace: incident.namespace,
    });
    return groups.find((item) => item.row.template.id === incident.templateId);
  }
  const { groups, templates } = selectMockReport(scope.report);
  if (
    scope.templateIds.some(
      (id) => !templates.some((template) => template.id === id),
    )
  )
    missing("Log pattern");
  return groups.find(
    (group) =>
      !scope.templateIds.length ||
      scope.templateIds.includes(group.row.template.id),
  );
}

export async function createChatThread(
  payload: CreateChatThreadRequest,
): Promise<ChatThreadResponse> {
  if (!config.useMocks) return httpClient.post("/chat/threads", payload);
  await simulateNetworkDelay();
  const state = requireMockWorkspace();
  if (payload.scope.kind !== "incident" && payload.scope.kind !== "dashboard")
    invalid("Choose a valid investigation scope.");
  if (payload.scope.kind === "dashboard" && (payload.scope.templateIds.length > 2 || new Set(payload.scope.templateIds).size !== payload.scope.templateIds.length))
    invalid("Choose at most two distinct log patterns.");
  const matched = evidenceFor(payload.scope, state.incidents);
  const scope = payload.scope;
  const title =
    scope.kind === "incident"
      ? state.incidents.find((incident) => incident.id === scope.incidentId)!
          .title
      : (matched?.row.template.normalizedPattern ?? "Dashboard investigation");
  return updateMockStore((state) => {
    const detail: ChatThreadResponse = {
      thread: {
        id: crypto.randomUUID(),
        title,
        scope: structuredClone(payload.scope),
        prompt: state.settings.chatPrompt ?? {
          id: "prompt-default",
          version: 1,
          instructions: "",
        },
        createdAt: new Date().toISOString(),
      },
      messages: [],
    };
    state.threads.unshift(detail);
    return detail;
  });
}

export async function sendChatMessage(
  id: EntityId,
  payload: CreateChatMessageRequest,
): Promise<ChatTurnResponse> {
  if (!config.useMocks)
    return httpClient.post(
      "/chat/threads/" + encodeURIComponent(id) + "/messages",
      payload,
    );
  await simulateNetworkDelay();
  requireMockWorkspace();
  const content = payload.content.trim();
  if (!content || content.length > 500)
    invalid("Enter a message between 1 and 500 characters.");
  return updateMockStore((state) => {
    const detail =
      state.threads.find(({ thread }) => thread.id === id) ??
      missing("Investigation");
    const group = evidenceFor(detail.thread.scope, state.incidents);
    const event = group?.events[0];
    const reply =
      group && event
        ? `The selected scope contains ${group.row.eventCount} events for ${group.row.template.normalizedPattern}. The first match is at ${event.timestamp}. Review the service timeline, recent changes, and dependency health.`
        : "There are no matching sample logs in this scope. Check the selected time range and filters.";
    const createdAt = new Date().toISOString();
    const turn: ChatTurnResponse = {
      userMessage: {
        id: crypto.randomUUID(),
        role: "user",
        content,
        createdAt,
        evidence: [],
      },
      assistantMessage: {
        id: crypto.randomUUID(),
        role: "assistant",
        content: reply,
        createdAt,
        evidence: event
          ? [{ templateId: event.templateId, eventId: event.id }]
          : [],
      },
    };
    detail.messages.push(turn.userMessage, turn.assistantMessage);
    return turn;
  });
}
