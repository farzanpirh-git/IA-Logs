import type { ReactNode } from "react";
import { button, field } from "../ui";
import { sourceFields, type Scope } from "./report";
import type { SourceOptions } from "@/types/logs.dto";

const row = "flex flex-wrap items-end gap-2.5";
function Filter({
  title,
  children,
  grow,
}: {
  title: string;
  children: ReactNode;
  grow?: boolean;
}) {
  return (
    <label
      className={
        "grid max-w-full gap-1 text-[.85rem] font-[650] max-[650px]:grow " +
        (grow ? "min-w-[min(190px,100%)] flex-1" : "")
      }
    >
      {title}
      {children}
    </label>
  );
}

export default function Filters({
  scope,
  change,
  sources,
  defaults,
  valid,
}: {
  scope: Scope;
  change: (scope: Scope) => void;
  sources?: SourceOptions;
  defaults: Scope;
  valid: boolean;
}) {
  function update(key: keyof Scope, value: string) {
    change({ ...scope, [key]: value });
  }
  function setPreset(preset: string) {
    if (preset === "custom") return update("preset", preset);
    const end = Date.parse(defaults.to + "Z");
    change({
      ...scope,
      preset,
      from: new Date(end - Number(preset) * 60000).toISOString().slice(0, 16),
      to: defaults.to,
    });
  }
  return (
    <form
      className="mb-[15px] grid gap-3"
      onSubmit={(event) => event.preventDefault()}
    >
      <div className={row}>
        <Filter title="Time range">
          <select
            className={field}
            value={scope.preset}
            onChange={(e) => setPreset(e.target.value)}
          >
            <option value="15">Last 15 minutes</option>
            <option value="30">Last 30 minutes</option>
            <option value="60">Last hour</option>
            <option value="1440">Last 24 hours</option>
            <option value="10080">Last 7 days</option>
            <option value="43200">Last 30 days</option>
            <option value="129600">Last 90 days</option>
            <option value="custom">Custom range</option>
          </select>
        </Filter>
        {(["from", "to"] as const).map((key) => (
          <Filter key={key} title={key === "from" ? "From (UTC)" : "To (UTC)"}>
            <input
              className={field}
              type="datetime-local"
              required
              value={scope[key]}
              aria-invalid={!valid}
              aria-describedby={valid ? undefined : "range-error"}
              onChange={(e) =>
                change({ ...scope, [key]: e.target.value, preset: "custom" })
              }
            />
          </Filter>
        ))}
      </div>
      {!valid && (
        <p
          role="status"
          id="range-error"
          className="text-[.85rem] text-[#9d2146]"
        >
          Enter both times. The To time must be later than From.
        </p>
      )}
      <fieldset className="min-w-0 rounded-[9px] border border-line px-3 pt-2 pb-3">
        <legend className="px-[5px] text-[.84rem] font-[650]">
          Kubernetes source
        </legend>
        <div className={row}>
          {sourceFields.map((key, index) => {
            const options = new Set([
              ...(sources?.[`${key}s`] ?? []),
              scope[key],
            ]);
            return (
              <Filter key={key} title={key[0].toUpperCase() + key.slice(1)}>
                <select
                  className={field}
                  value={scope[key]}
                  onChange={(e) => {
                    const next = { ...scope, [key]: e.target.value };
                    for (const child of sourceFields.slice(index + 1))
                      next[child] = "";
                    change(next);
                  }}
                >
                  <option value="">All {key}s</option>
                  {[...options]
                    .filter(Boolean)
                    .sort()
                    .map((value) => (
                      <option key={value}>{value}</option>
                    ))}
                </select>
              </Filter>
            );
          })}
        </div>
      </fieldset>
      <div className={row}>
        <Filter title="Priority">
          <select
            className={field}
            value={scope.priority}
            onChange={(e) => update("priority", e.target.value)}
          >
            <option value="">All priorities</option>
            <option>P1</option>
            <option>P2</option>
            <option>P3</option>
            <option value="P4">P4 · Low</option>
          </select>
        </Filter>
        <Filter title="Service">
          <select
            className={field}
            value={scope.service}
            onChange={(e) => update("service", e.target.value)}
          >
            <option value="">All services</option>
            {[...new Set([...(sources?.services ?? []), scope.service])]
              .filter(Boolean)
              .map((value) => (
                <option key={value}>{value}</option>
              ))}
          </select>
        </Filter>
        <Filter title="Events / min">
          <select
            className={field}
            value={scope.rate}
            onChange={(e) => update("rate", e.target.value)}
          >
            <option value="0">Any rate</option>
            <option value="1">At least 1</option>
            <option value="3">At least 3</option>
            <option value="5">At least 5</option>
          </select>
        </Filter>
        <Filter title="Search message" grow>
          <input
            className={field}
            type="search"
            placeholder="e.g. connection refused"
            value={scope.search}
            onChange={(e) => update("search", e.target.value)}
          />
        </Filter>
        <button
          className={button}
          type="button"
          onClick={() => change(defaults)}
        >
          Reset
        </button>
      </div>
    </form>
  );
}
