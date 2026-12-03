"use client";

import { useState } from "react";
import {
  actions,
  button,
  feedback,
  field,
  item,
  Label,
  pair,
  Panel,
  primary,
  small,
  stack,
  textButton,
} from "../ui";

type Template = { id: string; label: string; peak: number };
type Rule = { policy: string; threshold: string; window: string };
const defaults: Rule = { policy: "Default", threshold: "5", window: "5" };

export default function AlertRules({
  templates,
  initial,
}: {
  templates: Template[];
  initial?: string;
}) {
  const [id, setId] = useState(
    templates.find((t) => t.id === initial)?.id ?? templates[0].id,
  );
  const [rules, setRules] = useState<Record<string, Rule>>({});
  const [draft, setDraft] = useState(defaults);
  const [status, setStatus] = useState("");
  function edit(id: string) {
    setId(id);
    setDraft(rules[id] ?? defaults);
    setStatus("");
  }
  function update(key: keyof Rule, value: string) {
    setDraft({ ...draft, [key]: value });
    setStatus("");
  }
  return (
    <Panel title="Alert rules">
      <div className={stack}>
        <form
          className={stack}
          onSubmit={(event) => {
            event.preventDefault();
            if (
              (
                (event.nativeEvent as SubmitEvent)
                  .submitter as HTMLButtonElement
              )?.value === "test"
            ) {
              if (draft.policy === "Muted")
                return setStatus("This template is muted.");
              if (draft.policy === "Default" && id !== "payments")
                return setStatus(
                  "The default policy only alerts on P1 templates.",
                );
              const template = templates.find((t) => t.id === id)!;
              return setStatus(
                "Sample peak: " +
                  template.peak +
                  " matching events in a 5-minute interval.",
              );
            }
            setRules({ ...rules, [id]: draft });
            setStatus("Alert policy saved for this preview.");
          }}
        >
          <Label title="Log template">
            <select
              className={field + " w-full"}
              value={id}
              onChange={(e) => edit(e.target.value)}
            >
              {templates.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.label}
                </option>
              ))}
            </select>
          </Label>
          <Label title="Alert policy">
            <select
              className={field}
              value={draft.policy}
              onChange={(e) => update("policy", e.target.value)}
            >
              <option>Default</option>
              <option>Always eligible</option>
              <option>Muted</option>
            </select>
            <small className={small}>
              {draft.policy === "Default"
                ? "P1 templates qualify at 5 matching events within 5 minutes."
                : draft.policy === "Muted"
                  ? "Suppress email alerts for this template at every priority."
                  : "This template can alert at any priority once it reaches the threshold below."}
            </small>
          </Label>
          {draft.policy === "Always eligible" && (
            <div className={pair}>
              <Label title="Minimum matching events">
                <input
                  className={field}
                  type="number"
                  min="1"
                  value={draft.threshold}
                  onChange={(e) => update("threshold", e.target.value)}
                  required
                />
              </Label>
              <Label title="Within (minutes)">
                <input
                  className={field}
                  type="number"
                  min="1"
                  value={draft.window}
                  onChange={(e) => update("window", e.target.value)}
                  required
                />
              </Label>
            </div>
          )}
          <div className={actions}>
            <button className={primary}>Save policy</button>
            <button className={button} value="test">
              Test with sample logs
            </button>
          </div>
          <p role="status" className={feedback + " min-h-[1.3em]"}>
            {status}
          </p>
        </form>
        {templates
          .filter((t) => rules[t.id] && rules[t.id].policy !== "Default")
          .map((t) => (
            <article key={t.id} className={item}>
              <button className={textButton} onClick={() => edit(t.id)}>
                {t.label.split(" · ")[2]}
              </button>
              <p className={small}>
                {rules[t.id].policy}
                {rules[t.id].policy === "Always eligible" &&
                  " · " +
                    rules[t.id].threshold +
                    " events in " +
                    rules[t.id].window +
                    " min"}
              </p>
            </article>
          ))}
      </div>
    </Panel>
  );
}
