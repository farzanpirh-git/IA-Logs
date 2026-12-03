"use client";

import { useState } from "react";
import type { AlertRulesResponse } from "@/types/alerts.dto";
import {
  actions,
  button,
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

type Draft = { policy: string; threshold: string; window: string };
const labels = {
  default: "Default",
  always_eligible: "Always eligible",
  muted: "Muted",
} as const;

export default function AlertRules({
  data,
  initial,
}: {
  data: AlertRulesResponse;
  initial?: string;
}) {
  const { templates, defaults } = data;
  function draftFor(id: string): Draft {
    const rule = templates.find((item) => item.template.id === id)?.rule;
    return {
      policy: labels[rule?.policy ?? "default"],
      threshold: String(
        rule?.policy === "always_eligible"
          ? rule.threshold
          : defaults.threshold,
      ),
      window: String(
        rule?.policy === "always_eligible"
          ? rule.windowMinutes
          : defaults.windowMinutes,
      ),
    };
  }
  const [id, setId] = useState(
    templates.find((item) => item.template.id === initial)?.template.id ??
      templates[0]?.template.id ??
      "",
  );
  const [draft, setDraft] = useState(() => draftFor(id));
  function edit(id: string) {
    setId(id);
    setDraft(draftFor(id));
  }
  function update(key: keyof Draft, value: string) {
    setDraft({ ...draft, [key]: value });
  }
  if (!templates.length)
    return (
      <Panel title="Alert rules">
        <p className="text-muted">No log templates are available.</p>
      </Panel>
    );
  return (
    <Panel title="Alert rules">
      <div className={stack}>
        <form className={stack} onSubmit={(event) => event.preventDefault()}>
          <Label title="Log template">
            <select
              className={field + " w-full"}
              value={id}
              onChange={(e) => edit(e.target.value)}
            >
              {templates.map(({ template, priority }) => (
                <option key={template.id} value={template.id}>
                  {priority} · {template.service} · {template.normalizedPattern}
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
                ? `${defaults.priority} templates qualify at ${defaults.threshold} matching events within ${defaults.windowMinutes} minutes.`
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
            <button className={primary} disabled>
              Save policy
            </button>
            <button className={button} type="button" disabled>
              Test with sample logs
            </button>
          </div>
        </form>
        {templates
          .filter(({ rule }) => rule.policy !== "default")
          .map(({ template, rule }) => (
            <article key={template.id} className={item}>
              <button className={textButton} onClick={() => edit(template.id)}>
                {template.normalizedPattern}
              </button>
              <p className={small}>
                {labels[rule.policy]}
                {rule.policy === "always_eligible" &&
                  ` · ${rule.threshold} events in ${rule.windowMinutes} min`}
              </p>
            </article>
          ))}
      </div>
    </Panel>
  );
}
