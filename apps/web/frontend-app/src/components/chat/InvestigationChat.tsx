"use client";

import Link from "next/link";
import { useRef, useState } from "react";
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
  pill,
  primary,
  sectionHead,
  small,
  stack,
  textButton,
} from "../ui";
import { initialScope, type Scope } from "../dashboard/report";

function Bubble({
  user,
  children,
}: {
  user?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div
      className={
        "max-w-[94%] rounded-[11px] px-[13px] py-[11px] wrap-anywhere whitespace-pre-wrap " +
        (user ? "self-end bg-[#e7edff]" : "bg-[#eff4fc]")
      }
    >
      <strong>{user ? "You" : "Local LLM · Demo"}</strong>
      <div>{children}</div>
    </div>
  );
}

export default function InvestigationChat({
  query,
}: {
  query: Partial<Scope> & { patterns?: string; issue?: string };
}) {
  const [ids, setIds] = useState(
    query.patterns?.split(",").filter(Boolean) ?? [],
  );
  const [issue, setIssue] = useState(query.issue ?? "");
  const [history, setHistory] = useState("");
  const [messages, setMessages] = useState<string[]>([]);
  const [draft, setDraft] = useState("");
  const transcript = useRef<HTMLDivElement>(null);
  const { from, to, service, cluster, namespace, node, pod, container } = {
    ...initialScope,
    ...query,
  };
  const scope = issue
    ? issue + " · payment-api"
    : [
        ids.length ? ids.length + " selected pattern(s)" : "Dashboard scope",
        service || "All services",
        cluster,
        namespace,
        node,
        pod,
        container,
        from.replace("T", " ") + " to " + to.replace("T", " ") + " UTC",
      ]
        .filter(Boolean)
        .join(" · ");
  function reset() {
    setDraft("");
    setMessages([]);
    setHistory("");
  }
  function openHistory(id: string) {
    reset();
    setIds(["payments"]);
    setIssue(id);
    setHistory(id);
  }
  function send(question: string) {
    if (!question.trim()) return;
    setMessages([...messages, question.trim()]);
    setDraft("");
    requestAnimationFrame(() =>
      transcript.current?.scrollTo({ top: transcript.current.scrollHeight }),
    );
  }
  const showHistory = !ids.length || ids.includes("payments");
  const evidence = {
    pathname: "/",
    query: { ...query, pattern: ids[0] ?? "payments" },
  };
  return (
    <div className={columns}>
      <section className={card + " " + pad}>
        <header className={sectionHead}>
          <h2 className={heading}>Local LLM</h2>
          <span className={pill + " bg-[#e9effa] text-[#375172]"}>
            Simulated responses
          </span>
        </header>
        <div className={actions + " mt-[7px] mb-3"}>
          <small className={small}>{scope}</small>
          {(ids.length > 0 || issue) && (
            <button
              className={button}
              onClick={() => {
                reset();
                setIds([]);
                setIssue("");
              }}
            >
              Clear selection
            </button>
          )}
          <button className={button} onClick={reset}>
            New chat
          </button>
        </div>
        <div
          ref={transcript}
          aria-live="polite"
          className="flex max-h-[390px] min-h-[225px] flex-col gap-3 overflow-auto px-px pt-[3px] pb-2"
        >
          {!history && !messages.length && (
            <Bubble>
              Ask a question about the logs. I can summarize the sample evidence
              or suggest what to check next.
            </Bubble>
          )}
          {history && (
            <>
              <Bubble user>
                {history === "INC-1042"
                  ? "When did the replica outage begin?"
                  : "Why did the previous rollout fail?"}
              </Bubble>
              <Bubble>
                {history === "INC-1042"
                  ? "The sample first records unavailable payment replicas shortly after 09:25 UTC. Check rollout and readiness events around that time."
                  : "The previous issue was traced to a readiness probe targeting the wrong port. The on-call engineer restored the earlier configuration and verified replica readiness."}
                <div>
                  <Link className={textButton} href={evidence}>
                    Inspect evidence
                  </Link>
                </div>
              </Bubble>
            </>
          )}
          {messages.map((question, index) => (
            <div className="contents" key={index}>
              <Bubble user>{question}</Bubble>
              <Bubble>
                Review the service timeline, compare the first failure with
                recent changes, and check dependency health. The sample evidence
                leaves the cause uncertain.
                {ids.length > 0 && (
                  <div>
                    <Link className={textButton} href={evidence}>
                      Inspect evidence
                    </Link>
                  </div>
                )}
              </Bubble>
            </div>
          ))}
        </div>
        <details className={item + " mt-[7px] mb-3"}>
          <summary>Instructions for this chat</summary>
          <p className="mt-[5px] whitespace-pre-wrap">
            Link to relevant logs, state what is uncertain, and suggest the
            first three checks.
          </p>
        </details>
        <button
          className={button}
          onClick={() => send("What should I check first?")}
        >
          Suggest the first checks
        </button>
        <form
          className="mt-2.5 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            send(draft);
          }}
        >
          <input
            className={field + " flex-1"}
            aria-label="Message"
            placeholder="Ask about the logs…"
            maxLength={500}
            required
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
          <button className={primary}>Send</button>
        </form>
      </section>
      <aside className={stack}>
        <Panel title="Related chat history">
          <div className={stack}>
            {showHistory ? (
              <>
                <article className={item}>
                  <small className={small}>INC-1042 · Open</small>
                  <br />
                  <button
                    className={textButton}
                    onClick={() => openHistory("INC-1042")}
                  >
                    Initial outage triage
                  </button>
                </article>
                <article className={item}>
                  <small className={small}>INC-1031 · Resolved</small>
                  <br />
                  <button
                    className={textButton}
                    onClick={() => openHistory("INC-1031")}
                  >
                    Readiness probe investigation
                  </button>
                  <p className="mt-[5px]">
                    <small className={small}>
                      A readiness probe targeted the wrong port. The on-call
                      engineer restored the previous configuration and verified
                      the replicas returned to Ready.
                    </small>
                  </p>
                </article>
              </>
            ) : (
              <p className="text-muted">No related chat in this sample.</p>
            )}
          </div>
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
