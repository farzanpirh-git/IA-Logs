import { config } from "../lib/config";
import { httpClient } from "../lib/http-client";
import { deepClone, simulateNetworkDelay } from "../lib/mock-utils";
import { accountMock } from "../mocks/account.mock";
import type { Account } from "../types/account.dto";

export async function getAccount(): Promise<Account> {
  if (!config.useMocks) return httpClient.get("/account");
  await simulateNetworkDelay();
  return deepClone(accountMock);
}
