"use client";

import { useState } from "react";
import { getDashboard } from "@/services/logs.service";
import type { DashboardResponse } from "@/types/logs.dto";
import { PageControls, ReadState, useRead } from "../ReadState";
import Filters from "./Filters";
import PatternDialog from "./PatternDialog";
import PatternTable from "./PatternTable";
import StatsCard from "./StatsCard";
import VolumeChart from "./VolumeChart";
import { toReportScope, type Scope } from "./report";

function Metrics({ metrics }: { metrics: DashboardResponse["metrics"] }) {
  return (
    <div
      aria-live="polite"
      className="mb-[15px] grid grid-cols-4 gap-3 max-[920px]:grid-cols-2"
    >
      <StatsCard
        label="Matching events"
        value={metrics.matchingEvents}
        accent="border-t-brand"
      />
      <StatsCard
        label="Critical patterns"
        value={metrics.criticalPatterns}
        accent="border-t-p1"
      />
      <StatsCard
        label="High-priority patterns"
        value={metrics.highPriorityPatterns}
        accent="border-t-p2"
      />
      <StatsCard
        label="Reporting services"
        value={metrics.reportingServices}
        accent="border-t-p3"
      />
    </div>
  );
}

export default function Dashboard({
  initialDetail,
  initialFilters,
  defaults,
}: {
  initialDetail?: string;
  initialFilters: Scope;
  defaults: Scope;
}) {
  const [scope, setScope] = useState(initialFilters);
  const [detail, setDetail] = useState(initialDetail);
  const [selected, setSelected] = useState<string[]>([]);
  const [page, setPage] = useState(1);
  const report = toReportScope(scope);
  const read = useRead(report ? JSON.stringify([report, page]) : null, () =>
    getDashboard({ ...report!, page, pageSize: 25 }),
  );
  const rows = read.data?.ranked.items ?? [];
  function chatHref(ids: string[]) {
    return (
      "/chat?" + new URLSearchParams({ ...scope, patterns: ids.join(",") })
    );
  }

  return (
    <>
      <Filters
        scope={scope}
        defaults={defaults}
        sources={read.data?.sourceOptions}
        valid={report !== null}
        change={(next) => {
          setScope(next);
          setSelected([]);
          setPage(1);
        }}
      />
      {report && !read.data ? (
        <ReadState label="log overview" {...read} />
      ) : (
        <>
          {read.data && <Metrics metrics={read.data.metrics} />}
          <VolumeChart report={read.data} />
          <PatternTable
            rows={rows}
            valid={report !== null}
            selected={selected}
            select={(id) =>
              setSelected((ids) =>
                ids.includes(id)
                  ? ids.filter((value) => value !== id)
                  : ids.length < 2 ? [...ids, id] : ids,
              )
            }
            inspect={setDetail}
            chatHref={chatHref(selected)}
          />
          {read.data && <PageControls {...read.data.ranked} change={setPage} />}
        </>
      )}
      {report && detail && (
        <PatternDialog
          key={JSON.stringify([report, detail])}
          templateId={detail}
          report={report}
          close={() => setDetail(undefined)}
          chatHref={chatHref([detail])}
        />
      )}
    </>
  );
}
