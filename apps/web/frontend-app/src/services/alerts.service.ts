import { config } from "../lib/config";
import { httpClient } from "../lib/http-client";
import { deepClone, simulateNetworkDelay } from "../lib/mock-utils";
import {
  alertDigestsMock,
  alertRecipientsMock,
  alertRulesMock,
  defaultAlertRuleMock,
  incidentsMock,
} from "../mocks/alerts.mock";
import { logAssessmentsMock, logTemplatesMock } from "../mocks/logs.mock";
import type {
  AlertDigest,
  AlertRecipient,
  AlertRulesResponse,
  Incident,
} from "../types/alerts.dto";
import type { PageRequest, PaginatedResponse } from "../types/common.dto";
import { missing, paginate, withQuery } from "./read-utils";

export async function getAlertRules(): Promise<AlertRulesResponse> {
  if (!config.useMocks) return httpClient.get("/alerts/rules");
  await simulateNetworkDelay();
  return deepClone({
    defaults: defaultAlertRuleMock,
    templates: logTemplatesMock.flatMap((template) => {
      const assessment = logAssessmentsMock.find(
        (item) => item.templateId === template.id,
      );
      if (!assessment) return [];
      const rule = alertRulesMock.find(
        (item) => item.templateId === template.id,
      );
      return [
        {
          template,
          priority: assessment.priority,
          rule: rule ?? { templateId: template.id, policy: "default" },
        },
      ];
    }),
  });
}

export async function getAlertRecipients(): Promise<AlertRecipient[]> {
  if (!config.useMocks) return httpClient.get("/alerts/recipients");
  await simulateNetworkDelay();
  return deepClone(alertRecipientsMock);
}

export async function getAlertDigests(
  page: PageRequest,
): Promise<PaginatedResponse<AlertDigest>> {
  if (!config.useMocks)
    return httpClient.get(withQuery("/alerts/digests", page));
  await simulateNetworkDelay();
  return paginate(deepClone(alertDigestsMock), page);
}

export async function getIncidents(
  page: PageRequest,
): Promise<PaginatedResponse<Incident>> {
  if (!config.useMocks) return httpClient.get(withQuery("/incidents", page));
  await simulateNetworkDelay();
  return paginate(deepClone(incidentsMock), page);
}

export async function getIncident(id: string): Promise<Incident> {
  if (!config.useMocks)
    return httpClient.get("/incidents/" + encodeURIComponent(id));
  await simulateNetworkDelay();
  return deepClone(
    incidentsMock.find((incident) => incident.id === id) ?? missing("Incident"),
  );
}
