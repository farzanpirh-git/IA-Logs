import { config } from "../lib/config";
import { httpClient } from "../lib/http-client";
import { deepClone, simulateNetworkDelay } from "../lib/mock-utils";
import { chatThreadsMock } from "../mocks/chat.mock";
import { incidentsMock } from "../mocks/alerts.mock";
import type {
  ChatThreadSummary,
  ChatThreadListRequest,
  ChatThreadResponse,
} from "../types/chat.dto";
import type { EntityId, PaginatedResponse } from "../types/common.dto";
import { missing, paginate, withQuery } from "./read-utils";

export async function getChatThreads(
  params: ChatThreadListRequest,
): Promise<PaginatedResponse<ChatThreadSummary>> {
  if (!config.useMocks)
    return httpClient.get(withQuery("/chat/threads", params));
  await simulateNetworkDelay();
  const items = deepClone(chatThreadsMock.map(({ thread }) => thread)).filter(
    ({ scope }) => {
      if (params.incidentId)
        return (
          scope.kind === "incident" && scope.incidentId === params.incidentId
        );
      if (!params.templateIds?.length) return true;
      const ids =
        scope.kind === "dashboard"
          ? scope.templateIds
          : incidentsMock
              .filter((incident) => incident.id === scope.incidentId)
              .map((incident) => incident.templateId);
      return params.templateIds.some((id) => ids.includes(id));
    },
  );
  return paginate(
    items.map((thread) => {
      const scope = thread.scope;
      const incident =
        scope.kind === "incident"
          ? incidentsMock.find((item) => item.id === scope.incidentId)
          : undefined;
      return {
        ...thread,
        incident: incident
          ? deepClone({
              id: incident.id,
              status: incident.status,
              rootCause: incident.rootCause,
              resolution: incident.resolution,
            })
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
  return deepClone(
    chatThreadsMock.find(({ thread }) => thread.id === id) ??
      missing("Investigation"),
  );
}
