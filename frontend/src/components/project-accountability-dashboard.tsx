"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { fetchProjectAccountabilityDashboard } from "@/lib/api";
import type {
  AccountabilityIndicatorStatus,
  ProjectAccountabilityDashboard as DashboardData,
} from "@/types/accountability";

type Props = {
  projectId: string;
  refreshToken?: number;
  onDataLoaded?: (dashboard: DashboardData) => void;
};

function indicatorTone(
  status: AccountabilityIndicatorStatus,
): "teal" | "green" | "neutral" {
  if (status === "evidence_verified" || status === "discrepancy_confirmed") {
    return "teal";
  }
  if (status === "potential_discrepancy_identified") {
    return "green";
  }
  return "neutral";
}

export function ProjectAccountabilityDashboard({
  projectId,
  refreshToken = 0,
  onDataLoaded,
}: Props) {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchProjectAccountabilityDashboard(projectId)
      .then((dash) => {
        if (!active) return;
        setData(dash);
        setError(null);
        onDataLoaded?.(dash);
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Unable to load accountability dashboard.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId, refreshToken, onDataLoaded]);

  if (loading && !data) {
    return (
      <Card>
        <p className="text-sm text-[#517166]">
          Loading project accountability metrics…
        </p>
      </Card>
    );
  }

  if (error) {
    return (
      <Card>
        <p className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-3 text-sm text-[#7a3926]">
          {error}
        </p>
      </Card>
    );
  }

  if (!data) return null;

  const stats = [
    { label: "Approved commitments", value: data.approved_commitments },
    { label: "Evidence verified", value: data.evidence_verified },
    { label: "Evidence unreviewed", value: data.evidence_unverified },
    { label: "Awaiting evidence", value: data.commitments_awaiting_evidence },
    { label: "Pending human reviews", value: data.pending_human_reviews },
    { label: "Potential discrepancies", value: data.potential_discrepancies },
    { label: "Confirmed discrepancies", value: data.confirmed_discrepancies },
    {
      label: "Missed periods",
      value: data.missed_reporting_periods_total,
    },
  ];

  const indicatorStates: Array<{
    key: AccountabilityIndicatorStatus;
    label: string;
  }> = [
    { key: "no_evidence_submitted", label: "No evidence submitted" },
    {
      key: "evidence_submitted_unreviewed",
      label: "Evidence submitted (unreviewed)",
    },
    { key: "evidence_verified", label: "Evidence verified" },
    {
      key: "potential_discrepancy_identified",
      label: "Potential discrepancy identified",
    },
    {
      key: "discrepancy_confirmed",
      label: "Discrepancy confirmed by reviewer",
    },
  ];

  return (
    <div className="space-y-5">
      <Card>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <Badge tone="teal">Stage 5.6 · Accountability dashboard</Badge>
            <h2 className="mt-2 text-lg font-semibold text-[#12372a]">
              Project accountability status & evidence coverage
            </h2>
            <p className="mt-1 text-sm text-[#517166]">
              All metrics distinguish unreviewed evidence or AI candidates from
              human-verified conclusions and confirmed discrepancies.
            </p>
          </div>
          <Link
            href={`/projects/${projectId}/accountability`}
            className="inline-flex min-h-10 items-center justify-center rounded-lg border border-[#b8cbc5] bg-white px-4 text-xs font-semibold text-[#12372a]"
          >
            Full accountability view
          </Link>
        </div>

        <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {stats.map((s) => (
            <div
              key={s.label}
              className="rounded-xl border border-[#d8e3df] bg-[#f7faf8] p-4"
            >
              <p className="text-xs font-medium text-[#517166]">{s.label}</p>
              <p className="mt-1 text-2xl font-semibold text-[#12372a]">
                {s.value}
              </p>
            </div>
          ))}
        </div>

        <div className="mt-5 rounded-xl border border-[#d8e3df] bg-[#f7faf8] p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-[#12372a]">
            Indicator breakdown across approved commitments
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            {indicatorStates.map((st) => (
              <Badge key={st.key} tone={indicatorTone(st.key)}>
                {st.label}: {data.indicator_breakdown[st.key] ?? 0}
              </Badge>
            ))}
          </div>
        </div>
      </Card>

      <Card>
        <h3 className="text-base font-semibold text-[#12372a]">
          Commitment accountability matrix ({data.matrix.length})
        </h3>
        {data.matrix.length === 0 ? (
          <p className="mt-3 rounded-lg border border-dashed border-[#b8cbc5] p-4 text-sm text-[#517166]">
            No approved commitments in this project yet. Approve commitment
            candidates to track evidence coverage and promise drift.
          </p>
        ) : (
          <div className="mt-4 space-y-3">
            {data.matrix.map((row) => (
              <div
                key={row.commitment_id}
                className="rounded-xl border border-[#d8e3df] bg-[#f7faf8] p-4 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Badge tone={indicatorTone(row.indicator_status)}>
                    {row.indicator_label}
                  </Badge>
                  <span className="text-[#517166]">
                    {row.matched_evidence_count} linked ·{" "}
                    {row.verified_evidence_count} verified ·{" "}
                    {row.potential_findings_count} potential ·{" "}
                    {row.confirmed_findings_count} confirmed
                  </span>
                </div>
                <p className="mt-2 text-sm font-semibold text-[#12372a]">
                  {row.statement}
                </p>
                <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[#517166]">
                  <span>
                    Target:{" "}
                    {row.effective_target_quantity
                      ? `${row.effective_target_quantity} ${row.effective_unit ?? ""}`.trim()
                      : "Non-numeric"}
                    {row.authorized_amendments_count > 0 &&
                    row.target_quantity !== row.effective_target_quantity
                      ? ` (Orig: ${row.target_quantity} ${row.unit ?? ""})`
                      : ""}
                  </span>
                  <span>Deadline: {row.effective_deadline ?? "Unspecified"}</span>
                  <span>
                    Source:{" "}
                    {row.document_id ? (
                      <Link
                        href={`/projects/${projectId}`}
                        className="underline text-[#0f766e]"
                      >
                        {row.document_filename ?? "Source doc"} (
                        {row.source_section_ref ?? "section"})
                      </Link>
                    ) : (
                      "Source unavailable"
                    )}
                  </span>
                  {row.missed_periodic_reports_count > 0 && (
                    <span className="font-semibold text-[#9a3f28]">
                      Missed periods: {row.missed_periodic_reports_count}
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card>
        <h3 className="text-base font-semibold text-[#12372a]">
          Audit timeline ({data.timeline.length})
        </h3>
        {data.timeline.length === 0 ? (
          <p className="mt-3 text-xs text-[#517166]">
            No verified commitment, evidence, finding, or amendment events
            recorded yet.
          </p>
        ) : (
          <ol className="mt-3 space-y-2 text-xs">
            {data.timeline.map((ev, idx) => (
              <li
                key={`${ev.event_type}-${ev.timestamp}-${idx}`}
                className="flex flex-col gap-1 rounded-lg border border-[#d8e3df] bg-[#f7faf8] p-3 sm:flex-row sm:items-center sm:justify-between"
              >
                <div>
                  <span className="font-semibold text-[#12372a]">
                    {ev.title}
                  </span>
                  {ev.document_filename && (
                    <span className="ml-2 text-[#0f766e]">
                      [{ev.document_filename}]
                    </span>
                  )}
                  <p className="mt-0.5 text-[#517166]">{ev.summary}</p>
                </div>
                <div className="flex items-center gap-2">
                  {ev.status && <Badge tone="neutral">{ev.status}</Badge>}
                  <span className="text-[#517166]">
                    {ev.timestamp.slice(0, 10)}
                  </span>
                </div>
              </li>
            ))}
          </ol>
        )}
      </Card>
    </div>
  );
}
