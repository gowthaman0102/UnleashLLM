import { DashboardShell } from "@/components/dashboard-shell";
import { HealthStatus } from "@/components/health-status";
import { PortfolioOverviewWidget } from "@/components/portfolio-overview-widget";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";

export default function DashboardPage() {
  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <Badge tone="teal">Environmental accountability platform</Badge>
            <h1 className="mt-4 text-3xl font-semibold tracking-tight text-[#12372a]">
              Accountability overview
            </h1>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-[#517166]">
              Monitor system health, portfolio-wide commitments, evidence
              verification status, and geospatial readiness across authorized
              projects.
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
              Analytics & spatial readiness
            </h2>
            <p className="mt-3 text-sm leading-6 text-[#517166]">
              Cross-project accountability metrics and WGS84 spatial views are
              computed directly from verified PostgreSQL records.
            </p>
          </Card>
        </div>

        <div className="mt-5">
          <Card>
            <h2 className="text-lg font-semibold text-[#12372a]">
              Portfolio activity
            </h2>
            <PortfolioOverviewWidget />
          </Card>
        </div>
      </div>
    </DashboardShell>
  );
}
