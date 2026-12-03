"use client";

import { useRef, useState } from "react";
import {
  createAlertRecipient,
  deleteAlertRecipient,
} from "@/services/alerts.service";
import type { AlertRecipient } from "@/types/alerts.dto";
import {
  MutationButton,
  MutationFeedback,
  useMutation,
} from "../MutationState";
import {
  actions,
  button,
  field,
  heading,
  item,
  Label,
  Panel,
  small,
  stack,
} from "../ui";

export default function Recipients({
  recipients,
}: {
  recipients: AlertRecipient[];
}) {
  const [list, setList] = useState(recipients);
  const [selected, setSelected] = useState<AlertRecipient>();
  const [notice, setNotice] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const create = useMutation();
  const remove = useMutation();

  return (
    <Panel title="Alert recipients">
      <div className={stack}>
        <small className={small}>
          Every alert uses this shared email list.
        </small>
        {list.length ? (
          <ul className={stack}>
            {list.map((recipient) => (
              <li
                key={recipient.id}
                className={
                  item + " flex flex-wrap items-center justify-between gap-2"
                }
              >
                <span className="wrap-anywhere">{recipient.email}</span>
                <button
                  type="button"
                  className={button}
                  aria-label={"Remove " + recipient.email}
                  disabled={remove.pending}
                  onClick={() => {
                    setSelected(recipient);
                    setNotice("");
                    remove.clear();
                    dialog.current?.showModal();
                  }}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted">No alert recipients configured.</p>
        )}
        <form
          className={stack}
          onSubmit={(event) => {
            event.preventDefault();
            const form = event.currentTarget;
            const email = String(new FormData(form).get("email") ?? "");
            setNotice("");
            void create.run(async () => {
              const recipient = await createAlertRecipient({ email });
              setList((current) => [...current, recipient]);
              form.reset();
              return "Recipient added.";
            });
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
            <MutationButton pending={create.pending}>
              Add recipient
            </MutationButton>
          </div>
          <MutationFeedback {...create} />
          {notice && (
            <p role="status" className="text-sm text-[#235e4b]">
              {notice}
            </p>
          )}
        </form>
        <dialog
          ref={dialog}
          aria-labelledby="remove-recipient-title"
          className="fixed inset-0 m-auto w-[min(440px,calc(100%-32px))] rounded-xl border border-line bg-white p-5 shadow-lg backdrop:bg-[#172541a0]"
          onCancel={(event) => {
            if (remove.pending) event.preventDefault();
          }}
        >
          <div className={stack}>
            <h3 id="remove-recipient-title" className={heading}>
              Remove alert recipient?
            </h3>
            <p className="wrap-anywhere">
              {selected?.email} will stop receiving future alerts.
            </p>
            <div className={actions}>
              <MutationButton
                type="button"
                secondary
                disabled={remove.pending}
                onClick={() => dialog.current?.close()}
              >
                Cancel
              </MutationButton>
              <MutationButton
                type="button"
                pending={remove.pending}
                onClick={() => {
                  if (!selected) return;
                  void remove.run(async () => {
                    await deleteAlertRecipient(selected.id);
                    setList((current) =>
                      current.filter((item) => item.id !== selected.id),
                    );
                    setNotice("Recipient removed.");
                    dialog.current?.close();
                  });
                }}
              >
                Remove recipient
              </MutationButton>
            </div>
            <MutationFeedback {...remove} />
          </div>
        </dialog>
      </div>
    </Panel>
  );
}
