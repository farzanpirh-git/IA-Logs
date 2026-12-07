"use client";

import Link from "next/link";
import ChatReply from "./ChatReply";
import { useState, type ReactNode } from "react";
import { getIncident } from "@/services/alerts.service";
import {
  createChatThread,
  getChatThread,
  getChatThreads,
  sendChatMessage,
  renameChatThread,
} from "@/services/chat.service";
import { getSettings } from "@/services/settings.service";
import type { ChatThreadResponse, InvestigationScope } from "@/types/chat.dto";
import {
  MutationButton,
  MutationFeedback,
  useMutation,
} from "../MutationState";
import { PageControls, ReadState, useRead } from "../ReadState";
import {
  actions,
  button,
  card,
  columns,
  field,
  heading,
  item,
  pad,
  Panel,
  sectionHead,
  small,
  stack,
  textButton,
} from "../ui";
import {
  reportForm,
  toReportScope,
  utc,
  type Scope,
} from "../dashboard/report";

function Bubble({ user, children }: { user?: boolean; children: ReactNode }) {
  return (
    <div
      className={
        "max-w-[94%] rounded-[11px] px-[13px] py-[11px] wrap-anywhere " +
        (user ? "self-end bg-[#e7edff]" : "bg-[#eff4fc]")
      }
    >
      <strong>{user ? "You" : "Assistant"}</strong>
      <div>{children}</div>
    </div>
  );
}

function ThreadMessages({
  data,
  query,
}: {
  data: ChatThreadResponse;
  query: Partial<Scope>;
}) {
  const scope = data.thread.scope;
  const incidentId = scope.kind === "incident" ? scope.incidentId : null;
  const incident = useRead(incidentId, () => getIncident(incidentId!));
  const scopeQuery =
    scope.kind === "dashboard"
      ? {
          ...reportForm(scope.report),
          ...scope.report,
          from: scope.report.from.slice(0, 16),
          to: scope.report.to.slice(0, 16),
          rate: String(scope.report.minEventsPerMinute ?? 0),
          preset: "custom",
        }
      : incident.data
        ? {
            cluster: incident.data.cluster,
            namespace: incident.data.namespace,
            preset: "custom",
            from: incident.data.openedAt.slice(0, 16),
            to: new Date(
              Math.floor(Date.parse(incident.data.lastSeenAt) / 60000) * 60000 +
                60000,
            )
              .toISOString()
              .slice(0, 16),
          }
        : query;
  if (!data.messages.length)
    return (
      <p className="text-muted">There are no messages in this investigation.</p>
    );
  return data.messages.map((message) => (
    <Bubble key={message.id} user={message.role === "user"}>
      {message.role === "assistant" ? <ChatReply message={message} /> : <div className="whitespace-pre-wrap">{message.content}</div>}
      {message.evidence.length > 0 && incidentId && !incident.data ? (
        <ReadState label="evidence scope" {...incident} />
      ) : (
        message.evidence.map((evidence) => (
          <div key={evidence.eventId}>
            <Link
              className={textButton}
              href={{
                pathname: "/",
                query: { ...scopeQuery, pattern: evidence.templateId },
              }}
            >
              Inspect evidence
            </Link>
          </div>
        ))
      )}
    </Bubble>
  ));
}

