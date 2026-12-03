import type { SessionResponse } from "../types/account.dto";
import { config } from "./config";

const mockSessionKey = "ia-logs:mock-session:v1";
const listeners = new Set<(session: SessionResponse | null) => void>();
let sessionInMemory: SessionResponse | null = null;
let useSessionStorageFallback = false;

export function currentSession(): SessionResponse | null {
  let session = sessionInMemory;
  if (
    config.useMocks &&
    typeof window !== "undefined" &&
    !useSessionStorageFallback
  ) {
    try {
      const stored = window.localStorage.getItem(mockSessionKey);
      session = stored ? (JSON.parse(stored) as SessionResponse) : null;
    } catch {
      // Browser storage can be unavailable in a private or embedded context.
    }
  }
  return session && Date.parse(session.expiresAt) > Date.now() ? session : null;
}

export function setSession(session: SessionResponse | null): void {
  sessionInMemory = session;
  if (config.useMocks && typeof window !== "undefined") {
    try {
      if (session)
        window.localStorage.setItem(mockSessionKey, JSON.stringify(session));
      else window.localStorage.removeItem(mockSessionKey);
      useSessionStorageFallback = false;
    } catch {
      useSessionStorageFallback = true;
      // The current page can still use its in-memory session.
    }
  }
  for (const listener of listeners) listener(session);
}

export function clearSessionIfCurrent(previous: SessionResponse | null): void {
  const active = currentSession();
  if (!active || active.csrfToken === previous?.csrfToken) setSession(null);
}

export function subscribeToSession(
  listener: (session: SessionResponse | null) => void,
): () => void {
  listeners.add(listener);
  function onStorage(event: StorageEvent) {
    if (event.key === mockSessionKey || event.key === null)
      listener(currentSession());
  }
  if (config.useMocks) window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    if (config.useMocks) window.removeEventListener("storage", onStorage);
  };
}
