"use client";

import Link from "next/link";

import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";

export default function UnauthorizedPage() {
  return (
    <div className="min-h-screen bg-[#f7faf8] text-[#17342b]">
      <SiteHeader />
      <main className="mx-auto max-w-7xl px-5 py-16 sm:px-8">
        <Card className="mx-auto max-w-lg space-y-4 p-8 text-center">
          <Badge tone="neutral">401 / 403 Access Restricted</Badge>
          <h1 className="text-2xl font-semibold text-[#12372a]">
            Access denied or sign-in required
          </h1>
          <p className="text-sm text-[#517166]">
            You do not have permission to view the requested TerraTrace AI
            resource, or your session has expired. Access decisions are enforced
            on the backend API for every project and file download.
          </p>
          <div className="flex flex-wrap justify-center gap-3 pt-2">
            <Link
              href="/login"
              className="rounded-lg bg-[#12372a] px-5 py-2.5 text-sm font-semibold text-white"
            >
              Sign in
            </Link>
            <Link
              href="/dashboard"
              className="rounded-lg border border-[#b8cbc5] bg-white px-5 py-2.5 text-sm font-semibold text-[#12372a]"
            >
              Return to dashboard
            </Link>
          </div>
        </Card>
      </main>
      <SiteFooter />
    </div>
  );
}
