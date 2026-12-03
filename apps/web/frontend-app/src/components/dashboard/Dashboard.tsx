"use client";

import { useMemo, useState } from "react";
import Filters from "./Filters";
import PatternDialog from "./PatternDialog";
import PatternTable from "./PatternTable";
import StatsCard from "./StatsCard";
import VolumeChart from "./VolumeChart";
import {
  matchingGroups,
  sampleGroups,
  type Pattern,
  type Scope,
} from "./report";

export default function Dashboard({
  patterns,
  initialDetail,
  initialFilters,
}: {
  patterns: Pattern[];
  initialDetail?: string;
  initialFilters: Scope;
}) {
  const [scope, setScope] = useState(initialFilters);
  const [detail, setDetail] = useState(initialDetail);
  const [selected, setSelected] = useState<string[]>([]);
  const samples = useMemo(() => sampleGroups(patterns), [patterns]);
  const sources = useMemo(
    () => samples.flatMap((group) => group.events),
    [samples],
  );
  const from = Date.parse(scope.from + "Z");
  const to = Date.parse(scope.to + "Z");
  const groups = matchingGroups(samples, scope, from, to);
  const active = groups.find((group) => group.pattern.id === detail);
  function chatHref(ids: string[]) {
    return (
      "/chat?" + new URLSearchParams({ ...scope, patterns: ids.join(",") })
    );
  }
  function change(next: Scope) {
    setScope(next);
    const visible = matchingGroups(
      samples,
      next,
      Date.parse(next.from + "Z"),
      Date.parse(next.to + "Z"),
    );
    setSelected((ids) =>
      ids.filter((id) => visible.some((group) => group.pattern.id === id)),
    );
  }
  return (
    <>
      <Filters
        scope={scope}
        change={change}
        sources={sources}
        valid={from < to}
      />
      <div
        aria-live="polite"
        className="mb-[15px] grid grid-cols-4 gap-3 max-[920px]:grid-cols-2"
      >
        <StatsCard
          label="Matching events"
          value={groups.reduce((n, group) => n + group.events.length, 0)}
          accent="border-t-brand"
        />
        <StatsCard
          label="Critical patterns"
          value={
            groups.filter((group) => group.pattern.priority === "P1").length
          }
          accent="border-t-p1"
        />
        <StatsCard
          label="High-priority patterns"
          value={
            groups.filter((group) => group.pattern.priority === "P2").length
          }
          accent="border-t-p2"
        />
        <StatsCard
          label="Reporting services"
          value={new Set(groups.map((group) => group.pattern.service)).size}
          accent="border-t-p3"
        />
      </div>
      <VolumeChart groups={groups} from={from} to={to} />
      <PatternTable
        groups={groups}
        minutes={(to - from) / 60000}
        selected={selected}
        select={(id) =>
          setSelected((ids) =>
            ids.includes(id)
              ? ids.filter((value) => value !== id)
              : [...ids, id],
          )
        }
        inspect={setDetail}
        chatHref={chatHref(selected)}
      />
      {active && (
        <PatternDialog
          group={active}
          close={() => setDetail(undefined)}
          chatHref={chatHref([active.pattern.id])}
        />
      )}
    </>
  );
}
