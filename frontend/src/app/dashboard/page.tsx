import { DashboardShell } from "@/components/dashboard-shell";
import { HealthStatus } from "@/components/health-status";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";

export default function DashboardPage() {
  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <Badge tone="teal">Phase 2 foundation</Badge>
            <h1 className="mt-4 text-3xl font-semibold tracking-tight text-[#12372a]">
              Accountability overview
            </h1>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-[#517166]">
              This dashboard shell is connected to the backend health endpoints.
              Project metrics will appear after project management is implemented.
            </p>
          </div>
        </div>

        <div className="mt-8 grid gap-5 xl:grid-cols-[1fr_.8fr]">
          <Card>
            <h2 className="text-lg font-semibold text-[#12372a]">
              System health
            </h2>
            <p className="mt-2 text-sm leading-6 text-[#517166]">
              Live application and PostgreSQL connection checks.
            </p>
            <div className="mt-5">
              <HealthStatus />
            </div>
          </Card>
          <Card>
            <h2 className="text-lg font-semibold text-[#12372a]">
              Data readiness
            </h2>
            <p className="mt-3 text-sm leading-6 text-[#517166]">
              No project records are displayed in the foundation shell. Metrics
              will be derived from database records in later phases.
            </p>
          </Card>
        </div>

        <div className="mt-5">
          <Card>
            <h2 className="text-lg font-semibold text-[#12372a]">
              Recent activity
            </h2>
            <div className="mt-5 rounded-lg border border-dashed border-[#b8cbc5] bg-[#f7faf8] p-8 text-center">
              <p className="text-sm font-semibold text-[#12372a]">
                No activity to display
              </p>
              <p className="mt-2 text-sm text-[#517166]">
                Project and document processing activity will appear after
                project management is implemented.
              </p>
            </div>
          </Card>
        </div>
      </div>
    </DashboardShell>
  );
}
