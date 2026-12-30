"use client";

import Link from "next/link";
import { useState } from "react";

import { Logo } from "@/components/logo";

export function SiteHeader() {
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-40 border-b border-[#d8e3df] bg-[#f7faf8]/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-5 sm:px-8">
        <Logo />
        <button
          type="button"
          className="rounded-md border border-[#b8cbc5] p-2 text-[#12372a] md:hidden"
          aria-label="Toggle navigation"
          aria-expanded={open}
          onClick={() => setOpen((value) => !value)}
        >
          <span aria-hidden="true">Menu</span>
        </button>
        <nav className="hidden items-center gap-8 text-sm font-medium text-[#517166] md:flex">
          <Link href="/#platform" className="hover:text-[#12372a]">
            Platform
          </Link>
          <Link href="/#principles" className="hover:text-[#12372a]">
            Principles
          </Link>
          <Link
            href="/dashboard"
            className="rounded-lg bg-[#12372a] px-4 py-2 text-white hover:bg-[#0b2a20]"
          >
            Open dashboard
          </Link>
        </nav>
      </div>
      {open && (
        <nav className="border-t border-[#d8e3df] bg-white px-5 py-4 md:hidden">
          <div className="flex flex-col gap-4 text-sm font-medium text-[#517166]">
            <Link href="/#platform" onClick={() => setOpen(false)}>
              Platform
            </Link>
            <Link href="/#principles" onClick={() => setOpen(false)}>
              Principles
            </Link>
            <Link href="/dashboard" onClick={() => setOpen(false)}>
              Open dashboard
            </Link>
          </div>
        </nav>
      )}
    </header>
  );
}
