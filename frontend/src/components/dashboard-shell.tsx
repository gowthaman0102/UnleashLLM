"use client";

import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";

import { useAuth } from "@/components/auth-provider";
import { Logo } from "@/components/logo";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";

type DashboardShellProps = {
  children: React.ReactNode;
  requiredPermission?: string;
};

const emptySubscribe = () => () => {};

export function DashboardShell({
  children,
  requiredPermission,
}: DashboardShellProps) {
  const [open, setOpen] = useState(false);
  const pathname = useSyncExternalStore(
    emptySubscribe,
    () => (typeof window !== "undefined" ? window.location.pathname : ""),
    () => "",
  );
  const {
    user,
    loading,
    isInsideProvider,
    sessionExpired,
    logout,
    hasPermission,
    hasRole,
  } = useAuth();

  const canManageAdmin =
    hasRole("administrator") || hasPermission("users:read");
  const isAuthorizedForRoute =
    !requiredPermission || !isInsideProvider || hasPermission(requiredPermission);

  async function handleSignOut() {
    await logout();
  }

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
    <div className="min-h-screen bg-[#f7faf8] text-[#17342b]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[60] focus:rounded-lg focus:bg-[#12372a] focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-white focus:shadow-lg"
      >
        Skip to main content
      </a>
      {open && (
        <button
          type="button"
          aria-label="Close navigation menu backdrop"
          className="fixed inset-0 z-40 bg-black/40 lg:hidden"
          onClick={() => setOpen(false)}
        />
      )}
      <aside
        id="dashboard-sidebar"
        className={`fixed inset-y-0 left-0 z-50 w-72 overflow-y-auto border-r border-[#d8e3df] bg-[#12372a] p-5 text-white transition-transform lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}
      >
        <div className="flex items-center justify-between">
          <div className="text-white">
            <Logo compact />
          </div>
          <button
            type="button"
            aria-label="Close navigation menu"
            className="rounded-md border border-white/30 px-2 py-1 text-xs lg:hidden"
            onClick={() => setOpen(false)}
          >
            Close
          </button>
        </div>
        <nav aria-label="Workspace navigation" className="mt-10 flex flex-col gap-1.5 text-sm">
          {[
            { href: "/dashboard", label: "Overview" },
            { href: "/projects", label: "Projects" },
            { href: "/commitments", label: "Commitments" },
            { href: "/evidence", label: "Evidence" },
            { href: "/accountability", label: "Accountability" },
            { href: "/analytics", label: "Analytics" },
            { href: "/geospatial", label: "Geospatial" },
            { href: "/reports", label: "Reports" },
            { href: "/profile", label: "Profile & Security" },
          ].map((item) => {
            const active =
              pathname === item.href ||
              (item.href !== "/dashboard" && pathname?.startsWith(`${item.href}/`));
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                onClick={() => setOpen(false)}
                className={`rounded-lg px-4 py-2.5 transition ${
                  active
                    ? "bg-white/15 font-semibold text-white"
                    : "text-white/80 hover:bg-white/10"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
          {canManageAdmin && (
            <Link
              href="/admin"
              aria-current={pathname?.startsWith("/admin") ? "page" : undefined}
              onClick={() => setOpen(false)}
              className={`mt-2 rounded-lg border border-white/15 px-4 py-2.5 transition ${
                pathname?.startsWith("/admin")
                  ? "bg-white/20 font-semibold text-white"
                  : "text-white/90 hover:bg-white/10"
              }`}
            >
              Administration
            </Link>
          )}
        </nav>
      </aside>
      <div className="lg:pl-72">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-[#d8e3df] bg-white/95 px-5 backdrop-blur sm:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation menu"
              aria-expanded={open}
              aria-controls="dashboard-sidebar"
              className="rounded-md border border-[#b8cbc5] px-3 py-2 text-sm text-[#12372a] lg:hidden"
              onClick={() => setOpen(true)}
            >
              Menu
            </button>
            <div>
              <p className="text-sm font-semibold text-[#12372a]">Dashboard</p>
              <p className="text-xs text-[#517166]">
                {user
                  ? `${user.full_name} · ${user.role.replace("_", " ")}`
                  : "TerraTrace AI"}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {user ? (
              <>
                <Badge tone="teal">{user.role.replace("_", " ")}</Badge>
                <Link
                  href="/profile"
                  className="text-xs font-semibold text-[#12372a] hover:underline"
                >
                  Account
                </Link>
                <button
                  type="button"
                  onClick={handleSignOut}
                  className="rounded-md border border-[#b8cbc5] px-3 py-1.5 text-xs font-semibold text-[#12372a] hover:bg-[#edf4f1]"
                >
                  Sign out
                </button>
              </>
            ) : (
              <Link
                href="/login"
                className="rounded-md bg-[#12372a] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#0b2a20]"
              >
                Sign in
              </Link>
            )}
            <Link href="/" className="text-sm font-medium text-[#0f766e]">
              Home
            </Link>
          </div>
        </header>
        <main id="main-content" tabIndex={-1} className="p-5 outline-none sm:p-8">
          {isInsideProvider && loading ? (
            <Card className="mx-auto max-w-xl p-6 text-center">
              <p className="text-sm font-medium text-[#517166]">
                Verifying authenticated session…
              </p>
            </Card>
          ) : isInsideProvider && !user ? (
            <Card className="mx-auto max-w-xl space-y-4 p-8 text-center">
              <Badge tone="neutral">
                {sessionExpired ? "Session expired" : "Authentication required"}
              </Badge>
              <h1 className="text-2xl font-semibold text-[#12372a]">
                {sessionExpired
                  ? "Your session has expired"
                  : "Sign in to access TerraTrace AI"}
              </h1>
              <p className="text-sm text-[#517166]">
                {sessionExpired
                  ? "For your security, inactive or revoked sessions require a fresh sign-in."
                  : "Environmental accountability workspaces enforce role-based access control and project isolation."}
              </p>
              <div className="flex flex-wrap justify-center gap-3 pt-2">
                <Link
                  href={`/login${sessionExpired ? "?reason=session_expired" : ""}`}
                  className="rounded-lg bg-[#12372a] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#0b2a20]"
                >
                  Sign in
                </Link>
                <Link
                  href="/register"
                  className="rounded-lg border border-[#b8cbc5] bg-white px-5 py-2.5 text-sm font-semibold text-[#12372a] hover:bg-[#edf4f1]"
                >
                  Create account
                </Link>
              </div>
            </Card>
          ) : isInsideProvider && !isAuthorizedForRoute ? (
            <Card className="mx-auto max-w-xl space-y-4 p-8 text-center">
              <Badge tone="neutral">403 Access Denied</Badge>
              <h1 className="text-2xl font-semibold text-[#12372a]">
                Insufficient permissions
              </h1>
              <p className="text-sm text-[#517166]">
                Your account ({user?.role.replace("_", " ")}) does not hold the
                required permission ({requiredPermission}) for this section.
              </p>
              <div className="flex justify-center gap-3 pt-2">
                <Link
                  href="/dashboard"
                  className="rounded-lg bg-[#12372a] px-5 py-2.5 text-sm font-semibold text-white"
                >
                  Return to dashboard
                </Link>
                <Link
                  href="/profile"
                  className="rounded-lg border border-[#b8cbc5] px-5 py-2.5 text-sm font-semibold text-[#12372a]"
                >
                  View my permissions
                </Link>
              </div>
            </Card>
          ) : (
            children
          )}
        </main>
      </div>
    </div>
  );
}
