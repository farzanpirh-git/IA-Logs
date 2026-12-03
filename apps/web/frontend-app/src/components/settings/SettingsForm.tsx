"use client";

import { useState, type ReactNode } from "react";
import {
  MutationButton,
  MutationFeedback,
  useMutation,
} from "../MutationState";
import { actions, stack } from "../ui";

export default function SettingsForm({
  children,
  save,
  onSave,
  onTest,
}: {
  children: ReactNode;
  save: string;
  onSave: (data: FormData) => Promise<object>;
  onTest?: (data: FormData) => Promise<string>;
}) {
  const write = useMutation();
  const [testing, setTesting] = useState(false);
  return (
    <form
      className={stack}
      onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const data = new FormData(form);
        const test =
          (event.nativeEvent as SubmitEvent).submitter?.getAttribute(
            "value",
          ) === "test";
        setTesting(test);
        void write.run(async () => {
          if (test && onTest) return onTest(data);
          const saved = await onSave(data);
          for (const name of Object.keys(saved)) {
            const value: unknown = Reflect.get(saved, name);
            const input = form.elements.namedItem(name);
            if (
              input instanceof HTMLInputElement ||
              input instanceof HTMLTextAreaElement
            ) {
              if (
                typeof value === "string" ||
                typeof value === "number" ||
                value === null
              ) {
                input.value = value === null ? "" : String(value);
              }
            }
          }
          return "Settings saved.";
        });
      }}
    >
      {children}
      <div className={actions}>
        <MutationButton
          type="submit"
          pending={write.pending && !testing}
          disabled={write.pending}
        >
          {save}
        </MutationButton>
        {onTest && (
          <MutationButton
            secondary
            type="submit"
            value="test"
            pending={write.pending && testing}
            disabled={write.pending}
          >
            Test connection
          </MutationButton>
        )}
      </div>
      <MutationFeedback {...write} />
    </form>
  );
}
