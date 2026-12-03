import { card, pad, small } from "../ui";

export default function StatsCard({
  label,
  value,
  accent,
}: {
  label: string;
  value: number;
  accent: string;
}) {
  return (
    <div className={[card, pad, "border-t-[3px]", accent].join(" ")}>
      <small className={small + " block"}>{label}</small>
      <strong className="text-[1.75rem] tracking-[-.04em] tabular-nums">
        {value.toLocaleString("en-US")}
      </strong>
    </div>
  );
}
