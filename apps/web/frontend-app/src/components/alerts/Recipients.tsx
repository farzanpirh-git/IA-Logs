"use client";

import {
  actions,
  button,
  field,
  item,
  Label,
  Panel,
  primary,
  small,
  stack,
} from "../ui";
import type { AlertRecipient } from "@/types/alerts.dto";

export default function Recipients({
  recipients,
}: {
  recipients: AlertRecipient[];
}) {
  return (
    <Panel title="Alert recipients">
      <div className={stack}>
        <small className={small}>
          Every alert uses this shared email list.
        </small>
        {recipients.length ? (
          <ul className={stack}>
            {recipients.map(({ id, email }) => (
              <li
                key={id}
                className={
                  item + " flex flex-wrap items-center justify-between gap-2"
                }
              >
                <span className="wrap-anywhere">{email}</span>
                <button
                  className={button}
                  aria-label={"Remove " + email}
                  disabled
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted">No alert recipients configured.</p>
        )}
        <form className={stack} onSubmit={(event) => event.preventDefault()}>
          <Label title="Recipient email">
            <input
              className={field}
              name="email"
              type="email"
              placeholder="oncall@example.test"
              required
            />
          </Label>
          <div className={actions}>
            <button className={primary} disabled>
              Add recipient
            </button>
          </div>
        </form>
      </div>
    </Panel>
  );
}
