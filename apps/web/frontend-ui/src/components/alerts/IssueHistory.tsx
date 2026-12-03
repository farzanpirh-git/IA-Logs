"use client";

import Link from "next/link";
import { useState } from "react";
import {
  actions,
  button,
  card,
  field,
  heading,
  item,
  Label,
  pad,
  Panel,
  pill,
  primary,
  PriorityBadge,
  sectionHead,
  small,
  stack,
  textButton,
} from "../ui";

function Email({
  issue,
  time,
  recipients,
  select,
}: {
  issue: string;
  time: string;
  recipients: string;
  select: () => void;
}) {
  return (
    <article className={item}>
      <div className={actions}>
        <PriorityBadge level="P1" />
        <span className={pill + " bg-[#e1f4ed] text-[#1f654f]"}>Sent</span>
      </div>
      <p className="mt-[5px]">
        <button className={textButton} onClick={select}>
          {issue}
        </button>
      </p>
      <small className={small}>{time} UTC</small>
      <p className="mt-[5px]">
        <small className={small}>Recipients: {recipients}</small>
      </p>
    </article>
  );
}
export default function IssueHistory() {
  const [current, setCurrent] = useState(true);
  const [notes, setNotes] = useState("");
  const issue = current ? "INC-1042" : "INC-1031";
  const resolution = current
    ? notes
    : "A readiness probe targeted the wrong port. The on-call engineer restored the previous configuration and verified the replicas returned to Ready.";
  return (
    <div className={stack}>
      <Panel title="Alert email history">
        <div className={stack}>
          <Email
            issue="INC-1042 · Payment API replica outage"
            time="09:41:12"
            recipients="oncall@example.test, sre-team@example.test"
            select={() => setCurrent(true)}
          />
          <Email
            issue="INC-1042 · Payment API replica outage"
            time="09:46:12"
            recipients="oncall@example.test, sre-team@example.test"
            select={() => setCurrent(true)}
          />
          <Email
            issue="INC-1031 · Payment API outage after rollout"
            time="26 Nov · 14:07:30"
            recipients="oncall@example.test"
            select={() => setCurrent(false)}
          />
        </div>
      </Panel>
      <section className={card + " " + pad}>
        <header className={sectionHead}>
          <h2 className={heading}>{issue}</h2>
          <span
            className={
              pill +
              (resolution
                ? " bg-[#e1f4ed] text-[#1f654f]"
                : " bg-[#fce9ee] text-[#8b2a46]")
            }
          >
            {resolution ? "Resolved" : "Open"}
          </span>
        </header>
        <div className={stack}>
          <h3 className="text-base font-bold">
            {current
              ? "Payment API replica outage"
              : "Payment API outage after rollout"}
          </h3>
          <div className={actions}>
            <Link className={button} href="/?pattern=payments">
              View triggering logs
            </Link>
            <Link
              className={primary}
              href={{
                pathname: "/chat",
                query: { issue, patterns: "payments" },
              }}
            >
              Open issue in Chat
            </Link>
          </div>
          {resolution ? (
            <div className={item + " bg-[#f3f7fd]"}>
              <strong>Resolution</strong>
              <p className="mt-[5px] whitespace-pre-wrap">{resolution}</p>
            </div>
          ) : (
            <form
              className={stack}
              onSubmit={(e) => {
                e.preventDefault();
                setNotes(
                  String(new FormData(e.currentTarget).get("notes")).trim(),
                );
              }}
            >
              <Label title="Cause and resolution">
                <textarea
                  className={field}
                  rows={4}
                  name="notes"
                  required
                  placeholder="What caused the issue? What fixed it?"
                />
              </Label>
              <button className={button}>Mark resolved</button>
            </form>
          )}
        </div>
      </section>
    </div>
  );
}
