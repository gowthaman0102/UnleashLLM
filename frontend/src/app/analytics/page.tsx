"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import {
  CategoryBreakdownChart,
  EvidenceTierFunnel,
  IndicatorBreakdownChart,
  ReportingTrendsChart,
} from "@/components/analytics-charts";
import { DashboardShell } from "@/components/dashboard-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { fetchPortfolioAnalytics } from "@/lib/api";
import type {
  AnalyticsFilters,
  PeriodGranularity,
  PortfolioAnalyticsResponse,
} from "@/types/analytics";

const ATTENTION_STYLES: Record<string, string> = {
  critical_review: "bg-[#fff4ef] text-[#9a3f28]",
  elevated: "bg-[#fff4e5] text-[#9a5005]",
  moderate: "bg-[#edf2f7] text-[#1d4f91]",
  low: "bg-[#e6f4f1] text-[#0f766e]",
};

function AnalyticsContent() {
  const searchParams = useSearchParams();
  const initialProjectId = searchParams.get("project_id") ?? "";

  const [projectId, setProjectId] = useState<string>(initialProjectId);
  const [stateFilter, setStateFilter] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [dateFrom, setDateFrom] = useState<string>("");
  const [dateTo, setDateTo] = useState<string>("");
  const [granularity, setGranularity] = useState<PeriodGranularity>("month");

  const [data, setData] = useState<PortfolioAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback((filters: AnalyticsFilters) => {
    let active = true;
    fetchPortfolioAnalytics(filters)
      .then((res) => {
        if (active) {
          setData(res);
          setError(null);
        }
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Unable to load portfolio analytics.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    return loadAnalytics({
      project_id: projectId || undefined,
      state: stateFilter || undefined,
      status: statusFilter || undefined,
      category: categoryFilter || undefined,
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      granularity,
    });
  }, [
    projectId,
    stateFilter,
    statusFilter,
    categoryFilter,
    dateFrom,
    dateTo,
    granularity,
    loadAnalytics,
  ]);

  function resetFilters() {
    setLoading(true);
    setProjectId("");
    setStateFilter("");
    setStatusFilter("");
    setCategoryFilter("");
    setDateFrom("");
    setDateTo("");
    setGranularity("month");
  }

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <Badge tone="teal">Phase 6 · Advanced analytics</Badge>
            <h1 className="mt-4 text-3xl font-semibold tracking-tight text-[#12372a]">
              Portfolio accountability analytics
            </h1>
            <p className="mt-2 text-sm text-[#517166]">
              Deterministic cross-project metrics, category coverage ratios,
              evidence verification funnels, and discrepancy review workload.
            </p>
          </div>
          <Link
            href={projectId ? `/geospatial?project_id=${projectId}` : "/geospatial"}
            className="inline-flex min-h-11 items-center justify-center rounded-lg border border-[#b8cbc5] bg-white px-4 text-sm font-semibold text-[#12372a] hover:bg-[#edf4f1]"
          >
            Open geospatial map
          </Link>
        </div>

        <Card className="space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold uppercase tracking-[0.12em] text-[#517166]">
              Analytics filters
            </h2>
            <Button
              type="button"
              variant="secondary"
              className="min-h-9 px-3 text-xs"
              onClick={resetFilters}
            >
              Reset filters
            </Button>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="text-xs font-medium text-[#12372a]">
              Project
              <select
                aria-label="Filter analytics by project"
                value={projectId}
                onChange={(e) => {
                  setLoading(true);
                  setProjectId(e.target.value);
                }}
                className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              >
                <option value="">All projects</option>
                {data?.facets.projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="text-xs font-medium text-[#12372a]">
              State / region
              <select
                aria-label="Filter analytics by state"
                value={stateFilter}
                onChange={(e) => {
                  setLoading(true);
                  setStateFilter(e.target.value);
                }}
                className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              >
                <option value="">All states</option>
                {data?.facets.available_states.map((st) => (
                  <option key={st} value={st}>
                    {st}
                  </option>
                ))}
              </select>
            </label>

            <label className="text-xs font-medium text-[#12372a]">
              Commitment category
              <select
                aria-label="Filter analytics by category"
                value={categoryFilter}
                onChange={(e) => {
                  setLoading(true);
                  setCategoryFilter(e.target.value);
                }}
                className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              >
                <option value="">All categories</option>
                {data?.facets.available_categories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat.replaceAll("_", " ")}
                  </option>
                ))}
              </select>
            </label>

            <label className="text-xs font-medium text-[#12372a]">
              Project status
              <select
                aria-label="Filter analytics by project status"
                value={statusFilter}
                onChange={(e) => {
                  setLoading(true);
                  setStatusFilter(e.target.value);
                }}
                className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              >
                <option value="">All statuses</option>
                <option value="active">Active</option>
                <option value="on_hold">On hold</option>
                <option value="completed">Completed</option>
                <option value="cancelled">Cancelled</option>
              </select>
            </label>

            <label className="text-xs font-medium text-[#12372a]">
              Date from
              <input
                type="date"
                aria-label="Analytics date from"
                value={dateFrom}
                onChange={(e) => {
                  setLoading(true);
                  setDateFrom(e.target.value);
                }}
                className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              />
            </label>

            <label className="text-xs font-medium text-[#12372a]">
              Date to
              <input
                type="date"
                aria-label="Analytics date to"
                value={dateTo}
                onChange={(e) => {
                  setLoading(true);
                  setDateTo(e.target.value);
                }}
                className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              />
            </label>

            <label className="text-xs font-medium text-[#12372a]">
              Trend granularity
              <select
                aria-label="Analytics period granularity"
                value={granularity}
                onChange={(e) => {
                  setLoading(true);
                  setGranularity(e.target.value as PeriodGranularity);
                }}
                className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              >
                <option value="month">Monthly</option>
                <option value="quarter">Quarterly</option>
              </select>
            </label>
          </div>
        </Card>

        {loading && (
          <p className="text-sm text-[#517166]">
            Computing portfolio analytics…
          </p>
        )}

        {error && (
          <div className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-4 text-sm text-[#7a3926]">
            {error}
          </div>
        )}

        {!loading && !error && data && (
          <>
            {data.summary.projects_count === 0 ? (
              <Card className="text-center">
                <h2 className="text-lg font-semibold text-[#12372a]">
                  No projects available yet
                </h2>
                <p className="mt-2 text-sm text-[#517166]">
                  Create a project and upload environmental commitments or
                  evidence reports to populate portfolio analytics.
                </p>
                <Link
                  href="/projects/new"
                  className="mt-4 inline-flex min-h-11 items-center justify-center rounded-lg bg-[#12372a] px-5 text-sm font-semibold text-white"
                >
                  Create project
                </Link>
              </Card>
            ) : (
              <>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <Card className="p-4">
                    <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[#517166]">
                      Scoped projects
                    </p>
                    <p className="mt-2 text-2xl font-semibold text-[#12372a]">
                      {data.summary.filtered_projects_count}
                      <span className="ml-2 text-xs font-normal text-[#517166]">
                        / {data.summary.projects_count} total
                      </span>
                    </p>
                    <p className="mt-1 text-xs text-[#517166]">
                      {data.summary.mapped_projects_count} geo-mapped ·{" "}
                      {data.summary.geospatial_sites_total} monitoring sites
                    </p>
                  </Card>

                  <Card className="p-4">
                    <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[#517166]">
                      Evidence linkage
                    </p>
                    <p className="mt-2 text-2xl font-semibold text-[#0f766e]">
                      {data.summary.evidence_coverage_pct.toFixed(1)}%
                    </p>
                    <p className="mt-1 text-xs text-[#517166]">
                      {data.summary.approved_commitments} approved commitments ·{" "}
                      {data.summary.commitments_awaiting_evidence} awaiting evidence
                    </p>
                  </Card>

                  <Card className="p-4">
                    <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[#517166]">
                      Evidence verification
                    </p>
                    <p className="mt-2 text-2xl font-semibold text-[#12372a]">
                      {data.summary.evidence_verified}
                      <span className="ml-2 text-xs font-normal text-[#517166]">
                        verified / {data.summary.evidence_total} total
                      </span>
                    </p>
                    <p className="mt-1 text-xs text-[#517166]">
                      {data.summary.pending_human_reviews} human reviews pending
                    </p>
                  </Card>

                  <Card className="p-4">
                    <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[#517166]">
                      Discrepancy review queue
                    </p>
                    <p className="mt-2 text-2xl font-semibold text-[#9a3f28]">
                      {data.summary.confirmed_discrepancies}
                      <span className="ml-2 text-xs font-normal text-[#9a5005]">
                        + {data.summary.potential_discrepancies} potential
                      </span>
                    </p>
                    <p className="mt-1 text-xs text-[#517166]">
                      {data.summary.missed_reporting_periods_total} missed
                      reporting periods flagged
                    </p>
                  </Card>
                </div>

                <Card className="space-y-4">
                  <div>
                    <h2 className="text-lg font-semibold text-[#12372a]">
                      Accountability state distribution
                    </h2>
                    <p className="text-xs text-[#517166]">
                      Tracks evidence review progress across approved commitments
                      without conflating AI-flagged signals with human-confirmed
                      findings.
                    </p>
                  </div>
                  <IndicatorBreakdownChart
                    breakdown={data.indicator_breakdown}
                  />
                </Card>

                <div className="grid gap-6 lg:grid-cols-2">
                  <Card className="space-y-4">
                    <div>
                      <h2 className="text-lg font-semibold text-[#12372a]">
                        Reporting and verification trends
                      </h2>
                      <p className="text-xs text-[#517166]">
                        Chronological document ingestion, evidence reporting,
                        drift flagging, and human review completions.
                      </p>
                    </div>
                    <ReportingTrendsChart points={data.reporting_trends} />
                  </Card>

                  <Card className="space-y-4">
                    <div>
                      <h2 className="text-lg font-semibold text-[#12372a]">
                        Evidence strength & verification funnel
                      </h2>
                      <p className="text-xs text-[#517166]">
                        Separates self-reported activities from submitted
                        monitoring records and verified outcomes.
                      </p>
                    </div>
                    <EvidenceTierFunnel tiers={data.evidence_tier_breakdown} />
                  </Card>
                </div>

                <Card className="space-y-4">
                  <div>
                    <h2 className="text-lg font-semibold text-[#12372a]">
                      Category coverage & discrepancy breakdown
                    </h2>
                    <p className="text-xs text-[#517166]">
                      Coverage reflects approved commitments with linked evidence
                      or active discrepancies—never an automated legal verdict.
                    </p>
                  </div>
                  <CategoryBreakdownChart rows={data.category_breakdown} />
                </Card>

                {data.finding_classification_breakdown.length > 0 && (
                  <Card className="space-y-4 overflow-x-auto">
                    <h2 className="text-lg font-semibold text-[#12372a]">
                      Drift findings by classification
                    </h2>
                    <table className="w-full min-w-[540px] text-left text-sm">
                      <thead>
                        <tr className="border-b border-[#d8e3df] text-xs uppercase text-[#517166]">
                          <th className="py-2 pr-4">Finding type</th>
                          <th className="py-2 pr-4">Total</th>
                          <th className="py-2 pr-4">Potential</th>
                          <th className="py-2 pr-4">Confirmed</th>
                          <th className="py-2">Dismissed</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.finding_classification_breakdown.map((row) => (
                          <tr
                            key={row.finding_type}
                            className="border-b border-[#edf4f1]"
                          >
                            <td className="py-2.5 pr-4 font-medium text-[#12372a]">
                              {row.finding_type.replaceAll("_", " ")}
                            </td>
                            <td className="py-2.5 pr-4">{row.total}</td>
                            <td className="py-2.5 pr-4 text-[#9a5005]">
                              {row.potential_discrepancy}
                            </td>
                            <td className="py-2.5 pr-4 font-semibold text-[#9a3f28]">
                              {row.confirmed_discrepancy}
                            </td>
                            <td className="py-2.5 text-[#517166]">
                              {row.dismissed}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </Card>
                )}

                <Card className="space-y-4 overflow-x-auto">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-lg font-semibold text-[#12372a]">
                      Cross-project comparison
                    </h2>
                    <span className="text-xs text-[#517166]">
                      Ordered by confirmed & pending human review priority
                    </span>
                  </div>
                  <table className="w-full min-w-[720px] text-left text-sm">
                    <thead>
                      <tr className="border-b border-[#d8e3df] text-xs uppercase text-[#517166]">
                        <th className="py-2 pr-4">Project</th>
                        <th className="py-2 pr-4">Region / map</th>
                        <th className="py-2 pr-4">Commitments</th>
                        <th className="py-2 pr-4">Verified evidence</th>
                        <th className="py-2 pr-4">Pending reviews</th>
                        <th className="py-2 pr-4">Discrepancies</th>
                        <th className="py-2">Review queue</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.project_comparisons.map((row) => (
                        <tr
                          key={row.project_id}
                          className="border-b border-[#edf4f1]"
                        >
                          <td className="py-3 pr-4">
                            <Link
                              href={`/projects/${row.project_id}`}
                              className="font-semibold text-[#12372a] hover:text-[#0f766e] hover:underline"
                            >
                              {row.project_name}
                            </Link>
                            <p className="text-xs text-[#517166]">
                              {row.project_type} · {row.status}
                            </p>
                          </td>
                          <td className="py-3 pr-4 text-xs text-[#517166]">
                            <p>{row.state ?? "Unspecified"}</p>
                            <p>
                              {row.has_coordinates ? "Mapped" : "Unmapped"} ·{" "}
                              {row.geospatial_sites_count} sites
                            </p>
                          </td>
                          <td className="py-3 pr-4">
                            {row.approved_commitments}
                            <p className="text-xs text-[#517166]">
                              {row.evidence_coverage_pct.toFixed(0)}% linked
                            </p>
                          </td>
                          <td className="py-3 pr-4 text-[#0f766e]">
                            {row.evidence_verified}
                          </td>
                          <td className="py-3 pr-4">{row.pending_human_reviews}</td>
                          <td className="py-3 pr-4 text-xs">
                            <span className="font-semibold text-[#9a3f28]">
                              {row.confirmed_discrepancies} confirmed
                            </span>
                            <span className="block text-[#9a5005]">
                              {row.potential_discrepancies} potential
                            </span>
                          </td>
                          <td className="py-3">
                            <span
                              className={`inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ${
                                ATTENTION_STYLES[row.attention_level] ??
                                ATTENTION_STYLES.low
                              }`}
                            >
                              {row.attention_level.replaceAll("_", " ")}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </Card>

                <div className="rounded-xl border border-[#d8e3df] bg-[#f7faf8] p-4 text-xs text-[#517166]">
                  {data.disclaimer}
                </div>
              </>
            )}
          </>
        )}
      </div>
    </DashboardShell>
  );
}

export default function AnalyticsPage() {
  return (
    <Suspense
      fallback={
        <DashboardShell>
          <p className="text-sm text-[#517166]">Loading analytics workspace…</p>
        </DashboardShell>
      }
    >
      <AnalyticsContent />
    </Suspense>
  );
}
