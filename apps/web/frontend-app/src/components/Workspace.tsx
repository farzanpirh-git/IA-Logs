"use client";

import { useEffect, useState, type ReactNode } from "react";
import {
  demoCredentials,
  getSession,
  login,
  logout,
  subscribeToSession,
} from "@/services/account.service";
import type { SessionResponse } from "@/types/account.dto";
import { MutationButton, MutationFeedback, useMutation } from "./MutationState";
import { ReadState, useRead } from "./ReadState";
import Sidebar from "./Sidebar";
import AccountForm from "./settings/AccountForm";
import { actions, field, Label, Panel, pill, small, stack } from "./ui";

function SignIn({
  onSignedIn,
}: {
  onSignedIn: (session: SessionResponse) => void;
}) {
  const write = useMutation();
  return (
    <Panel title="Sign in to IA-Logs">
      <form
        className={stack}
        onSubmit={(event) => {
          event.preventDefault();
          const data = new FormData(event.currentTarget);
          void write.run(async () => {
            const session = await login({
              username: String(data.get("username") ?? ""),
              password: String(data.get("password") ?? ""),
            });
            onSignedIn(session);
          });
        }}
      >
        <Label title="Username">
          <input
            className={field}
            name="username"
            autoComplete="username"
            required
          />
        </Label>
        <Label title="Password">
          <input
            className={field}
            name="password"
            type="password"
            autoComplete="current-password"
            required
          />
        </Label>
        {demoCredentials && (
          <p className={small}>
            Demo account <strong>{demoCredentials.username}</strong> /{" "}
            <strong>{demoCredentials.password}</strong>
          </p>
        )}
        <div className={actions}>
          <MutationButton pending={write.pending}>Sign in</MutationButton>
        </div>
        <MutationFeedback {...write} />
      </form>
    </Panel>
  );
}

export default function Workspace({ children }: { children: ReactNode }) {
  const [latest, setLatest] = useState<SessionResponse | null>();
  const read = useRead("session", getSession);
  const session = latest === undefined ? read.data : latest;
  const signOut = useMutation();

  useEffect(() => subscribeToSession(setLatest), []);
  useEffect(() => {
    if (!session) return;
    const delay = Math.min(
      2_147_483_647,
      Math.max(0, Date.parse(session.expiresAt) - Date.now()),
    );
    const timer = window.setTimeout(() => setLatest(null), delay);
    return () => window.clearTimeout(timer);
  }, [session]);

  const signOutControl = (
    <MutationButton
      type="button"
      secondary
      pending={signOut.pending}
      onClick={() =>
        void signOut.run(async () => {
          await logout();
          setLatest(null);
        })
      }
    >
      Sign out
    </MutationButton>
  );
  if (!session || session.account.mustChangePassword) {
    return (
      <main className="mx-auto mt-[clamp(24px,10vh,100px)] max-w-md px-4">
        {session === undefined ? (
          <ReadState label="session" {...read} />
        ) : session ? (
          <Panel title="Change your password">
            <p className="mb-3 text-muted">
              Enter the password you just signed in with, then choose a new password of at least 8 characters.
            </p>
            <AccountForm initial={session.account} forcePassword />
            <div className="mt-3">
              {signOutControl}
              <MutationFeedback {...signOut} />
            </div>
          </Panel>
        ) : (
          <SignIn onSignedIn={setLatest} />
        )}
      </main>
    );
  }
  return (
    <div className="grid min-h-screen grid-cols-[225px_minmax(0,1fr)] max-[920px]:grid-cols-[175px_minmax(0,1fr)] max-[650px]:block">
      <Sidebar />
      <main className="m-auto w-full min-w-0 max-w-[1550px] px-[clamp(16px,3.3vw,50px)] pt-[26px] pb-[38px] max-[650px]:pt-3.5">
        <header className="mb-[25px] flex flex-wrap items-center justify-between gap-2 border-b border-line pb-[21px] max-[650px]:mb-4 max-[650px]:pb-3">
          <strong className="text-[.88rem]">OPERATIONS WORKSPACE</strong>
          <div className={actions}>
            <span className={pill + " bg-[#e9effa] text-[#375172]"}>
              {session.account.username}
            </span>
            {signOutControl}
            <MutationFeedback {...signOut} />
          </div>
        </header>
        {children}
        <footer className="mt-[18px] text-[.83rem] text-muted">
          IA-Logs · SRE workspace
        </footer>
      </main>
    </div>
  );
}
