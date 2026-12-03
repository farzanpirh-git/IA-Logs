"use client";

import { useEffect, useRef } from "react";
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
import { utc, type Group } from "./report";

export default function PatternDialog({
  group,
  close,
  chatHref,
}: {
  group: Group;
  close: () => void;
  chatHref: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  const { pattern, events } = group;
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
      <div className={stack}>
        <section className={item + " bg-[#f3f7fd]"}>
          <div className={actions}>
            <PriorityBadge level={pattern.priority} />
            <small className={small}>{pattern.service}</small>
          </div>
          <h3 className="text-base font-bold">{pattern.message}</h3>
          <p className="mt-[5px]">{pattern.reason}</p>
          <small className={small}>
            {events.length} events · {utc(events[0].time)} to{" "}
            {utc(events[events.length - 1].time)} UTC
          </small>
        </section>
        <div>
          <Link href={chatHref} className={primary}>
            Investigate in Chat
          </Link>
        </div>
        <details>
          <summary>Show individual log events</summary>
          <div className={stack}>
            {events.map((event) => (
              <details className={item} key={event.id}>
                <summary>
                  <span className="font-mono">{utc(event.time)} UTC</span> ·{" "}
                  {event.pod}
                </summary>
                <pre className="rounded-[7px] bg-[#eef3fa] p-2.5 font-mono text-[.85rem] wrap-anywhere whitespace-pre-wrap">
                  {utc(event.time)}Z service={pattern.service}
                  {"\n"}cluster={event.cluster} namespace={event.namespace}{" "}
                  node={event.node} pod={event.pod} container={event.container}
                  {"\n"}event_id={event.id}
                  {"\n"}
                  {pattern.message}
                </pre>
              </details>
            ))}
          </div>
        </details>
        <div>
          <Link
            className={button}
            href={{ pathname: "/alerts", query: { pattern: pattern.id } }}
          >
            Manage alert policy
          </Link>
        </div>
      </div>
    </dialog>
  );
}
