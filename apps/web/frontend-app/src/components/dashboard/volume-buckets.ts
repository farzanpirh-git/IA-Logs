import type { DashboardResponse } from "../../types/logs.dto";

export const volumePriorities = ["P1", "P2", "P3", "P4"] as const;

function formatUtc(time: number) {
  return new Date(time)
    .toISOString()
    .replace("T", " ")
    .replace(/(?:\.000)?Z$/, "");
}

export function describeVolumeBuckets(
  report: Pick<DashboardResponse, "scope" | "intervalSeconds" | "buckets">,
) {
  const from = Date.parse(report.scope.from);
  const to = Date.parse(report.scope.to);
  return report.buckets.map((bucket) => {
    const bucketStart = Date.parse(bucket.startAt);
    // The API counts events within the selected report scope, including edge buckets.
    const start = formatUtc(Math.max(bucketStart, from));
    const end = formatUtc(
      Math.min(bucketStart + report.intervalSeconds * 1000, to),
    );
    const counts = volumePriorities.map((priority) => (bucket.counts[priority] ?? 0) + (priority === "P4" ? (bucket.counts.unassessed ?? 0) : 0));
    const total = counts.reduce((sum, count) => sum + count, 0);
    const priorityCounts = volumePriorities
      .map((priority, index) => priority + ": " + counts[index].toLocaleString("en-US"))
      .join(" · ");
    return {
      start,
      end,
      counts,
      total,
      tooltip: `${start} to ${end} UTC (end exclusive) · Total: ${total.toLocaleString("en-US")} events · ${priorityCounts}`,
    };
  });
}
