import { config } from "../lib/config";
import { currentSession, setSession } from "../lib/auth";
import { ApiError, httpClient } from "../lib/http-client";
import { simulateNetworkDelay } from "../lib/mock-utils";
import { readMockStore, updateMockStore } from "../mocks/mock-store";
import type {
  Account,
  LoginRequest,
  SessionResponse,
  UpdateAccountRequest,
} from "../types/account.dto";
import {
  conflict,
  invalid,
  normalizeEmail,
  requireMockSession,
} from "./write-utils";

export { subscribeToSession } from "../lib/auth";
export const demoCredentials = config.useMocks
  ? { username: "sre-admin", password: "demo-password" }
  : null;

function newSession(account: Account): SessionResponse {
  return {
    account,
    csrfToken: crypto.randomUUID(),
    expiresAt: new Date(Date.now() + 8 * 60 * 60 * 1000).toISOString(),
  };
}

async function hashPassword(password: string, salt: string): Promise<string> {
  const encoder = new TextEncoder();
  const key = await crypto.subtle.importKey(
    "raw",
    encoder.encode(password),
    "PBKDF2",
    false,
    ["deriveBits"],
  );
  const bits = await crypto.subtle.deriveBits(
    {
      name: "PBKDF2",
      salt: encoder.encode(salt),
      iterations: 600_000,
      hash: "SHA-256",
    },
    key,
    256,
  );
  return Array.from(new Uint8Array(bits), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
}

async function matches(
  password: string,
  verifier: ReturnType<typeof readMockStore>["passwordVerifier"],
) {
  return verifier
    ? (await hashPassword(password, verifier.salt)) === verifier.hash
    : password === demoCredentials?.password;
}

export async function getSession(): Promise<SessionResponse | null> {
  try {
    if (!config.useMocks) {
      const session = await httpClient.get<SessionResponse>("/auth/session");
      setSession(session);
      return session;
    }
    await simulateNetworkDelay();
    const state = requireMockSession();
    return { ...currentSession()!, account: state.account };
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}

export async function login(payload: LoginRequest): Promise<SessionResponse> {
  if (!config.useMocks) {
    const session = await httpClient.post<SessionResponse>(
      "/auth/login",
      payload,
    );
    setSession(session);
    return session;
  }
  await simulateNetworkDelay();
  const username = payload.username.trim();
  if (!username || !payload.password)
    invalid("Enter your username and password.");
  const snapshot = readMockStore();
  if (
    username.toLowerCase() !== snapshot.account.username.toLowerCase() ||
    !(await matches(payload.password, snapshot.passwordVerifier))
  ) {
    throw new ApiError(401, {
      code: "INVALID_CREDENTIALS",
      message: "Incorrect username or password.",
    });
  }
  const session = updateMockStore((state) => {
    if (
      state.account.username !== snapshot.account.username ||
      state.passwordVerifier?.hash !== snapshot.passwordVerifier?.hash
    ) {
      conflict("Credentials changed. Sign in again.");
    }
    const session = newSession(state.account);
    state.sessionId = session.csrfToken;
    return session;
  });
  setSession(session);
  return session;
}

export async function logout(): Promise<void> {
  if (!config.useMocks) await httpClient.postEmpty("/auth/logout");
  else {
    await simulateNetworkDelay();
    const token = currentSession()?.csrfToken;
    if (token)
      updateMockStore((state) => {
        if (state.sessionId === token) state.sessionId = null;
      });
  }
  setSession(null);
}

export async function getAccount(): Promise<Account> {
  if (!config.useMocks) return httpClient.get("/account");
  await simulateNetworkDelay();
  return requireMockSession().account;
}

export async function updateAccount(
  payload: UpdateAccountRequest,
): Promise<SessionResponse> {
  if (!config.useMocks) {
    const session = await httpClient.patch<SessionResponse>(
      "/account",
      payload,
    );
    setSession(session);
    return session;
  }
  await simulateNetworkDelay();
  const snapshot = requireMockSession();
  if (!payload.currentPassword) invalid("Enter your current password.");
  if (!(await matches(payload.currentPassword, snapshot.passwordVerifier))) {
    throw new ApiError(403, {
      code: "INVALID_CURRENT_PASSWORD",
      message: "The current password is incorrect.",
    });
  }
  const username = payload.username?.trim() ?? snapshot.account.username;
  const email =
    payload.email === undefined
      ? snapshot.account.email
      : normalizeEmail(payload.email);
  if (!username) invalid("Enter a username.");
  if (snapshot.account.mustChangePassword && !payload.newPassword)
    invalid("Choose a new password.");
  if (payload.newPassword !== undefined && payload.newPassword.length < 8)
    invalid("Use at least eight characters for the new password.");
  if (payload.newPassword === payload.currentPassword)
    invalid("Choose a password different from your current password.");
  if (
    username === snapshot.account.username &&
    email === snapshot.account.email &&
    payload.newPassword === undefined
  )
    invalid("Change at least one account field.");
  const salt = payload.newPassword === undefined ? null : crypto.randomUUID();
  const verifier =
    salt && payload.newPassword
      ? { salt, hash: await hashPassword(payload.newPassword, salt) }
      : null;
  const session = updateMockStore((state) => {
    if (
      state.sessionId !== snapshot.sessionId ||
      currentSession()?.csrfToken !== state.sessionId
    ) {
      conflict("The session changed. Sign in again.");
    }
    state.account = {
      ...state.account,
      username,
      email,
      mustChangePassword: verifier ? false : state.account.mustChangePassword,
    };
    if (verifier) state.passwordVerifier = verifier;
    const session = newSession(state.account);
    state.sessionId = session.csrfToken;
    return session;
  });
  setSession(session);
  return session;
}
