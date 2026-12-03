import { currentSession, setSession } from "../lib/auth";
import { ApiError } from "../lib/http-client";
import { readMockStore } from "../mocks/mock-store";

export function invalid(message: string): never {
  throw new ApiError(422, { code: "INVALID_INPUT", message });
}

export function conflict(message: string): never {
  throw new ApiError(409, { code: "CONFLICT", message });
}

export function normalizeEmail(value: string): string {
  const email = value.trim();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email))
    invalid("Enter a valid email address.");
  return email;
}

export function isPositiveInteger(value: number): boolean {
  return Number.isSafeInteger(value) && value > 0;
}

export function requireMockSession() {
  const session = currentSession();
  const state = readMockStore();
  if (!session || session.csrfToken !== state.sessionId) {
    if (session) setSession(null);
    throw new ApiError(401, {
      code: "AUTH_REQUIRED",
      message: "Sign in to continue.",
    });
  }
  return state;
}

export function requireMockWorkspace() {
  const state = requireMockSession();
  if (state.account.mustChangePassword) {
    throw new ApiError(403, {
      code: "PASSWORD_CHANGE_REQUIRED",
      message: "Change your password to continue.",
    });
  }
  return state;
}
