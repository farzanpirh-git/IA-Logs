"use client";

import Link from "next/link";
import { useState } from "react";
import {
  getAlertDigests,
  getIncident,
  getIncidents,
  resolveIncident,
} from "@/services/alerts.service";
import {
  MutationButton,
  MutationFeedback,
  useMutation,
} from "../MutationState";
import type { AlertDigest, Incident } from "@/types/alerts.dto";
import { utc } from "../dashboard/report";
import { PageControls, ReadState, useRead } from "../ReadState";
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

const statusStyles = {
  sent: "bg-[#e1f4ed] text-[#1f654f]",
  pending: "bg-[#e9effa] text-[#375172]",
  failed: "bg-[#fce9ee] text-[#8b2a46]",
};

function Digest({
  digest,
  select,
}: {
  digest: AlertDigest;
  select: (id: string) => void;
}) {
  return (
    <article className={item}>
      <div className={actions}>
        <PriorityBadge level={digest.priority} />
        <span className={pill + " capitalize " + statusStyles[digest.status]}>
          {digest.status}
        </span>
      </div>
      {digest.incidents.map((issue) => (
        <p key={issue.id} className="mt-[5px]">
          <button className={textButton} onClick={() => select(issue.id)}>
            {issue.id} · {issue.title}
          </button>
        </p>
      ))}
      <small className={small}>
        {utc(digest.sentAt ?? digest.createdAt)} UTC
      </small>
      <p className="mt-[5px]">
        <small className={small}>
          Recipients: {digest.recipientSnapshot.join(", ")}
        </small>
      </p>
    </article>
  );
}

function IssueDetail({
  issue,
  onResolved,
}: {
  issue: Incident;
  onResolved: (issue: Incident) => void;
}) {
  const write = useMutation();
  const resolved = issue.status === "resolved";
  return (
    <section className={card + " " + pad}>
      <header className={sectionHead}>
        <h2 className={heading}>{issue.id}</h2>
        <span
          className={
            pill +
            " capitalize " +
            (resolved ? statusStyles.sent : statusStyles.failed)
          }
        >
          {issue.status}
        </span>
      </header>
      <div className={stack}>
        <h3 className="text-base font-bold">{issue.title}</h3>
        <div className={actions}>
          <Link
            className={button}
            href={{
              pathname: "/",
              query: {
                pattern: issue.templateId,
                cluster: issue.cluster,
                namespace: issue.namespace,
                preset: "custom",
                from: issue.openedAt.slice(0, 16),
                to: new Date(
                  Math.floor(Date.parse(issue.lastSeenAt) / 60000) * 60000 +
                    60000,
                )
                  .toISOString()
                  .slice(0, 16),
              },
            }}
          >
            View triggering logs
          </Link>
          <Link
            className={primary}
            href={{
              pathname: "/chat",
              query: { issue: issue.id, patterns: issue.templateId },
            }}
          >
            Open issue in Chat
          </Link>
        </div>
        {resolved ? (
          <div className={item + " bg-[#f3f7fd]"}>
            <strong>Resolution</strong>
            <p className={small}>Resolved {utc(issue.resolvedAt)} UTC · Account {issue.resolvedBy}</p>
            <p className="mt-[5px] whitespace-pre-wrap">
              {[issue.rootCause, issue.resolution].filter(Boolean).join(" ") ||
                "No resolution notes."}
            </p>
          </div>
        ) : (
          <form
            className={stack}
            onSubmit={(event) => {
              event.preventDefault();
              const resolution = String(
                new FormData(event.currentTarget).get("notes") ?? "",
              );
              void write.run(async () => {
                onResolved(
                  await resolveIncident(issue.id, {
                    status: "resolved",
                    resolution,
                  }),
                );
                return "Incident marked resolved.";
              });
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
            <MutationButton secondary pending={write.pending}>
              Mark resolved
            </MutationButton>
          </form>
        )}
        <MutationFeedback {...write} />
      </div>
    </section>
  );
}

export default function IssueHistory({ showDigests = false }: { showDigests?: boolean }) {
  const [digestPage, setDigestPage] = useState(1);
  const [incidentPage, setIncidentPage] = useState(1);
  const [selected, setSelected] = useState<string>();
  const [overrides, setOverrides] = useState<Record<string, Incident>>({});
  const digests = useRead(showDigests ? String(digestPage) : null, () =>
    getAlertDigests({ page: digestPage, pageSize: 10 }),
  );
  const incidents = useRead(String(incidentPage), () =>
    getIncidents({ page: incidentPage, pageSize: 10 }),
  );
  const listed = incidents.data?.items.find((issue) => issue.id === selected);
  const detailId = selected && !listed ? selected : null;
  const detail = useRead(detailId, () => getIncident(detailId!));
  const current = selected ? (listed ?? detail.data) : incidents.data?.items[0];
  const issue = current ? (overrides[current.id] ?? current) : undefined;

  return (
    <div className={stack}>
      {showDigests && <Panel title="Alert email history">
        {digests.data ? (
          <div className={stack}>
            {digests.data.items.map((digest) => (
              <Digest key={digest.id} digest={digest} select={setSelected} />
            ))}
            {!digests.data.items.length && (
              <p className="text-muted">No alert emails yet.</p>
            )}
            <PageControls {...digests.data} change={setDigestPage} />
          </div>
        ) : (
          <ReadState label="alert emails" {...digests} />
        )}
      </Panel>}
      {issue ? (
        <IssueDetail
          key={issue.id}
          issue={issue}
          onResolved={(updated) =>
            setOverrides((current) => ({ ...current, [updated.id]: updated }))
          }
        />
      ) : detailId ? (
        <ReadState label="incident" {...detail} />
      ) : !incidents.data ? (
        <ReadState label="incidents" {...incidents} />
      ) : (
        <Panel title="Incidents">
          <p className="text-muted">No incidents yet.</p>
        </Panel>
      )}
      {incidents.data &&
        (incidents.data.total > incidents.data.pageSize ||
          incidents.data.items.some((item) => item.id !== issue?.id)) && (
          <Panel title="Other incidents">
            <ul className={stack}>
              {incidents.data.items
                .filter((item) => item.id !== issue?.id)
                .map((item) => (
                  <li key={item.id}>
                    <button
                      className={textButton}
                      onClick={() => setSelected(item.id)}
                    >
                      {item.id} · {item.title}
                    </button>
                  </li>
                ))}
            </ul>
            <PageControls
              {...incidents.data}
              change={(page) => {
                setSelected(undefined);
                setIncidentPage(page);
              }}
            />
          </Panel>
        )}
    </div>
  );
}
