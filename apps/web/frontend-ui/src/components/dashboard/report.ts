import type { Priority } from "../ui";

export type Pattern = {
  id: string;
  priority: Priority;
  service: string;
  message: string;
  reason: string;
  counts: number[];
};
export const sourceFields = [
  "cluster",
  "namespace",
  "node",
  "pod",
  "container",
] as const;
export type SourceField = (typeof sourceFields)[number];
export const initialScope = {
  preset: "60",
  from: "2026-11-27T09:00",
  to: "2026-11-27T10:00",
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
export type Scope = typeof initialScope;
export type LogEvent = Record<SourceField, string> & {
  time: number;
  id: string;
};
export type Group = { pattern: Pattern; events: LogEvent[] };

export function utc(time: number) {
  return new Date(time).toISOString().slice(0, 19).replace("T", " ");
}

// Expand the reference chart's five-minute counts for the local event drill-down.
export function expandPattern(pattern: Pattern): Group {
  const start = Date.parse(initialScope.from + "Z");
  const current = pattern.counts.flatMap((count, slot) =>
    Array.from({ length: count }, (_, index) => {
      const replica = (index % 3) + 1;
      const staging = replica === 3;
      return {
        id: [pattern.id, slot, index + 1].join("-"),
        time:
          start +
          (slot * 300 + Math.floor(((index + 1) * 300) / (count + 1))) * 1000,
        cluster: staging ? "eks-staging" : "eks-production",
        namespace: staging
          ? "sandbox"
          : pattern.service === "order-service"
            ? "fulfillment"
            : "commerce",
        node: staging ? "staging-node-01" : "production-node-0" + replica,
        pod: pattern.service + "-" + replica,
        container: pattern.service,
      };
    }),
  );
  return { pattern, events: current };
}

export function sampleGroups(patterns: Pattern[]) {
  let offset = 0;
  return patterns.map((pattern) => {
    const group = expandPattern(pattern);
    const historical = group.events.filter(
      (_, index) => (offset + index) % 8 === 0,
    );
    offset += group.events.length;
    const history = [61, 35, 18, 2].flatMap((days) =>
      historical.map((event) => ({
        ...event,
        id: event.id + "-history-" + days,
        time: event.time - days * 86400000,
      })),
    );
    return { pattern, events: [...history, ...group.events] };
  });
}

export function matchingGroups(
  groups: Group[],
  scope: Scope,
  from: number,
  to: number,
): Group[] {
  if (!(from < to)) return [];
  const minutes = (to - from) / 60000;
  return groups.flatMap(({ pattern, events }) => {
    if (
      (scope.priority && pattern.priority !== scope.priority) ||
      (scope.service && scope.service !== pattern.service) ||
      !pattern.message.toLowerCase().includes(scope.search.trim().toLowerCase())
    )
      return [];
    const matching = events.filter(
      (event) =>
        event.time >= from &&
        event.time < to &&
        sourceFields.every((key) => !scope[key] || event[key] === scope[key]),
    );
    return matching.length && matching.length / minutes >= Number(scope.rate)
      ? [{ pattern, events: matching }]
      : [];
  });
}
