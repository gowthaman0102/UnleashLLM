"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { DashboardShell } from "@/components/dashboard-shell";
import { ReportsWorkspace } from "@/components/reports-workspace";

function ReportsPageContent() {
  const searchParams = useSearchParams();
  const initialProjectId = searchParams.get("project_id") ?? "";
  return (
    <DashboardShell>
      <ReportsWorkspace initialProjectId={initialProjectId} />
    </DashboardShell>
  );
}

export default function ReportsPage() {
  return (
    <Suspense
      fallback={
        <DashboardShell>
          <p className="text-sm text-[#517166]">Loading reports workspace…</p>
        </DashboardShell>
      }
    >
      <ReportsPageContent />
    </Suspense>
  );
}
