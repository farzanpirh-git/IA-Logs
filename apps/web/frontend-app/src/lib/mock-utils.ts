import { config } from "./config";

export function simulateNetworkDelay(ms = config.mockDelayMs): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export function deepClone<T>(value: T): T {
  return structuredClone(value);
}
