"use client";

import type {
  CategoryAnalyticsRow,
  EvidenceTierAnalyticsRow,
  ReportingTrendPoint,
} from "@/types/analytics";

const INDICATOR_META: {
  key: string;
  label: string;
  color: string;
  textColor: string;
}[] = [
  {
    key: "evidence_verified",
    label: "Evidence verified",
    color: "#0f766e",
    textColor: "#0f766e",
  },
  {
    key: "evidence_submitted_unreviewed",
    label: "Submitted, awaiting review",
    color: "#2b6cb0",
    textColor: "#1d4f91",
  },
  {
    key: "no_evidence_submitted",
    label: "No evidence submitted",
    color: "#517166",
    textColor: "#517166",
  },
  {
    key: "potential_discrepancy_identified",
    label: "Potential discrepancy (needs review)",
    color: "#b45309",
    textColor: "#9a5005",
  },
  {
    key: "discrepancy_confirmed",
    label: "Discrepancy human-confirmed",
    color: "#b4432a",
    textColor: "#9a3f28",
  },
];

export function IndicatorBreakdownChart({
  breakdown,
}: {
  breakdown: Record<string, number>;
}) {
  const total = INDICATOR_META.reduce(
    (sum, item) => sum + (breakdown[item.key] ?? 0),
    0,
  );

  if (total === 0) {
    return (
      <div className="rounded-lg border border-dashed border-[#cbdad5] bg-[#f7faf8] p-6 text-center text-sm text-[#517166]">
        No approved commitments match the current filter selection.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div
        className="flex h-5 w-full overflow-hidden rounded-full bg-[#eef2f0]"
        role="img"
        aria-label="Accountability indicator distribution bar"
      >
        {INDICATOR_META.map((item) => {
          const count = breakdown[item.key] ?? 0;
          if (count <= 0) return null;
          const pct = (count / total) * 100;
          return (
            <div
              key={item.key}
              style={{ width: `${pct}%`, backgroundColor: item.color }}
              title={`${item.label}: ${count} (${pct.toFixed(1)}%)`}
            />
          );
        })}
      </div>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {INDICATOR_META.map((item) => {
          const count = breakdown[item.key] ?? 0;
          const pct = total > 0 ? ((count / total) * 100).toFixed(1) : "0.0";
          return (
            <div
              key={item.key}
              className="flex items-center justify-between rounded-lg border border-[#e2ece8] bg-[#f9fbfa] px-3 py-2 text-xs"
            >
              <span className="flex items-center gap-2 font-medium text-[#12372a]">
                <span
                  className="inline-block h-2.5 w-2.5 shrink-0 rounded-full"
                  style={{ backgroundColor: item.color }}
                />
                {item.label}
              </span>
              <span
                className="font-semibold"
                style={{ color: item.textColor }}
              >
                {count} ({pct}%)
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function CategoryBreakdownChart({
  rows,
}: {
  rows: CategoryAnalyticsRow[];
}) {
  if (rows.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-[#cbdad5] bg-[#f7faf8] p-6 text-center text-sm text-[#517166]">
        No category breakdown available for active filters.
      </div>
    );
  }

  const maxCommitments = Math.max(...rows.map((r) => r.commitments_count), 1);

  return (
    <div className="space-y-3" data-testid="category-breakdown-chart">
      {rows.map((row) => {
        const verifiedPct =
          (row.evidence_verified_count / maxCommitments) * 100;
        const potentialPct =
          (row.potential_discrepancies_count / maxCommitments) * 100;
        const confirmedPct =
          (row.confirmed_discrepancies_count / maxCommitments) * 100;
        const awaitingPct =
          (row.awaiting_evidence_count / maxCommitments) * 100;

        return (
          <div
            key={row.category}
            className="rounded-lg border border-[#e2ece8] bg-[#f9fbfa] p-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-semibold text-[#12372a]">
                {row.category.replaceAll("_", " ")}
              </span>
              <span className="text-[#517166]">
                {row.commitments_count} commitments ·{" "}
                <strong className="text-[#0f766e]">
                  {row.coverage_pct.toFixed(1)}% evidence linked
                </strong>
              </span>
            </div>
            <div className="mt-2 flex h-3 w-full overflow-hidden rounded-full bg-[#e6eeea]">
              {verifiedPct > 0 && (
                <div
                  style={{ width: `${verifiedPct}%` }}
                  className="bg-[#0f766e]"
                  title={`Verified evidence: ${row.evidence_verified_count}`}
                />
              )}
              {potentialPct > 0 && (
                <div
                  style={{ width: `${potentialPct}%` }}
                  className="bg-[#b45309]"
                  title={`Potential discrepancies: ${row.potential_discrepancies_count}`}
                />
              )}
              {confirmedPct > 0 && (
                <div
                  style={{ width: `${confirmedPct}%` }}
                  className="bg-[#b4432a]"
                  title={`Confirmed discrepancies: ${row.confirmed_discrepancies_count}`}
                />
              )}
              {awaitingPct > 0 && (
                <div
                  style={{ width: `${awaitingPct}%` }}
                  className="bg-[#8ba199]"
                  title={`Awaiting evidence: ${row.awaiting_evidence_count}`}
                />
              )}
            </div>
            <div className="mt-1.5 flex flex-wrap gap-3 text-[11px] text-[#517166]">
              <span>Verified: {row.evidence_verified_count}</span>
              <span>Awaiting: {row.awaiting_evidence_count}</span>
              <span>Potential drift: {row.potential_discrepancies_count}</span>
              <span>Confirmed drift: {row.confirmed_discrepancies_count}</span>
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function ReportingTrendsChart({
  points,
}: {
  points: ReportingTrendPoint[];
}) {
  if (points.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-[#cbdad5] bg-[#f7faf8] p-6 text-center text-sm text-[#517166]">
        No dated documents, evidence reports, or human reviews in the selected window.
      </div>
    );
  }

  const maxVal = Math.max(
    ...points.flatMap((pt) => [
      pt.documents_uploaded,
      pt.evidence_reported,
      pt.findings_flagged,
      pt.human_reviews_completed,
    ]),
    1,
  );
  const svgWidth = Math.max(480, points.length * 92);
  const chartHeight = 160;
  const baseY = 180;

  return (
    <div className="space-y-3" data-testid="reporting-trends-chart">
      <div className="flex flex-wrap gap-4 text-xs text-[#517166]">
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-sm bg-[#12372a]" />
          Documents
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-sm bg-[#0f766e]" />
          Evidence
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-sm bg-[#b45309]" />
          Findings flagged
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-sm bg-[#2b6cb0]" />
          Reviews completed
        </span>
      </div>
      <div className="overflow-x-auto">
        <svg
          viewBox={`0 0 ${svgWidth} 215`}
          className="h-56 w-full min-w-[440px]"
          role="img"
          aria-label="Time-series chart of documents, evidence, findings, and reviews"
        >
          {[0.25, 0.5, 0.75, 1].map((step) => {
            const y = baseY - step * chartHeight;
            return (
              <line
                key={step}
                x1={32}
                y1={y}
                x2={svgWidth - 16}
                y2={y}
                stroke="#e2ece8"
                strokeDasharray="3 3"
              />
            );
          })}
          <line
            x1={32}
            y1={baseY}
            x2={svgWidth - 16}
            y2={baseY}
            stroke="#b8cbc5"
          />
          {points.map((pt, idx) => {
            const groupX = 48 + idx * 88;
            const bars = [
              { val: pt.documents_uploaded, color: "#12372a", label: "Docs" },
              { val: pt.evidence_reported, color: "#0f766e", label: "Evidence" },
              { val: pt.findings_flagged, color: "#b45309", label: "Findings" },
              {
                val: pt.human_reviews_completed,
                color: "#2b6cb0",
                label: "Reviews",
              },
            ];
            return (
              <g key={pt.period}>
                {bars.map((bar, bIdx) => {
                  const h = (bar.val / maxVal) * chartHeight;
                  const x = groupX + bIdx * 15;
                  const y = baseY - h;
                  return (
                    <rect
                      key={bar.label}
                      x={x}
                      y={y}
                      width={12}
                      height={Math.max(h, bar.val > 0 ? 3 : 0)}
                      rx={2}
                      fill={bar.color}
                    >
                      <title>
                        {`${pt.period} ${bar.label}: ${bar.val}`}
                      </title>
                    </rect>
                  );
                })}
                <text
                  x={groupX + 27}
                  y={202}
                  textAnchor="middle"
                  fontSize="11"
                  fill="#517166"
                >
                  {pt.period}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

const TIER_LABELS: Record<string, string> = {
  activity_reported: "Self-reported activity",
  evidence_submitted: "Submitted monitoring evidence",
  outcome_verified: "Outcome-verified impact",
};

export function EvidenceTierFunnel({
  tiers,
}: {
  tiers: EvidenceTierAnalyticsRow[];
}) {
  const totalEvidence = tiers.reduce((sum, item) => sum + item.total, 0);

  if (totalEvidence === 0) {
    return (
      <div className="rounded-lg border border-dashed border-[#cbdad5] bg-[#f7faf8] p-6 text-center text-sm text-[#517166]">
        No evidence items recorded yet for the active filters.
      </div>
    );
  }

  return (
    <div className="space-y-3" data-testid="evidence-tier-funnel">
      {tiers.map((row) => {
        const sharePct =
          totalEvidence > 0 ? ((row.total / totalEvidence) * 100).toFixed(0) : "0";
        return (
          <div
            key={row.tier}
            className="rounded-lg border border-[#e2ece8] bg-[#f9fbfa] p-3"
          >
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-[#12372a]">
                {TIER_LABELS[row.tier] ?? row.tier}
              </span>
              <span className="text-[#517166]">
                {row.total} items ({sharePct}%)
              </span>
            </div>
            <div className="mt-2 grid grid-cols-3 gap-2 text-center text-xs">
              <div className="rounded bg-[#e6f4f1] px-2 py-1 text-[#0f766e]">
                <span className="block font-semibold">{row.approved}</span>
                <span>Approved</span>
              </div>
              <div className="rounded bg-[#edf2f7] px-2 py-1 text-[#1d4f91]">
                <span className="block font-semibold">{row.pending_review}</span>
                <span>Pending review</span>
              </div>
              <div className="rounded bg-[#fff4ef] px-2 py-1 text-[#9a3f28]">
                <span className="block font-semibold">
                  {row.rejected_or_correction}
                </span>
                <span>Rejected / edit</span>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
