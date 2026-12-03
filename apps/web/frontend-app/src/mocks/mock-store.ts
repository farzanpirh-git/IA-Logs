import { setSession } from "../lib/auth";
import { deepClone } from "../lib/mock-utils";
import { accountMock } from "./account.mock";
import {
  alertDigestsMock,
  alertRecipientsMock,
  alertRulesMock,
  defaultAlertRuleMock,
  incidentsMock,
} from "./alerts.mock";
import { chatThreadsMock } from "./chat.mock";
import {
  defaultReportScopeMock,
  logAssessmentsMock,
  logEventsMock,
  logTemplatesMock,
} from "./logs.mock";
import { settingsMock } from "./settings.mock";

const storageKey = "ia-logs:mock-store:v1";

function defaults() {
  return deepClone({
    account: accountMock,
    passwordVerifier: null as { salt: string; hash: string } | null,
    sessionId: null as string | null,
    settings: settingsMock,
    rules: alertRulesMock,
    alertDefaults: defaultAlertRuleMock,
    recipients: alertRecipientsMock,
    digests: alertDigestsMock,
    incidents: incidentsMock,
    threads: chatThreadsMock,
  });
}
type MockState = ReturnType<typeof defaults>;
let memory: MockState | undefined;
let useStoreFallback = false;

// Log fixture records are immutable. Clone only when a report projects them.
export function readLogFixtures() {
  return deepClone({
    scope: defaultReportScopeMock,
    events: logEventsMock,
    templates: logTemplatesMock,
    assessments: logAssessmentsMock,
  });
}

export function readMockStore(): MockState {
  if (typeof window !== "undefined" && !useStoreFallback) {
    try {
      const stored = window.localStorage.getItem(storageKey);
      return stored ? (JSON.parse(stored) as MockState) : defaults();
    } catch {
      // Fall back to memory when browser storage is unavailable.
    }
  }
  return deepClone(memory ?? defaults());
}

// Read the latest snapshot and commit once. Errors leave the previous snapshot intact.
export function updateMockStore<T>(apply: (state: MockState) => T): T {
  const state = readMockStore();
  const result = apply(state);
  memory = state;
  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(state));
      useStoreFallback = false;
    } catch {
      useStoreFallback = true;
      // Changes remain available in this page's memory.
    }
  }
  return deepClone(result);
}

export function resetMockStore(): void {
  memory = undefined;
  if (typeof window !== "undefined") {
    try {
      window.localStorage.removeItem(storageKey);
      useStoreFallback = false;
    } catch {
      useStoreFallback = true;
      // The in-memory reset still applies.
    }
  }
  setSession(null);
}
