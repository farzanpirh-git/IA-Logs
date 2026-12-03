"use client";

import { useId, useState } from "react";
import { updateAccount } from "@/services/account.service";
import type { Account, UpdateAccountRequest } from "@/types/account.dto";
import {
  MutationButton,
  MutationFeedback,
  useMutation,
} from "../MutationState";
import { actions, field, Label, pair, small, stack } from "../ui";

export default function AccountForm({
  initial,
  forcePassword = false,
}: {
  initial: Account;
  forcePassword?: boolean;
}) {
  const [account, setAccount] = useState(initial);
  const [version, setVersion] = useState(0);
  const passwordHelpId = useId();
  const write = useMutation();
  return (
    <form
      key={version}
      className={stack}
      onSubmit={(event) => {
        event.preventDefault();
        const values = new FormData(event.currentTarget);
        const username = String(values.get("username") ?? "").trim();
        const email = String(values.get("email") ?? "").trim();
        const newPassword = String(values.get("newPassword") ?? "");
        const payload: UpdateAccountRequest = {
          currentPassword: String(values.get("currentPassword") ?? ""),
        };
        if (!forcePassword && username !== account.username)
          payload.username = username;
        if (!forcePassword && email !== (account.email ?? ""))
          payload.email = email;
        if (newPassword) payload.newPassword = newPassword;
        void write.run(async () => {
          const session = await updateAccount(payload);
          setAccount(session.account);
          setVersion(version + 1);
          return "Account settings saved.";
        });
      }}
    >
      {!forcePassword && (
        <div className={pair}>
          <Label title="Username">
            <input
              className={field}
              name="username"
              defaultValue={account.username}
              autoComplete="username"
              required
            />
          </Label>
          <Label title="Email address">
            <input
              className={field}
              name="email"
              type="email"
              defaultValue={account.email ?? ""}
              autoComplete="email"
            />
          </Label>
        </div>
      )}
      <Label title="Current password">
        <input
          className={field}
          name="currentPassword"
          type="password"
          autoComplete="current-password"
          required
        />
      </Label>
      <div className="grid gap-[5px]">
        <Label title="New password">
          <input
            className={field}
            name="newPassword"
            type="password"
            autoComplete="new-password"
            aria-describedby={forcePassword ? undefined : passwordHelpId}
            required={forcePassword}
            minLength={8}
          />
        </Label>
        {!forcePassword && (
          <small id={passwordHelpId} className={small}>
            Leave blank to keep your current password.
          </small>
        )}
      </div>
      <div className={actions}>
        <MutationButton pending={write.pending}>
          {forcePassword ? "Change password" : "Save account settings"}
        </MutationButton>
      </div>
      <MutationFeedback {...write} />
    </form>
  );
}
