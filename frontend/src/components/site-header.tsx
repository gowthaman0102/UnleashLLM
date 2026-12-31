"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { Logo } from "@/components/logo";

export function SiteHeader() {
  const [open, setOpen] = useState(false);
  const { user, logout, hasPermission } = useAuth();
  useEffect(() => {
    if (!open) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open]);
  return (
    <header className="sticky top-0 z-40 border-b border-[#d8e3df] bg-[#f7faf8]/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-5 sm:px-8">
        <Logo />
        <button
          type="button"
          className="rounded-md border border-[#b8cbc5] p-2 text-[#12372a] md:hidden"
          aria-label="Toggle navigation"
          aria-expanded={open}
          aria-controls="mobile-site-nav"
          onClick={() => setOpen((value) => !value)}
        >
          <span aria-hidden="true">Menu</span>
        </button>
        <nav aria-label="Site navigation" className="hidden items-center gap-6 text-sm font-medium text-[#517166] md:flex">
          <Link href="/#platform" className="hover:text-[#12372a]">
            Platform
          </Link>
          <Link href="/#principles" className="hover:text-[#12372a]">
            Principles
          </Link>
          {user ? (
            <>
              <Link href="/profile" className="hover:text-[#12372a]">
                {user.full_name} ({user.role.replace("_", " ")})
              </Link>
              {hasPermission("users:read") && (
                <Link href="/admin" className="hover:text-[#12372a]">
                  Admin
                </Link>
              )}
              <Link
                href="/dashboard"
                className="rounded-lg bg-[#12372a] px-4 py-2 text-white hover:bg-[#0b2a20]"
              >
                Open dashboard
              </Link>
              <button
                type="button"
                onClick={() => {
                  void logout();
                }}
                className="rounded-lg border border-[#b8cbc5] px-3 py-2 text-xs font-semibold text-[#12372a] hover:bg-white"
              >
                Sign out
              </button>
            </>
          ) : (
            <>
              <Link href="/login" className="hover:text-[#12372a]">
                Sign in
              </Link>
              <Link href="/register" className="hover:text-[#12372a]">
                Register
              </Link>
              <Link
                href="/dashboard"
                className="rounded-lg bg-[#12372a] px-4 py-2 text-white hover:bg-[#0b2a20]"
              >
                Open dashboard
              </Link>
            </>
          )}
        </nav>
      </div>
      {open && (
        <nav
          id="mobile-site-nav"
          aria-label="Mobile site navigation"
          className="border-t border-[#d8e3df] bg-white px-5 py-4 md:hidden"
        >
          <div className="flex flex-col gap-4 text-sm font-medium text-[#517166]">
            <Link href="/#platform" onClick={() => setOpen(false)}>
              Platform
            </Link>
            <Link href="/#principles" onClick={() => setOpen(false)}>
              Principles
            </Link>
            {user ? (
              <>
                <Link href="/profile" onClick={() => setOpen(false)}>
                  Profile ({user.role.replace("_", " ")})
                </Link>
                {hasPermission("users:read") && (
                  <Link href="/admin" onClick={() => setOpen(false)}>
                    Administration
                  </Link>
                )}
                <Link href="/dashboard" onClick={() => setOpen(false)}>
                  Open dashboard
                </Link>
                <button
                  type="button"
                  className="text-left text-[#9a3f28]"
                  onClick={() => {
                    setOpen(false);
                    void logout();
                  }}
                >
                  Sign out
                </button>
              </>
            ) : (
              <>
                <Link href="/login" onClick={() => setOpen(false)}>
                  Sign in
                </Link>
                <Link href="/register" onClick={() => setOpen(false)}>
                  Register
                </Link>
                <Link href="/dashboard" onClick={() => setOpen(false)}>
                  Open dashboard
                </Link>
              </>
            )}
          </div>
        </nav>
      )}
    </header>
  );
}
