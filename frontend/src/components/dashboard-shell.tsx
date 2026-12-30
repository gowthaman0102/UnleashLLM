"use client";

import Link from "next/link";
import { useState } from "react";

import { Logo } from "@/components/logo";

type DashboardShellProps = {
  children: React.ReactNode;
};

export function DashboardShell({ children }: DashboardShellProps) {
  const [open, setOpen] = useState(false);
  return (
    <div className="min-h-screen bg-[#f7faf8] text-[#17342b]">
      <aside
        className={`fixed inset-y-0 left-0 z-50 w-72 border-r border-[#d8e3df] bg-[#12372a] p-5 text-white transition-transform lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}
      >
        <div className="flex items-center justify-between">
          <div className="text-white">
            <Logo compact />
          </div>
          <button
            type="button"
            className="rounded-md border border-white/30 px-2 py-1 text-xs lg:hidden"
            onClick={() => setOpen(false)}
          >
            Close
          </button>
        </div>
        <nav className="mt-10 flex flex-col gap-2 text-sm">
          <Link
            href="/dashboard"
            className="rounded-lg bg-white/10 px-4 py-3 font-semibold"
          >
            Overview
          </Link>
          <Link
            href="/projects"
            className="rounded-lg px-4 py-3 text-white/80 hover:bg-white/10"
          >
            Projects
          </Link>
          <Link
            href="/commitments"
            className="rounded-lg px-4 py-3 text-white/80 hover:bg-white/10"
          >
            Commitments
          </Link>
          <Link
            href="/evidence"
            className="rounded-lg px-4 py-3 text-white/80 hover:bg-white/10"
          >
            Evidence
          </Link>
          <Link
            href="/accountability"
            className="rounded-lg px-4 py-3 text-white/80 hover:bg-white/10"
          >
            Accountability
          </Link>
          <Link
            href="/analytics"
            className="rounded-lg px-4 py-3 text-white/80 hover:bg-white/10"
          >
            Analytics
          </Link>
          <Link
            href="/geospatial"
            className="rounded-lg px-4 py-3 text-white/80 hover:bg-white/10"
          >
            Geospatial
          </Link>
          <Link
            href="/reports"
            className="rounded-lg px-4 py-3 text-white/80 hover:bg-white/10"
          >
            Reports
          </Link>
        </nav>
      </aside>
      <div className="lg:pl-72">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-[#d8e3df] bg-white/95 px-5 backdrop-blur sm:px-8">
          <button
            type="button"
            className="rounded-md border border-[#b8cbc5] px-3 py-2 text-sm text-[#12372a] lg:hidden"
            onClick={() => setOpen(true)}
          >
            Menu
          </button>
          <div>
            <p className="text-sm font-semibold text-[#12372a]">Dashboard</p>
            <p className="text-xs text-[#517166]">TerraTrace AI foundation</p>
          </div>
          <Link href="/" className="text-sm font-medium text-[#0f766e]">
            Home
          </Link>
        </header>
        <main className="p-5 sm:p-8">{children}</main>
      </div>
    </div>
  );
}
