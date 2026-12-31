"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  deleteReport,
  fetchProjects,
  fetchReportDetail,
  fetchReports,
  fetchReportStatus,
  generateReport,
  getReportDownloadUrl,
  regenerateReport,
} from "@/lib/api";
import type { Project } from "@/types/project";
import type {
  ReportDetail,
  ReportItem,
  ReportLanguage,
  ReportStatus,
  ReportType,
} from "@/types/report";

const REPORT_TYPE_OPTIONS: {
  value: ReportType;
  label: string;
  description: string;
}[] = [
  {
    value: "comprehensive_project",
    label: "Comprehensive Project Report",
    description:
      "Full dossier combining commitments, evidence assessments, discrepancies, analytics, geospatial sites, sources, and audit logs.",
  },
  {
    value: "project_accountability",
    label: "Project Accountability Report",
    description:
      "Project accountability indicators, verified vs pending evidence, discrepancies, and review timeline.",
  },
  {
    value: "environmental_commitments",
    label: "Environmental Commitments Report",
    description:
      "Approved and pending environmental commitments, effective targets, deadlines, and verbatim citations.",
  },
  {
    value: "evidence_verification",
    label: "Evidence & Verification Report",
    description:
      "Evidence tiers (activity, submitted, verified outcome), assessments, and human verification statuses.",
  },
  {
    value: "promise_drift_discrepancy",
    label: "Promise Drift & Discrepancy Report",
    description:
      "Overdue items, potential discrepancies awaiting review, and human-confirmed findings.",
  },
  {
    value: "environmental_analytics",
    label: "Environmental Analytics Report",
    description:
      "Project category coverage ratios, evidence funnels, and chronological reporting trends.",
  },
  {
    value: "geospatial_project",
    label: "Geospatial Project Report",
    description:
      "Project centroid coordinates, geospatial sites, Haversine buffer advisories, and verification status.",
  },
  {
    value: "portfolio_accountability",
    label: "Portfolio Accountability Report",
    description:
      "Cross-project portfolio accountability summary, regional comparisons, and unmapped project gaps.",
  },
];

const STATUS_TONE: Record<string, "green" | "teal" | "neutral"> = {
  completed: "teal",
  processing: "green",
  failed: "neutral",
};

type ReportsWorkspaceProps = {
  initialProjectId?: string;
};

