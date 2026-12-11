import Link from "next/link";
import {
  actions,
  card,
  heading,
  primary,
  PriorityBadge,
  sectionHead,
  small,
  textButton,
} from "../ui";
import { utc } from "./report";
import type { RankedLogRow } from "@/types/logs.dto";

export default function PatternTable({
  rows,
  valid,
  selected,
  select,
  inspect,
  chatHref,
}: {
  rows: RankedLogRow[];
  valid: boolean;
  selected: string[];
  select: (id: string) => void;
  inspect: (id: string) => void;
  chatHref: string;
}) {
  return (
    <section className={card}>
      <header className={sectionHead + " px-5 pt-[15px]"}>
        <h2 className={heading}>Ranked log patterns</h2>
        <div className={actions}>
          <small className={small} aria-live="polite">{selected.length}/2 selected</small>
          {selected.length > 0 ? (
            <>
              <Link className={primary} href={chatHref}>
                Chat with selection
              </Link>
            </>
          ) : (
            <button type="button" disabled className={primary}>
              Chat with selection
            </button>
          )}
        </div>
      </header>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left whitespace-nowrap [&_td]:border-b [&_td]:border-[#e7edf5] [&_td]:px-3 [&_td]:py-[11px] [&_th]:border-b [&_th]:border-[#e7edf5] [&_th]:px-3 [&_th]:py-[11px]">
          <thead className="bg-[#f6f8fc] text-[.81rem] text-muted">
            <tr>
              {[
                "Select",
                "Priority",
                "Pattern",
                "Service",
                "First observed",
                "Last observed",
                "Events",
                "Events / min",
              ].map((title) => (
                <th key={title} scope="col">
                  {title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="[&_tr:last-child_td]:border-b-0 [&_tr:hover]:bg-[#f8faff]">
            {rows.map(
              ({
                template: pattern,
                priority,
                provisional,
                assessmentState,
                firstObservedAt,
                lastObservedAt,
                eventCount,
                eventsPerMinute,
              }) => (
                <tr key={pattern.id}>
                  <td>
                    <input
                      type="checkbox"
                      className="size-4 accent-brand"
                      aria-label={"Select " + pattern.normalizedPattern}
                      checked={selected.includes(pattern.id)}
                      disabled={selected.length >= 2 && !selected.includes(pattern.id)}
                      onChange={() => select(pattern.id)}
                    />
                  </td>
                  <td>
                    <div className="grid gap-1 justify-items-start">
                      <PriorityBadge level={priority} provisional={provisional} assessmentState={assessmentState} />
                    </div>
                  </td>
                  <td className="max-w-[360px] whitespace-normal">
                    <button
                      className={textButton}
                      onClick={() => inspect(pattern.id)}
                    >
                      {pattern.normalizedPattern}
                    </button>
                  </td>
                  <td>{pattern.service}</td>
                  <td className="font-mono">{utc(firstObservedAt)}</td>
                  <td className="font-mono">{utc(lastObservedAt)}</td>
                  <td>{eventCount}</td>
                  <td>
                    {eventsPerMinute < 0.05
                      ? "<0.1"
                      : eventsPerMinute.toFixed(1)}
                  </td>
                </tr>
              ),
            )}
            {!rows.length && (
              <tr>
                <td colSpan={8} className="text-muted">
                  {valid
                    ? "No events match the current filters."
                    : "Select a valid time range."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}
