import { config } from "../lib/config";
import { httpClient } from "../lib/http-client";
import { deepClone, simulateNetworkDelay } from "../lib/mock-utils";
import { settingsMock } from "../mocks/settings.mock";
import type { SettingsResponse } from "../types/settings.dto";

export async function getSettings(): Promise<SettingsResponse> {
  if (!config.useMocks) return httpClient.get("/settings");
  await simulateNetworkDelay();
  return deepClone(settingsMock);
}
