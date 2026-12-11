import assert from "node:assert/strict";
import test from "node:test";
import { describeVolumeBuckets } from "./volume-buckets";

const novemberCounts = { P1: 1023, P2: 263, P3: 1093, P4: 621 };
const decemberCounts = { P1: 20414, P2: 5013, P3: 22091, P4: 12482 };
const empty = { P1: 0, P2: 0, P3: 0, P4: 0 };
const to = "2026-12-07T12:00:00Z";

test("Last 7 days labels daily counts and clips both partial edge buckets", () => {
  const bins = describeVolumeBuckets({
    scope: { from: "2026-11-30T12:00:00Z", to },
    intervalSeconds: 86_400,
    buckets: [
      { startAt: "2026-11-30T00:00:00Z", counts: novemberCounts },
      { startAt: "2026-12-01T00:00:00Z", counts: decemberCounts },
      { startAt: "2026-12-07T00:00:00Z", counts: empty },
    ],
  });
  assert.deepEqual(
    bins.map(({ start, end, total }) => [start, end, total]),
    [
      ["2026-11-30 12:00:00", "2026-12-01 00:00:00", 3_000],
      ["2026-12-01 00:00:00", "2026-12-02 00:00:00", 60_000],
      ["2026-12-07 00:00:00", "2026-12-07 12:00:00", 0],
    ],
  );
  assert.equal(
    bins.reduce((sum, bin) => sum + bin.total, 0),
    63_000,
  );
});

test("Last 90 days keeps the supplied 7-day interval and all priority totals", () => {
  const bins = describeVolumeBuckets({
    scope: { from: "2026-09-08T12:00:00Z", to },
    intervalSeconds: 604_800,
    buckets: [
      {
        startAt: "2026-11-24T12:00:00Z",
        counts: { P1: 21437, P2: 5276, P3: 23184, P4: 13103 },
      },
      { startAt: "2026-12-01T12:00:00Z", counts: empty },
    ],
  });
  assert.equal(
    bins[0].tooltip,
    "2026-11-24 12:00:00 to 2026-12-01 12:00:00 UTC (end exclusive) · Total: 63,000 events · P1: 21,437 · P2: 5,276 · P3: 23,184 · P4: 13,103",
  );
  assert.equal(bins[1].end, "2026-12-07 12:00:00");
  assert.equal(
    bins.reduce((sum, bin) => sum + bin.total, 0),
    63_000,
  );
});

test("Legacy Unassessed events fold into the final P4 category", () => {
  const [bin] = describeVolumeBuckets({
    scope: { from: "2026-12-10T12:00:00Z", to: "2026-12-10T12:01:00Z" },
    intervalSeconds: 60,
    buckets: [{ startAt: "2026-12-10T12:00:00Z", counts: { P1: 0, P2: 0, P3: 0, P4: 2, unassessed: 3 } }],
  });
  assert.deepEqual(bin.counts, [0, 0, 0, 5]);
  assert.equal(bin.total, 5);
  assert.ok(bin.tooltip.includes("P4: 5"));
  assert.ok(!bin.tooltip.includes("Unassessed"));
});
