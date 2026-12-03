import { config } from "../lib/config";
import { httpClient } from "../lib/http-client";
import { simulateNetworkDelay } from "../lib/mock-utils";
import { readLogFixtures, updateMockStore } from "../mocks/mock-store";
import type {
  AlertDigest,
  AlertRecipient,
  AlertRule,
  AlertRulePreviewResponse,
  AlertRulesResponse,
  CreateAlertRecipientRequest,
  Incident,
  UpdateAlertRuleRequest,
  UpdateIncidentRequest,
} from "../types/alerts.dto";
import type {
  EntityId,
  PageRequest,
  PaginatedResponse,
} from "../types/common.dto";
import { missing, paginate, withQuery } from "./read-utils";
import {
  conflict,
  invalid,
  isPositiveInteger,
  normalizeEmail,
  requireMockWorkspace,
} from "./write-utils";

export async function getAlertRules(): Promise<AlertRulesResponse> {
  if (!config.useMocks) return httpClient.get("/alerts/rules");
  await simulateNetworkDelay();
  const state = requireMockWorkspace();
  const { templates, assessments } = readLogFixtures();
  return {
    defaults: state.alertDefaults,
    templates: templates.flatMap((template) => {
      const assessment = assessments.find(
        (item) => item.templateId === template.id,
      );
      if (!assessment) return [];
      const rule = state.rules.find((item) => item.templateId === template.id);
      return [
        {
          template,
          priority: assessment.priority,
          rule: rule ?? { templateId: template.id, policy: "default" },
        },
      ];
    }),
  };
}

export async function getAlertRecipients(): Promise<AlertRecipient[]> {
  if (!config.useMocks) return httpClient.get("/alerts/recipients");
  await simulateNetworkDelay();
  return requireMockWorkspace().recipients;
}

export async function getAlertDigests(
  page: PageRequest,
): Promise<PaginatedResponse<AlertDigest>> {
  if (!config.useMocks)
    return httpClient.get(withQuery("/alerts/digests", page));
  await simulateNetworkDelay();
  return paginate(requireMockWorkspace().digests, page);
}

export async function getIncidents(
  page: PageRequest,
): Promise<PaginatedResponse<Incident>> {
  if (!config.useMocks) return httpClient.get(withQuery("/incidents", page));
  await simulateNetworkDelay();
  return paginate(requireMockWorkspace().incidents, page);
}

export async function getIncident(id: EntityId): Promise<Incident> {
  if (!config.useMocks)
    return httpClient.get("/incidents/" + encodeURIComponent(id));
  await simulateNetworkDelay();
  return (
    requireMockWorkspace().incidents.find((incident) => incident.id === id) ??
    missing("Incident")
  );
}

function validatedRule(
  payload: UpdateAlertRuleRequest,
): UpdateAlertRuleRequest {
  switch (payload.policy) {
    case "always_eligible":
      if (
        !isPositiveInteger(payload.threshold) ||
        !isPositiveInteger(payload.windowMinutes)
      ) {
        invalid("Enter a positive whole number of events and minutes.");
      }
      return {
        policy: payload.policy,
        threshold: payload.threshold,
        windowMinutes: payload.windowMinutes,
      };
    case "default":
    case "muted":
      return { policy: payload.policy };
    default:
      return invalid("Choose a valid alert policy.");
  }
}

export async function updateAlertRule(
  templateId: EntityId,
  payload: UpdateAlertRuleRequest,
): Promise<AlertRule> {
  if (!config.useMocks)
    return httpClient.put(
      "/alerts/rules/" + encodeURIComponent(templateId),
      payload,
    );
  await simulateNetworkDelay();
  requireMockWorkspace();
  if (
    !readLogFixtures().templates.some((template) => template.id === templateId)
  )
    missing("Log pattern");
  const rule: AlertRule = { templateId, ...validatedRule(payload) };
  return updateMockStore((state) => {
    state.rules = state.rules.filter((item) => item.templateId !== templateId);
    if (rule.policy !== "default") state.rules.push(rule);
    return rule;
  });
}

