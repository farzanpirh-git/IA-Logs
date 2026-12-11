import type { PriorityFilter, ReportScope } from "@/types/logs.dto";

export const sourceFields = [
  "cluster",
  "namespace",
  "node",
  "pod",
  "container",
] as const;

export function reportForm(range: Pick<ReportScope, "from" | "to">) {
  return {
    preset: "60",
    from: range.from.slice(0, 16),
    to: range.to.slice(0, 16),
    cluster: "",
    namespace: "",
    node: "",
    pod: "",
    container: "",
    priority: "",
    service: "",
    rate: "0",
    search: "",
  };
}

export type Scope = ReturnType<typeof reportForm>;

export function toReportScope({
  from,
  to,
  priority,
  service,
  rate,
  search,
  ...rest
}: Scope): ReportScope | null {
  const start = Date.parse(from + "Z");
  const end = Date.parse(to + "Z");
  const minEventsPerMinute = Number(rate);
  if (
    !(start < end) ||
    !Number.isFinite(minEventsPerMinute) ||
    minEventsPerMinute < 0
  )
    return null;
  return {
    ...Object.fromEntries(
      sourceFields.filter((key) => rest[key]).map((key) => [key, rest[key]]),
    ),
    from: new Date(start).toISOString(),
    to: new Date(end).toISOString(),
    priority: priority === "unassessed" ? "P4" : ["P1", "P2", "P3", "P4"].includes(priority)
      ? (priority as PriorityFilter)
      : undefined,
    service: service || undefined,
    minEventsPerMinute: minEventsPerMinute || undefined,
    search: search.trim() || undefined,
  };
}

export function utc(time: string) {
  return time.slice(0, 19).replace("T", " ");
}
