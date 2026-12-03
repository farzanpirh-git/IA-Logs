"use client";

import { useState } from "react";
import {
  actions,
  button,
  feedback,
  field,
  item,
  Label,
  Panel,
  primary,
  small,
  stack,
} from "../ui";

export default function Recipients({ initial }: { initial: string[] }) {
  const [recipients, setRecipients] = useState(initial);
  const [status, setStatus] = useState("");
  return (
    <Panel title="Alert recipients">
      <div className={stack}>
        <small className={small}>
          Every alert uses this shared email list.
        </small>
        <ul className={stack}>
          {recipients.map((email) => (
            <li
              key={email}
              className={
                item + " flex flex-wrap items-center justify-between gap-2"
              }
            >
              <span className="wrap-anywhere">{email}</span>
              <button
                className={button}
                aria-label={"Remove " + email}
                onClick={() => {
                  setRecipients(recipients.filter((value) => value !== email));
                  setStatus("Recipient removed.");
                }}
              >
                Remove
              </button>
            </li>
          ))}
          {!recipients.length && (
            <li className="text-muted">
              Add a recipient to enable email delivery.
            </li>
          )}
        </ul>
        <form
          className={stack}
          onSubmit={(event) => {
            event.preventDefault();
            const form = event.currentTarget;
            const email = String(new FormData(form).get("email")).trim();
            if (
              recipients.some(
                (value) => value.toLowerCase() === email.toLowerCase(),
              )
            )
              return setStatus("This address is already on the list.");
            setRecipients([...recipients, email]);
            form.reset();
            setStatus("Recipient added.");
          }}
        >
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
            <button className={primary}>Add recipient</button>
          </div>
        </form>
        <p role="status" className={feedback + " min-h-[1.3em]"}>
          {status}
        </p>
      </div>
    </Panel>
  );
}
