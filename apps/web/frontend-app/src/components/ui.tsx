import type { ReactNode } from "react";

export const card =
  "rounded-xl border border-line bg-white shadow-[0_3px_9px_#182a4e06]";
export const pad = "px-5 py-[18px] max-[650px]:p-3.5";
export const stack = "grid gap-[13px]";
export const columns =
  "grid items-start gap-[15px] min-[921px]:grid-cols-[minmax(0,1.45fr)_minmax(265px,1fr)]";
export const actions = "flex flex-wrap items-center gap-2";
export const heading = "text-[1.08rem] font-bold tracking-[-.012em]";
export const sectionHead =
  "mb-[13px] flex flex-wrap items-center justify-between gap-3";
export const field =
  "min-w-0 max-w-full rounded-lg border border-[#cbd6e6] bg-white px-2.5 py-2 text-ink";
export const pair = "grid items-start gap-2.5 min-[481px]:grid-cols-2";
export const item = "rounded-[9px] border border-line p-[13px]";
export const small = "text-[.82rem] font-normal text-muted";
export const feedback = "text-[.84rem] text-[#235e4b]";
const buttonBase =
  "inline-flex cursor-pointer items-center justify-center rounded-lg border px-[13px] py-2 font-[650] disabled:cursor-default disabled:opacity-50";
export const button = buttonBase + " border-line bg-white hover:bg-[#edf2ff]";
export const primary =
  buttonBase + " border-brand bg-brand text-white hover:bg-[#173da9]";
export const textButton =
  "cursor-pointer rounded-sm p-0.5 text-left font-[650] text-brand hover:bg-[#edf2ff]";
export const pill =
  "inline-flex items-center whitespace-nowrap rounded-md px-2 py-[3px] text-[.78rem] font-bold";

export function PageTitle({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <header className="mb-[22px]">
      <h1 className="text-[clamp(1.8rem,4vw,2.65rem)] leading-[1.1] font-bold tracking-[-.043em]">
        {title}
      </h1>
      <p className="mt-[7px] text-muted">{children}</p>
    </header>
  );
}

export function Panel({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section className={card + " " + pad}>
      <h2 className={heading + " mb-[13px]"}>{title}</h2>
      {children}
    </section>
  );
}

export function Label({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <label className="grid min-w-0 gap-[5px]">
      {title}
      {children}
    </label>
  );
}

export type Priority = "P1" | "P2" | "P3" | "P4";
export function PriorityBadge({ level, assessmentState }: { level: Priority | "unassessed"; provisional?: boolean; assessmentState?: string }) {
  const priority = level === "unassessed" || assessmentState === "unassessed" ? "P4" : level;
  const labels = { P1: "Critical", P2: "High", P3: "Medium", P4: "Low" };
  const colors = {
    P1: "bg-[#fbe7ed] text-[#9d2146]",
    P2: "bg-[#fff0de] text-[#8a4a10]",
    P3: "bg-[#e9efff] text-[#3254a4]",
    P4: "bg-[#eaf1fa] text-[#425c7c]",
  };
  return (
    <span className={pill + " " + colors[priority]}>
      {priority} · {labels[priority]}
    </span>
  );
}

export function InvestigationBadge() {
  return <span className={pill + " bg-[#fff0de] text-[#8a4a10]"}>P2 · Investigate</span>;
}
