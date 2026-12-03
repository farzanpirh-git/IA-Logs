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
import { utc, type Group } from "./report";

export default function PatternTable({
  groups,
  minutes,
  selected,
  select,
  inspect,
  chatHref,
}: {
  groups: Group[];
  minutes: number;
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
          {selected.length > 0 ? (
            <>
              <small className={small}>{selected.length} selected</small>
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
            {groups.map(({ pattern, events }) => (
              <tr key={pattern.id}>
                <td>
                  <input
                    type="checkbox"
                    className="size-4 accent-brand"
                    aria-label={"Select " + pattern.message}
                    checked={selected.includes(pattern.id)}
                    onChange={() => select(pattern.id)}
                  />
                </td>
                <td>
                  <PriorityBadge level={pattern.priority} />
                </td>
                <td className="max-w-[360px] whitespace-normal">
                  <button
                    className={textButton}
                    onClick={() => inspect(pattern.id)}
                  >
                    {pattern.message}
                  </button>
                </td>
                <td>{pattern.service}</td>
                <td className="font-mono">{utc(events[0].time)}</td>
                <td className="font-mono">
                  {utc(events[events.length - 1].time)}
                </td>
                <td>{events.length}</td>
                <td>
                  {events.length / minutes < 0.05
                    ? "<0.1"
                    : (events.length / minutes).toFixed(1)}
                </td>
              </tr>
            ))}
            {!groups.length && (
              <tr>
                <td colSpan={8} className="text-muted">
                  {minutes > 0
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
