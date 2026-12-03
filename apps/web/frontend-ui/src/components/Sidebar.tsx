"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

function NavItem({
  href,
  label,
  path,
}: {
  href: string;
  label: string;
  path: string;
}) {
  const current = usePathname() === href;
  return (
    <Link
      href={href}
      aria-current={current ? "page" : undefined}
      className="flex items-center gap-3 rounded-lg border border-transparent px-[13px] py-2 font-[650] text-[#c6d2e9] hover:bg-[#263957] hover:text-white aria-[current=page]:bg-[#263957] aria-[current=page]:text-white max-[650px]:gap-[5px] max-[650px]:px-2 max-[650px]:py-1.5"
    >
      <svg
        aria-hidden="true"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.7"
        className="size-5"
      >
        <path d={path} />
      </svg>
      {label}
    </Link>
  );
}

export default function Sidebar() {
  return (
    <aside className="flex flex-col gap-9 bg-rail px-4 py-[26px] text-white max-[650px]:gap-[9px] max-[650px]:px-3.5 max-[650px]:py-3">
      <div className="flex items-center gap-2.5 pl-2 text-[1.12rem] font-[750] tracking-[-.025em]">
        <span
          aria-hidden="true"
          className="grid size-8 place-items-center rounded-[9px] bg-[#3e69eb] font-mono text-[17px] font-extrabold"
        >
          ∿
        </span>
        IA-Logs
      </div>
      <nav
        aria-label="Workspace"
        className="grid gap-1.5 max-[650px]:flex max-[650px]:flex-wrap"
      >
        <NavItem
          href="/"
          label="Dashboard"
          path="M3 3h18v18H3z M8 16v-5 M12 16V7 M16 16V9"
        />
        <NavItem
          href="/alerts"
          label="Alerts & Issues"
          path="M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z M12 7v6m0 2v2"
        />
        <NavItem
          href="/chat"
          label="Chat"
          path="M3 4h18v13H8l-5 4z M7 9h10m-10 4h7"
        />
        <NavItem
          href="/settings"
          label="Settings"
          path="m9 4 1-2h4l1 2 2 1 2 .2 2 3.5-1 2v2l1 2-2 3.5-2 .2-2 1-1 2h-4l-1-2-2-1-2-.2-2-3.5 1-2v-2l-1-2 2-3.5 2-.2z M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z"
        />
      </nav>
      <div className="mt-auto border-t border-[#33435d] px-2 pt-[15px] text-[#aebdd5] max-[650px]:hidden">
        SRE workspace
      </div>
    </aside>
  );
}
