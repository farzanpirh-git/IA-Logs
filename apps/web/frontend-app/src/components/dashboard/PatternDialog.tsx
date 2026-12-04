"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  actions,
  button,
  heading,
  item,
  primary,
  PriorityBadge,
  sectionHead,
  small,
  stack,
} from "../ui";
import { utc } from "./report";
import type { ReportScope } from "@/types/logs.dto";
import { getLogDetail } from "@/services/logs.service";
import { PageControls, ReadState, useRead } from "../ReadState";

export default function PatternDialog({
  report,
  templateId,
  close,
  chatHref,
}: {
  report: ReportScope;
  templateId: string;
  close: () => void;
  chatHref: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  const [page, setPage] = useState(1);
  const [eventsOpen, setEventsOpen] = useState(false);
  const read = useRead(String(page), () =>
    getLogDetail({ ...report, templateId, page, pageSize: 25 }),
  );
  const detail = read.data;
  return (
    <dialog
      aria-labelledby="detail-title"
      ref={dialog}
      onClose={close}
      className="fixed inset-0 m-auto max-h-[89vh] w-[min(740px,calc(100%-26px))] overflow-auto rounded-[14px] border border-line bg-white p-5 text-ink shadow-[0_18px_70px_#111c3150] backdrop:bg-[#172541a0]"
    >
      <header className={sectionHead + " sticky -top-5 z-10 bg-white py-[9px]"}>
        <h2 id="detail-title" className={heading}>
          Log pattern details
        </h2>
        <button className={button} onClick={() => dialog.current?.close()}>
          Close
        </button>
      </header>
      {!detail ? (
        <ReadState label="log details" {...read} />
      ) : (
        <div className={stack}>
          <section className={item + " bg-[#f3f7fd]"}>
            <div className={actions}>
              {detail.row && <PriorityBadge level={detail.row.priority} provisional={detail.row.provisional} />}
              <small className={small}>{detail.template.service}</small>
            </div>
            <h3 className="text-base font-bold">
              {detail.template.normalizedPattern}
            </h3>
            {detail.assessments.map((assessment) => (
              <div key={assessment.id} className="mt-2">
                <p>{assessment.reason}</p>
                <p className={small}>
                  Model <span className="font-mono">{assessment.modelVersion}</span>
                  {" · "}Scoring set {assessment.scoringSetVersion}
                  {" · "}Confidence {assessment.confidence === null ? "unavailable" : (assessment.confidence * 100).toFixed(1) + "%"}
                </p>
              </div>
            ))}
            <small className={small}>
              {detail.row ? (
                <>
                  {detail.row.eventCount} events ·{" "}
                  {utc(detail.row.firstObservedAt)} to{" "}
                  {utc(detail.row.lastObservedAt)} UTC
                </>
              ) : (
                "No events match the current scope."
              )}
            </small>
          </section>
          <div>
            <Link href={chatHref} className={primary}>
              Investigate in Chat
            </Link>
          </div>
          {detail.events.total > 0 && (
            <details
              open={eventsOpen}
              onToggle={(event) => setEventsOpen(event.currentTarget.open)}
            >
              <summary>Show individual log events</summary>
              <div className={stack}>
                {detail.events.items.map((event) => (
                  <details className={item} key={event.id}>
                    <summary>
                      <span className="font-mono">
                        {utc(event.timestamp)} UTC
                      </span>{" "}
                      · {event.source.pod}
                    </summary>
                    <pre className="rounded-[7px] bg-[#eef3fa] p-2.5 font-mono text-[.85rem] wrap-anywhere whitespace-pre-wrap">
                      {utc(event.timestamp)}Z service={event.source.service} stream={event.source.logStream}
                      {"\n"}cluster={event.source.cluster} namespace=
                      {event.source.namespace} node={event.source.node} pod=
                      {event.source.pod} container={event.source.container}
                      {"\n"}event_id={event.id}
                      {"\n"}
                      {event.originalText}
                    </pre>
                  </details>
                ))}
              </div>
              <PageControls {...detail.events} change={setPage} />
            </details>
          )}
          <div>
            <Link
              className={button}
              href={{ pathname: "/alerts", query: { pattern: templateId } }}
            >
              Manage alert policy
            </Link>
          </div>
        </div>
      )}
    </dialog>
  );
}