export function ReportsWorkspace({
  initialProjectId = "",
}: ReportsWorkspaceProps) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<ReportDetail | null>(
    null,
  );
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Generation form state
  const [reportType, setReportType] = useState<ReportType>(
    "comprehensive_project",
  );
  const [formProjectId, setFormProjectId] = useState<string>(initialProjectId);
  const [language, setLanguage] = useState<ReportLanguage>("en");
  const [periodStart, setPeriodStart] = useState<string>("");
  const [periodEnd, setPeriodEnd] = useState<string>("");
  const [customTitle, setCustomTitle] = useState<string>("");
  const [includeAiSummary, setIncludeAiSummary] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  // History filters
  const [filterProjectId, setFilterProjectId] =
    useState<string>(initialProjectId);
  const [filterType, setFilterType] = useState<ReportType | "">("");
  const [filterStatus, setFilterStatus] = useState<ReportStatus | "">("");
  const [filterLanguage, setFilterLanguage] = useState<ReportLanguage | "">("");

  const loadHistory = useCallback(() => {
    fetchReports({
      project_id: filterProjectId || undefined,
      report_type: filterType || undefined,
      status: filterStatus || undefined,
      language: filterLanguage || undefined,
    })
      .then((rows) => {
        setReports(rows);
        setError(null);
      })
      .catch((cause) => {
        setError(
          cause instanceof Error
            ? cause.message
            : "Unable to load report history.",
        );
      })
      .finally(() => setLoading(false));
  }, [filterProjectId, filterType, filterStatus, filterLanguage]);

  useEffect(() => {
    let active = true;
    fetchProjects()
      .then((items) => {
        if (!active) return;
        setProjects(items);
        setFormProjectId((curr) => curr || items[0]?.id || "");
      })
      .catch(() => {
        // graceful fallback handled by main fetch
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  // Poll any processing reports until completed/failed
  useEffect(() => {
    const processingIds = reports
      .filter((r) => r.status === "processing")
      .map((r) => r.id);
    if (processingIds.length === 0) return;

    const timer = setInterval(() => {
      void Promise.all(
        processingIds.map((id) => fetchReportStatus(id).catch(() => null)),
      ).then((statuses) => {
        const finished = statuses.some(
          (st) => st && (st.status === "completed" || st.status === "failed"),
        );
        if (finished) {
          loadHistory();
          if (selectedDetail && processingIds.includes(selectedDetail.id)) {
            fetchReportDetail(selectedDetail.id)
              .then(setSelectedDetail)
              .catch(() => {});
          }
        }
      });
    }, 1500);

    return () => clearInterval(timer);
  }, [reports, loadHistory, selectedDetail]);

  async function handleGenerate(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);

    if (reportType !== "portfolio_accountability" && !formProjectId) {
      setFormError(
        "Please select a project for project-scoped reports.",
      );
      return;
    }
    if (periodStart && periodEnd && periodEnd < periodStart) {
      setFormError("Reporting period end date must be on or after start date.");
      return;
    }

    setSubmitting(true);
    try {
      const created = await generateReport({
        report_type: reportType,
        project_id:
          reportType === "portfolio_accountability" ? null : formProjectId,
        language,
        title: customTitle.trim() || null,
        reporting_period_start: periodStart || null,
        reporting_period_end: periodEnd || null,
        include_ai_summary: includeAiSummary,
      });
      setCustomTitle("");
      setReports((prev) => [created, ...prev]);
      const detail = await fetchReportDetail(created.id);
      setSelectedDetail(detail);
    } catch (cause) {
      setFormError(
        cause instanceof Error ? cause.message : "Failed to enqueue report.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleInspect(reportId: string) {
    try {
      const detail = await fetchReportDetail(reportId);
      setSelectedDetail(detail);
      setError(null);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to load report details.",
      );
    }
  }

  async function handleRegenerate(
    reportId: string,
    targetLang?: ReportLanguage,
  ) {
    try {
      const regen = await regenerateReport(
        reportId,
        targetLang ? { language: targetLang } : {},
      );
      setReports((prev) => [regen, ...prev]);
      const detail = await fetchReportDetail(regen.id);
      setSelectedDetail(detail);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Unable to regenerate report.",
      );
    }
  }

  async function handleDelete(reportId: string) {
    try {
      await deleteReport(reportId);
      setReports((prev) => prev.filter((item) => item.id !== reportId));
      setConfirmDeleteId(null);
      if (selectedDetail?.id === reportId) {
        setSelectedDetail(null);
      }
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Unable to delete report.",
      );
      setConfirmDeleteId(null);
    }
  }

  const isPortfolio = reportType === "portfolio_accountability";

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <Badge tone="teal">Bilingual stakeholder reports</Badge>
          <h1 className="mt-4 text-3xl font-semibold tracking-tight text-[#12372a]">
            Accountability Reports & Exports
          </h1>
          <p className="mt-2 text-sm text-[#517166]">
            Generate source-traceable PDF, CSV, and JSON reports in English or
            Tamil (தமிழ்) directly from verified PostgreSQL accountability records.
          </p>
        </div>
        <Link
          href="/accountability"
          className="inline-flex min-h-11 items-center justify-center rounded-lg border border-[#b8cbc5] bg-white px-4 text-sm font-semibold text-[#12372a] hover:bg-[#edf4f1]"
        >
          Open accountability console
        </Link>
      </div>

      <Card className="space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-[#12372a]">
            Generate stakeholder report
          </h2>
          <p className="text-xs text-[#517166]">
            Completed reports preserve immutable database snapshots, SHA-256
            checksums, and clear separation between AI-extracted candidates and
            human-confirmed findings.
          </p>
        </div>

        <form
          onSubmit={handleGenerate}
          className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
        >
          <label className="text-xs font-medium text-[#12372a] sm:col-span-2">
            Report type
            <select
              aria-label="Report type"
              value={reportType}
              onChange={(e) => setReportType(e.target.value as ReportType)}
              className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
            >
              {REPORT_TYPE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
            <span className="mt-1 block text-[11px] font-normal text-[#517166]">
              {
                REPORT_TYPE_OPTIONS.find((item) => item.value === reportType)
                  ?.description
              }
            </span>
          </label>

          <label className="text-xs font-medium text-[#12372a]">
            Project scope
            <select
              aria-label="Report project"
              disabled={isPortfolio}
              value={isPortfolio ? "" : formProjectId}
              onChange={(e) => setFormProjectId(e.target.value)}
              className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm disabled:bg-[#eef2f0] disabled:text-[#517166]"
            >
              {isPortfolio ? (
                <option value="">All portfolio projects</option>
              ) : (
                <>
                  <option value="">Select a project…</option>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </>
              )}
            </select>
          </label>

          <label className="text-xs font-medium text-[#12372a]">
            Report language
            <select
              aria-label="Report language"
              value={language}
              onChange={(e) => setLanguage(e.target.value as ReportLanguage)}
              className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
            >
              <option value="en">English (en)</option>
              <option value="ta">தமிழ் · Tamil (ta)</option>
            </select>
          </label>

          <label className="text-xs font-medium text-[#12372a]">
            Period start (optional)
            <input
              type="date"
              aria-label="Reporting period start"
              value={periodStart}
              onChange={(e) => setPeriodStart(e.target.value)}
              className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
            />
          </label>

          <label className="text-xs font-medium text-[#12372a]">
            Period end (optional)
            <input
              type="date"
              aria-label="Reporting period end"
              value={periodEnd}
              onChange={(e) => setPeriodEnd(e.target.value)}
              className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
            />
          </label>

          <label className="text-xs font-medium text-[#12372a] sm:col-span-2">
            Custom title (optional)
            <input
              value={customTitle}
              onChange={(e) => setCustomTitle(e.target.value)}
              placeholder="Leave blank for bilingual default report title"
              className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
            />
          </label>

          <label className="flex items-center gap-2 text-xs font-medium text-[#12372a] sm:col-span-2 lg:col-span-3">
            <input
              type="checkbox"
              checked={includeAiSummary}
              onChange={(e) => setIncludeAiSummary(e.target.checked)}
            />
            Include optional local Qwen3 AI executive summary (automatically
            falls back to deterministic database summary if Ollama is offline)
          </label>

          <div className="flex items-end">
            <Button
              type="submit"
              disabled={submitting}
              className="min-h-10 w-full"
            >
              {submitting ? "Generating…" : "Generate report"}
            </Button>
          </div>
        </form>

        {formError && (
          <div className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-3 text-xs text-[#7a3926]">
            {formError}
          </div>
        )}
      </Card>

      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-[#12372a]">
            Report history & immutable versions
          </h2>
          <div className="grid gap-2 sm:grid-cols-4">
            <select
              aria-label="Filter history by project"
              value={filterProjectId}
              onChange={(e) => {
                setLoading(true);
                setFilterProjectId(e.target.value);
              }}
              className="min-h-9 rounded-lg border border-[#b8cbc5] bg-white px-2.5 text-xs"
            >
              <option value="">All projects</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter history by report type"
              value={filterType}
              onChange={(e) => {
                setLoading(true);
                setFilterType(e.target.value as ReportType | "");
              }}
              className="min-h-9 rounded-lg border border-[#b8cbc5] bg-white px-2.5 text-xs"
            >
              <option value="">All report types</option>
              {REPORT_TYPE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter history by status"
              value={filterStatus}
              onChange={(e) => {
                setLoading(true);
                setFilterStatus(e.target.value as ReportStatus | "");
              }}
              className="min-h-9 rounded-lg border border-[#b8cbc5] bg-white px-2.5 text-xs"
            >
              <option value="">All statuses</option>
              <option value="completed">Completed</option>
              <option value="processing">Processing</option>
              <option value="failed">Failed</option>
            </select>

            <select
              aria-label="Filter history by language"
              value={filterLanguage}
              onChange={(e) => {
                setLoading(true);
                setFilterLanguage(e.target.value as ReportLanguage | "");
              }}
              className="min-h-9 rounded-lg border border-[#b8cbc5] bg-white px-2.5 text-xs"
            >
              <option value="">All languages</option>
              <option value="en">English (en)</option>
              <option value="ta">Tamil (ta)</option>
            </select>
          </div>
        </div>

        {loading && (
          <p className="text-sm text-[#517166]">Loading reports…</p>
        )}
        {error && (
          <div className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-3 text-sm text-[#7a3926]">
            {error}
          </div>
        )}

        {!loading && !error && reports.length === 0 && (
          <div className="rounded-lg border border-dashed border-[#cbdad5] bg-[#f7faf8] p-8 text-center text-sm text-[#517166]">
            No reports generated matching the selected filters.
          </div>
        )}

        {!loading && reports.length > 0 && (
          <div className="space-y-3">
            {reports.map((rep) => (
              <div
                key={rep.id}
                className="flex flex-col gap-3 rounded-xl border border-[#d8e3df] bg-[#f9fbfa] p-4 lg:flex-row lg:items-center lg:justify-between"
              >
                <div className="space-y-1 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-[#12372a]">
                      {rep.title}
                    </span>
                    <Badge tone="neutral">v{rep.version}</Badge>
                    <Badge tone="neutral">{rep.language.toUpperCase()}</Badge>
                    <Badge tone={STATUS_TONE[rep.status] ?? "neutral"}>
                      {rep.status}
                    </Badge>
                    {rep.pdf_page_count && (
                      <span className="text-xs text-[#517166]">
                        {rep.pdf_page_count} PDF pages
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-[#517166]">
                    {rep.report_type.replaceAll("_", " ")} ·{" "}
                    {rep.project_name ?? "Portfolio"} ·{" "}
                    {rep.reporting_period_start || rep.reporting_period_end
                      ? `Period: ${rep.reporting_period_start ?? "—"} to ${rep.reporting_period_end ?? "—"}`
                      : "All recorded dates"}
                  </p>
                  {rep.status === "failed" && rep.error && (
                    <p className="text-xs text-[#9a3f28]">{rep.error}</p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {rep.status === "completed" && rep.pdf_available && (
                    <a
                      href={getReportDownloadUrl(rep.id, "pdf")}
                      download
                      className="inline-flex min-h-9 items-center rounded-lg bg-[#12372a] px-3 text-xs font-semibold text-white hover:bg-[#0b2a20]"
                    >
                      PDF
                    </a>
                  )}
                  {rep.status === "completed" && rep.csv_available && (
                    <a
                      href={getReportDownloadUrl(rep.id, "csv")}
                      download
                      className="inline-flex min-h-9 items-center rounded-lg border border-[#b8cbc5] bg-white px-3 text-xs font-semibold text-[#12372a] hover:bg-[#edf4f1]"
                    >
                      CSV
                    </a>
                  )}
                  {rep.status === "completed" && rep.json_available && (
                    <a
                      href={getReportDownloadUrl(rep.id, "json")}
                      download
                      className="inline-flex min-h-9 items-center rounded-lg border border-[#b8cbc5] bg-white px-3 text-xs font-semibold text-[#12372a] hover:bg-[#edf4f1]"
                    >
                      JSON
                    </a>
                  )}
                  <Button
                    type="button"
                    variant="secondary"
                    className="min-h-9 px-3 text-xs"
                    onClick={() => handleInspect(rep.id)}
                  >
                    Inspect
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    className="min-h-9 px-3 text-xs"
                    onClick={() => handleRegenerate(rep.id)}
                  >
                    Regenerate
                  </Button>
                  {rep.status !== "processing" &&
                    (confirmDeleteId === rep.id ? (
                      <span
                        role="group"
                        aria-label={`Confirm deletion of ${rep.title}`}
                        className="inline-flex items-center gap-1.5"
                      >
                        <button
                          type="button"
                          onClick={() => void handleDelete(rep.id)}
                          className="min-h-9 rounded-lg bg-[#9a3f28] px-3 text-xs font-semibold text-white hover:bg-[#7a3926]"
                        >
                          Confirm
                        </button>
                        <Button
                          type="button"
                          variant="secondary"
                          className="min-h-9 px-3 text-xs"
                          onClick={() => setConfirmDeleteId(null)}
                        >
                          Cancel
                        </Button>
                      </span>
                    ) : (
                      <Button
                        type="button"
                        variant="secondary"
                        className="min-h-9 px-3 text-xs text-[#9a3f28]"
                        onClick={() => setConfirmDeleteId(rep.id)}
                      >
                        Delete
                      </Button>
                    ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      {selectedDetail && (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <Badge tone="teal">
                Snapshot v{selectedDetail.version} ·{" "}
                {selectedDetail.language.toUpperCase()}
              </Badge>
              <h2 className="mt-2 text-lg font-semibold text-[#12372a]">
                {selectedDetail.title}
              </h2>
              <p className="text-xs text-[#517166]">
                Summary mode: {selectedDetail.ai_summary_status ?? "—"} · PDF
                renderer: {selectedDetail.pdf_renderer_engine ?? "pending"}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="secondary"
                className="min-h-9 px-3 text-xs"
                onClick={() =>
                  handleRegenerate(
                    selectedDetail.id,
                    selectedDetail.language === "en" ? "ta" : "en",
                  )
                }
              >
                Regenerate in{" "}
                {selectedDetail.language === "en" ? "Tamil (ta)" : "English (en)"}
              </Button>
              <Button
                type="button"
                variant="secondary"
                className="min-h-9 px-3 text-xs"
                onClick={() => setSelectedDetail(null)}
              >
                Close
              </Button>
            </div>
          </div>

          {selectedDetail.executive_summary && (
            <div className="rounded-lg border border-[#cbdad5] bg-[#edf4f1] p-4 text-sm whitespace-pre-line text-[#17342b]">
              {selectedDetail.executive_summary}
            </div>
          )}

          <dl className="grid gap-3 rounded-lg border border-[#d8e3df] bg-[#f9fbfa] p-4 text-xs sm:grid-cols-3">
            <div>
              <dt className="text-[#517166]">PDF SHA-256</dt>
              <dd className="mt-1 break-all font-mono text-[#12372a]">
                {selectedDetail.pdf_sha256 ?? "Pending / unavailable"}
              </dd>
            </div>
            <div>
              <dt className="text-[#517166]">CSV SHA-256</dt>
              <dd className="mt-1 break-all font-mono text-[#12372a]">
                {selectedDetail.csv_sha256 ?? "Pending / unavailable"}
              </dd>
            </div>
            <div>
              <dt className="text-[#517166]">Source counts</dt>
              <dd className="mt-1 font-mono text-[#12372a]">
                Docs: {String(selectedDetail.source_summary.documents_count ?? 0)}{" "}
                · Commitments:{" "}
                {String(selectedDetail.source_summary.commitments_count ?? 0)} ·
                Evidence:{" "}
                {String(selectedDetail.source_summary.evidence_count ?? 0)}
              </dd>
            </div>
          </dl>
        </Card>
      )}
    </div>
  );
}
