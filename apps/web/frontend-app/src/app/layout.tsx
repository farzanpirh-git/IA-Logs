import type { Metadata } from "next";
import type { ReactNode } from "react";
import Sidebar from "@/components/Sidebar";
import { pill } from "@/components/ui";
import "./globals.css";

export const metadata: Metadata = { title: "IA-Logs · SRE Workspace Demo" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-paper font-sans text-[15px] leading-normal text-ink scheme-light [&_:focus-visible]:outline-[3px] [&_:focus-visible]:outline-offset-[3px] [&_:focus-visible]:outline-[#6887f0] [&_select]:cursor-pointer [&_summary]:cursor-pointer [&_summary]:font-[650]">
        <div className="grid min-h-screen grid-cols-[225px_minmax(0,1fr)] max-[920px]:grid-cols-[175px_minmax(0,1fr)] max-[650px]:block">
          <Sidebar />
          <main className="m-auto w-full min-w-0 max-w-[1550px] px-[clamp(16px,3.3vw,50px)] pt-[26px] pb-[38px] max-[650px]:pt-3.5">
            <header className="mb-[25px] flex items-center justify-between border-b border-line pb-[21px] max-[650px]:mb-4 max-[650px]:pb-3">
              <strong className="text-[.88rem]">OPERATIONS WORKSPACE</strong>
              <span className={pill + " bg-[#e9effa] text-[#375172]"}>
                Demo · Sample data
              </span>
            </header>
            {children}
            <footer className="mt-[18px] text-[.83rem] text-muted">
              Interface prototype · All log events, alerts, and incidents shown
              here are simulated.
            </footer>
          </main>
        </div>
      </body>
    </html>
  );
}
