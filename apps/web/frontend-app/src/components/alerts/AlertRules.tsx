"use client";

import { useState } from "react";
import { previewAlertRule, updateAlertRule } from "@/services/alerts.service";
import type {
  AlertRulesResponse,
  UpdateAlertRuleRequest,
} from "@/types/alerts.dto";
import {
  MutationButton,
  MutationFeedback,
  useMutation,
} from "../MutationState";
import {
  actions,
  field,
  item,
  Label,
  pair,
  Panel,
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
  const { defaults } = data;
  const [templates, setTemplates] = useState(data.templates);
  const [testing, setTesting] = useState(false);
  const write = useMutation();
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
    write.clear();
  }
  function update(key: keyof Draft, value: string) {
    setDraft({ ...draft, [key]: value });
    write.clear();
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
        <form
          className={stack}
          onSubmit={(event) => {
            event.preventDefault();
            const test =
              (event.nativeEvent as SubmitEvent).submitter?.getAttribute(
                "value",
              ) === "test";
            setTesting(test);
            const payload: UpdateAlertRuleRequest =
              draft.policy === "Always eligible"
                ? {
                    policy: "always_eligible",
                    threshold: Number(draft.threshold),
                    windowMinutes: Number(draft.window),
                  }
                : { policy: draft.policy === "Muted" ? "muted" : "default" };
            void write.run(async () => {
              if (test) {
                const preview = await previewAlertRule(id, payload);
                const delivery = preview.recipients.length
                  ? " Recipients: " + preview.recipients.join(", ") + "."
                  : "";
                const status = preview.qualifies
                  ? "The rule qualifies on sample logs."
                  : "The rule did not qualify on sample logs.";
                return (
                  status +
                  " Peak: " +
                  preview.peakMatchingEvents +
                  " matching events." +
                  delivery
                );
              }
              const rule = await updateAlertRule(id, payload);
              setTemplates((current) =>
                current.map((item) =>
                  item.template.id === id ? { ...item, rule } : item,
                ),
              );
              return "Alert policy saved.";
            });
          }}
        >
          <Label title="Log template">
            <select
              className={field + " w-full"}
              value={id}
              disabled={write.pending}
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
              disabled={write.pending}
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
                  disabled={write.pending}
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
                  disabled={write.pending}
                  onChange={(e) => update("window", e.target.value)}
                  required
                />
              </Label>
            </div>
          )}
          <div className={actions}>
            <MutationButton
              type="submit"
              pending={write.pending && !testing}
              disabled={write.pending}
            >
              Save policy
            </MutationButton>
            <MutationButton
              type="submit"
              value="test"
              secondary
              pending={write.pending && testing}
              disabled={write.pending}
            >
              Test with sample logs
            </MutationButton>
          </div>
          <MutationFeedback {...write} />
        </form>
        {templates
          .filter(({ rule }) => rule.policy !== "default")
          .map(({ template, rule }) => (
            <article key={template.id} className={item}>
              <button
                className={textButton}
                disabled={write.pending}
                onClick={() => edit(template.id)}
              >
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