export async function previewAlertRule(
  templateId: EntityId,
  payload: UpdateAlertRuleRequest,
): Promise<AlertRulePreviewResponse> {
  if (!config.useMocks)
    return httpClient.post(
      "/alerts/rules/" + encodeURIComponent(templateId) + "/preview",
      payload,
    );
  await simulateNetworkDelay();
  const state = requireMockWorkspace();
  const { scope, templates, assessments, events } = readLogFixtures();
  if (!templates.some((template) => template.id === templateId))
    missing("Log pattern");
  const rule = validatedRule(payload);
  const limits = rule.policy === "always_eligible" ? rule : state.alertDefaults;
  const byScope = new Map<string, number[]>();
  for (const event of events) {
    if (
      event.templateId !== templateId ||
      Date.parse(event.timestamp) < Date.parse(scope.from) ||
      Date.parse(event.timestamp) >= Date.parse(scope.to)
    )
      continue;
    if (
      rule.policy === "default" &&
      !assessments.some(
        (item) =>
          item.id === event.assessmentId &&
          item.priority === state.alertDefaults.priority,
      )
    )
      continue;
    const key = JSON.stringify([event.source.cluster, event.source.namespace]);
    const times = byScope.get(key) ?? [];
    times.push(Date.parse(event.timestamp));
    byScope.set(key, times);
  }
  let peakMatchingEvents = 0;
  for (const times of byScope.values()) {
    let left = 0;
    for (let right = 0; right < times.length; right++) {
      while (times[right] - times[left] >= limits.windowMinutes * 60_000)
        left++;
      peakMatchingEvents = Math.max(peakMatchingEvents, right - left + 1);
    }
  }
  const qualifies =
    rule.policy !== "muted" && peakMatchingEvents >= limits.threshold;
  return {
    qualifies,
    peakMatchingEvents,
    recipients: qualifies ? state.recipients.map((item) => item.email) : [],
  };
}

export async function createAlertRecipient(
  payload: CreateAlertRecipientRequest,
): Promise<AlertRecipient> {
  if (!config.useMocks) return httpClient.post("/alerts/recipients", payload);
  await simulateNetworkDelay();
  requireMockWorkspace();
  const email = normalizeEmail(payload.email);
  return updateMockStore((state) => {
    if (
      state.recipients.some(
        (item) => item.email.toLowerCase() === email.toLowerCase(),
      )
    ) {
      conflict("This email address is already an alert recipient.");
    }
    const recipient = { id: crypto.randomUUID(), email };
    state.recipients.push(recipient);
    return recipient;
  });
}

export async function deleteAlertRecipient(id: EntityId): Promise<void> {
  if (!config.useMocks)
    return httpClient.delete("/alerts/recipients/" + encodeURIComponent(id));
  await simulateNetworkDelay();
  requireMockWorkspace();
  updateMockStore((state) => {
    state.recipients = state.recipients.filter((item) => item.id !== id);
  });
}

export async function resolveIncident(
  id: EntityId,
  payload: UpdateIncidentRequest,
): Promise<Incident> {
  if (!config.useMocks)
    return httpClient.patch("/incidents/" + encodeURIComponent(id), payload);
  await simulateNetworkDelay();
  requireMockWorkspace();
  const resolution = payload.resolution.trim();
  if (payload.status !== "resolved" || !resolution)
    invalid("Enter the resolution before marking the incident resolved.");
  return updateMockStore((state) => {
    const incident =
      state.incidents.find((item) => item.id === id) ?? missing("Incident");
    if (incident.status === "resolved")
      conflict("This incident has already been resolved.");
    const resolved: Incident = {
      ...incident,
      status: "resolved",
      resolvedAt: new Date().toISOString(),
      resolvedBy: state.account.id,
      rootCause: payload.rootCause?.trim() || null,
      resolution,
    };
    state.incidents = state.incidents.map((item) =>
      item.id === id ? resolved : item,
    );
    return resolved;
  });
}