export default function InvestigationChat({
  query,
  defaults,
}: {
  query: Partial<Scope> & { patterns?: string; issue?: string };
  defaults: Scope;
}) {
  const [cleared, setCleared] = useState(false);
  const [threadId, setThreadId] = useState<string>();
  const [page, setPage] = useState(1);
  const [draft, setDraft] = useState("");
  const [renaming, setRenaming] = useState(false);
  const [name, setName] = useState("");
  const [action, setAction] = useState<"new" | "send">("send");
  const write = useMutation();
  const templateIds = cleared
    ? []
    : (query.patterns?.split(",").filter(Boolean) ?? []);
  const incidentId = cleared ? undefined : query.issue;
  const list = useRead(JSON.stringify([page, incidentId, templateIds]), () =>
    getChatThreads({
      page,
      pageSize: 10,
      incidentId,
      templateIds: templateIds.length > 0 ? templateIds : undefined,
    }),
  );
  const thread = useRead(threadId ?? null, () => getChatThread(threadId!));
  const settings = useRead(threadId ? null : "chat-prompt", getSettings);
  const scope = { ...defaults, ...query };
  const prompt = threadId
    ? thread.data?.thread.prompt
    : settings.data?.chatPrompt;
  const scopeLabel =
    thread.data?.thread.title ||
    incidentId ||
    [
      templateIds.length
        ? templateIds.length + " selected pattern(s)"
        : "Dashboard scope",
      scope.service || "All services",
      scope.cluster,
      scope.namespace,
      scope.node,
      scope.pod,
      scope.container,
      utc(scope.from) + " to " + utc(scope.to) + " UTC",
    ]
      .filter(Boolean)
      .join(" · ");

  function reset() {
    setRenaming(false);
    setThreadId(undefined);
    setDraft("");
    write.clear();
  }

  async function openNewThread() {
    const report = toReportScope(scope);
    let selection: InvestigationScope;
    if (thread.data) selection = thread.data.thread.scope;
    else if (incidentId) selection = { kind: "incident", incidentId };
    else {
      if (!report)
        throw new Error(
          "Choose a valid dashboard time range before starting a chat.",
        );
      selection = { kind: "dashboard", report, templateIds };
    }
    const detail = await createChatThread({ scope: selection });
    setRenaming(false);
    setThreadId(detail.thread.id);
    if (page !== 1) setPage(1);
    else list.retry();
    return detail.thread.id;
  }

  return (
    <div className={columns}>
      <section className={card + " " + pad}>
        <header className={sectionHead}>
          <h2 className={heading}>Local LLM</h2>
        </header>
        <div className={actions + " mt-[7px] mb-3"}>
          <small className={small}>{scopeLabel}</small>
          {(templateIds.length > 0 || incidentId) && (
            <button
              className={button}
              disabled={write.pending}
              onClick={() => {
                reset();
                setPage(1);
                setCleared(true);
              }}
            >
              Clear selection
            </button>
          )}
          <MutationButton
            type="button"
            secondary
            disabled={write.pending}
            pending={write.pending && action === "new"}
            onClick={() => {
              setAction("new");
              void write.run(async () => {
                await openNewThread();
                setDraft("");
                return "Investigation started.";
              });
            }}
          >
            New chat
          </MutationButton>
          {thread.data && !renaming && (
            <button className={button} disabled={write.pending} onClick={() => {
              setName(thread.data!.thread.title);
              setRenaming(true);
              write.clear();
            }}>Rename chat</button>
          )}
        </div>
        {renaming && threadId && (
          <form className={actions + " mb-3"} onSubmit={(event) => {
            event.preventDefault();
            void write.run(async () => {
              await renameChatThread(threadId, name);
              setRenaming(false);
              thread.retry();
              list.retry();
              return "Chat name saved.";
            });
          }}>
            <label className="flex flex-col gap-1">Chat name
              <input className={field} value={name} maxLength={120} required
                disabled={write.pending} onChange={(event) => setName(event.target.value)} />
            </label>
            <MutationButton pending={write.pending} disabled={!name.trim()}>Save name</MutationButton>
            <button type="button" className={button} disabled={write.pending}
              onClick={() => { setRenaming(false); write.clear(); }}>Cancel</button>
          </form>
        )}
        <div
          aria-live="polite"
          className="flex max-h-[390px] min-h-[225px] flex-col gap-3 overflow-auto px-px pt-[3px] pb-2"
        >
          {threadId ? (
            thread.data ? (
              <ThreadMessages data={thread.data} query={query} />
            ) : (
              <ReadState label="investigation" {...thread} />
            )
          ) : (
            <p className="text-muted">
              Ask a question about the selected logs or open an earlier
              investigation.
            </p>
          )}
        </div>
        <details className={item + " mt-[7px] mb-3"}>
          <summary>Instructions for this chat</summary>
          {prompt ? (
            <p className="mt-[5px] whitespace-pre-wrap">
              {prompt.instructions}
            </p>
          ) : threadId ? null : settings.data ? (
            <p className="text-muted">No default instructions configured.</p>
          ) : (
            <ReadState label="chat instructions" {...settings} />
          )}
        </details>
        <button
          className={button}
          disabled={write.pending}
          onClick={() => setDraft("What should I check first?")}
        >
          Suggest the first checks
        </button>
        <form
          className="mt-2.5 flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            setAction("send");
            void write.run(async () => {
              const content = draft.trim();
              if (!content) throw new Error("Enter a message.");
              const id = threadId ?? (await openNewThread());
              await sendChatMessage(id, { content });
              setDraft("");
              thread.retry();
              return "Message sent.";
            });
          }}
        >
          <input
            className={field + " flex-1"}
            aria-label="Message"
            placeholder="Ask about the logs…"
            maxLength={500}
            value={draft}
            disabled={write.pending}
            onChange={(event) => setDraft(event.target.value)}
          />
          <MutationButton
            pending={write.pending && action === "send"}
            disabled={
              write.pending ||
              !draft.trim() ||
              Boolean(threadId && !thread.data)
            }
          >
            Send
          </MutationButton>
        </form>
        <MutationFeedback {...write} />
      </section>
      <aside className={stack}>
        <Panel title="Related chat history">
          {list.data ? (
            <div className={stack}>
              {list.data.items.map((itemData) => (
                <article key={itemData.id} className={item}>
                  {itemData.incident && (
                    <>
                      <small className={small + " capitalize"}>
                        {itemData.incident.id} · {itemData.incident.status}
                      </small>
                      <br />
                    </>
                  )}
                  <button
                    className={textButton}
                    disabled={write.pending}
                    onClick={() => {
                      setRenaming(false);
                      setThreadId(itemData.id);
                      setDraft("");
                      write.clear();
                    }}
                  >
                    {itemData.title}
                  </button>
                  <small className={small + " block mt-1"}>{utc(itemData.createdAt)} UTC</small>
                  {itemData.incident?.resolution && (
                    <p className="mt-[5px]">
                      <small className={small}>
                        {[
                          itemData.incident.rootCause,
                          itemData.incident.resolution,
                        ]
                          .filter(Boolean)
                          .join(" ")}
                      </small>
                    </p>
                  )}
                </article>
              ))}
              {!list.data.items.length && (
                <p className="text-muted">
                  No investigations match this scope.
                </p>
              )}
              <PageControls {...list.data} change={setPage} />
            </div>
          ) : (
            <ReadState label="chat history" {...list} />
          )}
        </Panel>
        <div>
          <Link className={button} href="/settings#llm-base-url">
            Chat and scoring settings
          </Link>
        </div>
      </aside>
    </div>
  );
}
