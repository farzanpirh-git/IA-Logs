import type { Metadata } from "next";
import type { ReactNode } from "react";
import Workspace from "@/components/Workspace";
import "./globals.css";

export const metadata: Metadata = { title: "IA-Logs · SRE Workspace Demo" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-paper font-sans text-[15px] leading-normal text-ink scheme-light [&_:focus-visible]:outline-[3px] [&_:focus-visible]:outline-offset-[3px] [&_:focus-visible]:outline-[#6887f0] [&_select]:cursor-pointer [&_summary]:cursor-pointer [&_summary]:font-[650]">
        <Workspace>{children}</Workspace>
      </body>
    </html>
  );
}
