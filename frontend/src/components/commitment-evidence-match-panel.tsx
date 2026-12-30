"use client";

import { useCallback, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  createManualMatch,
  fetchAccountabilityRun,
  fetchAccountabilityRuns,
  fetchProjectCommitments,
  fetchProjectEvidence,
  fetchProjectMatches,
  fetchUnmatchedCommitments,
  reviewMatch,
  startAccountabilityAnalysis,
} from "@/lib/api";
import type {
  AccountabilityAnalysisRun,
  CommitmentEvidenceMatch,
  MatchStatus,
  ReviewDecision,
} from "@/types/accountability";
import type { Commitment } from "@/types/commitment";
import type { EvidenceItem } from "@/types/evidence";

type Props = {
  projectId: string;
  refreshToken?: number;
  reassessmentNeeded?: boolean;
  reassessmentReason?: string | null;
  onUpdated?: () => void;
};

function matchTone(status: string): "teal" | "green" | "neutral" {
  if (status === "supports") return "teal";
  if (status === "partial_support") return "green";
  return "neutral";
}

function reviewTone(status: string): "teal" | "green" | "neutral" {
  if (status === "approved") return "teal";
  if (status === "pending_review") return "green";
  return "neutral";
}

function formatLabel(val: string): string {
  return val.replaceAll("_", " ");
}

export function CommitmentEvidenceMatchPanel({
  projectId,
  refreshToken = 0,
  reassessmentNeeded = false,
  reassessmentReason = null,
  onUpdated,
}: Props) {
  const [runs, setRuns] = useState<AccountabilityAnalysisRun[]>([]);
  const [matches, setMatches] = useState<CommitmentEvidenceMatch[]>([]);
  const [unmatched, setUnmatched] = useState<Commitment[]>([]);
  const [approvedCommitments, setApprovedCommitments] = useState<Commitment[]>(
    [],
  );
  const [activeEvidence, setActiveEvidence] = useState<EvidenceItem[]>([]);

  const [statusFilter, setStatusFilter] = useState("");
  const [reviewFilter, setReviewFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [reviewComments, setReviewComments] = useState<Record<string, string>>(
    {},
  );
  const [reviewingId, setReviewingId] = useState<string | null>(null);

  // Manual M:N match form
  const [manualCommitmentId, setManualCommitmentId] = useState("");
  const [manualEvidenceId, setManualEvidenceId] = useState("");
  const [manualStatus, setManualStatus] = useState<MatchStatus>("supports");
  const [manualExplanation, setManualExplanation] = useState("");
  const [savingManual, setSavingManual] = useState(false);

  const reloadAll = useCallback(
    async (mFilter = statusFilter, rFilter = reviewFilter) => {
      try {
        const [runList, matchList, unmatchedList, commList, evList] =
          await Promise.all([
            fetchAccountabilityRuns(projectId),
            fetchProjectMatches(projectId, {
              match_status: mFilter || undefined,
              review_status: rFilter || undefined,
            }),
            fetchUnmatchedCommitments(projectId),
            fetchProjectCommitments(projectId, { review_status: "approved" }),
            fetchProjectEvidence(projectId),
          ]);
        setRuns(runList);
        setMatches(matchList);
        setUnmatched(unmatchedList);
        setApprovedCommitments(commList);
        setActiveEvidence(evList.filter((e) => e.review_status !== "rejected"));
        setManualCommitmentId((curr) => curr || commList[0]?.id || "");
        setManualEvidenceId((curr) => curr || evList[0]?.id || "");
        setError(null);
      } catch (cause) {
        setError(
          cause instanceof Error
            ? cause.message
            : "Unable to load commitment-evidence matching data.",
        );
      } finally {
        setLoading(false);
      }
    },
    [projectId, statusFilter, reviewFilter],
  );

  useEffect(() => {
    let active = true;
    Promise.all([
      fetchAccountabilityRuns(projectId),
      fetchProjectMatches(projectId, {
        match_status: statusFilter || undefined,
        review_status: reviewFilter || undefined,
      }),
      fetchUnmatchedCommitments(projectId),
      fetchProjectCommitments(projectId, { review_status: "approved" }),
      fetchProjectEvidence(projectId),
    ])
      .then(([runList, matchList, unmatchedList, commList, evList]) => {
        if (!active) return;
        setRuns(runList);
        setMatches(matchList);
        setUnmatched(unmatchedList);
        setApprovedCommitments(commList);
        setActiveEvidence(evList.filter((e) => e.review_status !== "rejected"));
        setManualCommitmentId((curr) => curr || commList[0]?.id || "");
        setManualEvidenceId((curr) => curr || evList[0]?.id || "");
        setError(null);
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Unable to load commitment-evidence matching data.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId, statusFilter, reviewFilter, refreshToken]);

  const activeProcessingRun = runs.find((r) => r.status === "processing");

  useEffect(() => {
    if (!activeProcessingRun) return;
    let active = true;
    const timer = setInterval(() => {
      fetchAccountabilityRun(projectId, activeProcessingRun.id)
        .then((updatedRun) => {
          if (!active) return;
          setRuns((prev) =>
            prev.map((r) => (r.id === updatedRun.id ? updatedRun : r)),
          );
          if (updatedRun.status !== "processing") {
            if (updatedRun.status === "failed") {
              setError(updatedRun.error ?? "Accountability analysis failed.");
              setSuccess(null);
            } else {
              setSuccess(
                `Analysis ${formatLabel(updatedRun.status)}: ${updatedRun.matches_created} match(es) & ${updatedRun.findings_created} finding(s) evaluated.`,
              );
              setError(null);
            }
            reloadAll();
            onUpdated?.();
          }
        })
        .catch(() => {
          // Continue polling quietly on transient poll hiccup
        });
    }, 1500);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [projectId, activeProcessingRun, reloadAll, onUpdated]);

  const latestRun = runs[0];
  const isProcessing = latestRun?.status === "processing";

  async function triggerAnalysis(reassess: boolean) {
    setStarting(true);
    setError(null);
    setSuccess(null);
    try {
      const run = await startAccountabilityAnalysis(projectId, {
        reassess,
        reassessment_reason: reassess
          ? reassessmentReason ?? "Manual reassessment triggered by reviewer."
          : undefined,
      });
      setRuns((prev) => [run, ...prev.filter((r) => r.id !== run.id)]);
      if (run.status === "processing") {
        setSuccess(
          reassess
            ? "Reassessment started (preserving prior human decisions)."
            : "Commitment-evidence matching and promise drift analysis started.",
        );
      } else {
        await reloadAll();
        onUpdated?.();
      }
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to start accountability analysis.",
      );
      await reloadAll();
    } finally {
      setStarting(false);
    }
  }

  async function handleReviewMatch(
    matchId: string,
    decision: ReviewDecision,
    overrideStatus?: MatchStatus,
  ) {
    setReviewingId(matchId);
    setError(null);
    setSuccess(null);
    try {
      await reviewMatch(matchId, {
        decision,
        match_status: overrideStatus,
        comments: reviewComments[matchId] || null,
      });
      setSuccess(`Match marked as ${formatLabel(decision)}.`);
      await reloadAll();
      onUpdated?.();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to submit match review.",
      );
    } finally {
      setReviewingId(null);
    }
  }

  async function handleManualLink(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!manualCommitmentId || !manualEvidenceId) return;
    setSavingManual(true);
    setError(null);
    setSuccess(null);
    try {
      await createManualMatch(manualCommitmentId, {
        evidence_id: manualEvidenceId,
        match_status: manualStatus,
        explanation: manualExplanation || null,
      });
      setManualExplanation("");
      setSuccess("Manual commitment-evidence match linked and verified.");
      await reloadAll();
      onUpdated?.();
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Unable to link evidence.",
      );
    } finally {
      setSavingManual(false);
    }
  }

  return (
    <Card>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-[#12372a]">
            Commitment-to-evidence matching
          </h2>
          <p className="mt-1 text-sm text-[#517166]">
            Link approved environmental commitments against extracted evidence
            with explainable dimension alignment and human verification.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            disabled={starting || isProcessing || approvedCommitments.length === 0}
            onClick={() => triggerAnalysis(false)}
          >
            {starting || isProcessing
              ? "Analyzing…"
              : latestRun?.status === "failed"
                ? "Retry matching & drift"
                : "Run matching & drift analysis"}
          </Button>
          {(reassessmentNeeded || runs.some((r) => r.status === "completed")) && (
            <Button
              type="button"
              variant="secondary"
              disabled={starting || isProcessing || approvedCommitments.length === 0}
              onClick={() => triggerAnalysis(true)}
            >
              Reassess with new evidence
            </Button>
          )}
        </div>
      </div>

      {reassessmentNeeded && (
        <div className="mt-4 rounded-lg border border-[#b8e2d8] bg-[#eef9f6] p-3 text-sm text-[#0f766e]">
          <strong>Reassessment recommended:</strong>{" "}
          {reassessmentReason ??
            "New evidence or approved commitment changes detected since the last analysis."}
        </div>
      )}

      {approvedCommitments.length === 0 && !loading && (
        <p className="mt-4 rounded-lg border border-dashed border-[#b8cbc5] p-4 text-sm text-[#517166]">
          Approve at least one extracted commitment above before matching against
          evidence.
        </p>
      )}

      {error && (
        <p className="mt-4 rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-3 text-sm text-[#7a3926]">
          {error}
        </p>
      )}
      {success && (
        <p className="mt-4 rounded-lg border border-[#b8e2d8] bg-[#eef9f6] p-3 text-sm text-[#0f766e]">
          {success}
        </p>
      )}

      {latestRun?.status === "processing" && (
        <div className="mt-4 rounded-lg border border-[#b8cbc5] bg-[#f4f8f6] p-3 text-xs text-[#12372a]">
          Running {latestRun.trigger_type} accountability analysis via{" "}
          <strong>{latestRun.model_name}</strong>…
        </div>
      )}

      <div className="mt-5 grid gap-3 sm:grid-cols-2">
        <select
          aria-label="Filter matches by relationship status"
          value={statusFilter}
          onChange={(e) => {
            setLoading(true);
            setStatusFilter(e.target.value);
          }}
          className="min-h-10 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
        >
          <option value="">All match classifications</option>
          <option value="supports">Supports</option>
          <option value="partial_support">Partial support</option>
          <option value="contradicts">Contradicts</option>
          <option value="insufficient_evidence">Insufficient evidence</option>
          <option value="unrelated">Unrelated</option>
        </select>

        <select
          aria-label="Filter matches by review status"
          value={reviewFilter}
          onChange={(e) => {
            setLoading(true);
            setReviewFilter(e.target.value);
          }}
          className="min-h-10 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
        >
          <option value="">All match review statuses</option>
          <option value="pending_review">Pending review</option>
          <option value="approved">Approved</option>
          <option value="needs_correction">Needs correction</option>
          <option value="rejected">Rejected</option>
        </select>
      </div>

      {loading && (
        <p className="mt-4 text-sm text-[#517166]">Loading matches…</p>
      )}

      {!loading && matches.length === 0 && (
        <p className="mt-4 rounded-lg border border-dashed border-[#b8cbc5] p-5 text-center text-sm text-[#517166]">
          No commitment-to-evidence matches recorded yet. Run analysis or add a
          manual link below.
        </p>
      )}

      {!loading && matches.length > 0 && (
        <div className="mt-5 space-y-4">
          {matches.map((m) => (
            <div
              key={m.id}
              className="rounded-xl border border-[#d8e3df] bg-[#f7faf8] p-4"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={matchTone(m.match_status)}>
                    {formatLabel(m.match_status)}
                  </Badge>
                  <Badge tone={reviewTone(m.review_status)}>
                    {formatLabel(m.review_status)}
                  </Badge>
                  <Badge tone="neutral">{formatLabel(m.created_by_mode)}</Badge>
                </div>
                {m.match_score !== null && (
                  <span className="text-xs font-medium text-[#517166]">
                    Deterministic alignment:{" "}
                    {Math.round(Number(m.match_score) * 100)}%
                  </span>
                )}
              </div>

              <div className="mt-3 grid gap-3 lg:grid-cols-2">
                <div className="rounded-lg bg-white p-3 text-xs">
                  <p className="font-semibold uppercase tracking-wide text-[#517166]">
                    Approved commitment
                  </p>
                  <p className="mt-1 font-medium text-[#12372a]">
                    {m.commitment_statement ?? m.commitment_id}
                  </p>
                  {(m.commitment_target_quantity || m.commitment_deadline) && (
                    <p className="mt-1 text-[#517166]">
                      Target:{" "}
                      {m.commitment_target_quantity
                        ? `${m.commitment_target_quantity} ${m.commitment_unit ?? ""}`.trim()
                        : "n/a"}{" "}
                      · Deadline: {m.commitment_deadline ?? "Unspecified"}
                    </p>
                  )}
                </div>

                <div className="rounded-lg bg-white p-3 text-xs">
                  <p className="font-semibold uppercase tracking-wide text-[#517166]">
                    Linked evidence ({formatLabel(m.evidence_tier ?? "evidence")})
                  </p>
                  <p className="mt-1 font-medium text-[#12372a]">
                    {m.evidence_title ?? m.evidence_id}
                  </p>
                  <p className="mt-1 text-[#517166]">
                    Reported:{" "}
                    {m.evidence_measured_value !== null
                      ? `${m.evidence_measured_value} ${m.evidence_unit ?? ""}`.trim()
                      : "No quantitative metric"}{" "}
                    · Date: {m.evidence_date ?? "Unspecified"} ·{" "}
                    {m.evidence_document_filename ?? "Document"} (
                    {m.evidence_source_section_ref ?? "section n/a"})
                  </p>
                </div>
              </div>

              {m.explanation && (
                <p className="mt-3 text-xs leading-5 text-[#12372a]">
                  <strong>Rationale:</strong> {m.explanation}
                </p>
              )}

              {m.mismatch_reasons.length > 0 && (
                <p className="mt-2 text-xs text-[#9a3f28]">
                  <strong>Gaps / caveats:</strong>{" "}
                  {m.mismatch_reasons.map(formatLabel).join(" · ")}
                </p>
              )}

              <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[#d8e3df] pt-3">
                <input
                  aria-label={`Match review note for ${m.id}`}
                  placeholder="Reviewer comment (optional)"
                  value={reviewComments[m.id] ?? ""}
                  onChange={(e) =>
                    setReviewComments((prev) => ({
                      ...prev,
                      [m.id]: e.target.value,
                    }))
                  }
                  className="min-h-9 flex-1 rounded-lg border border-[#b8cbc5] bg-white px-3 text-xs"
                />
                <Button
                  type="button"
                  disabled={reviewingId === m.id}
                  onClick={() => handleReviewMatch(m.id, "approved")}
                >
                  Approve match
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  disabled={reviewingId === m.id}
                  onClick={() => handleReviewMatch(m.id, "needs_correction")}
                >
                  Needs correction
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  disabled={reviewingId === m.id}
                  onClick={() => handleReviewMatch(m.id, "rejected")}
                >
                  Reject match
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}

      {unmatched.length > 0 && (
        <div className="mt-6 rounded-xl border border-[#e7c5b8] bg-[#fffaf8] p-4">
          <h3 className="text-sm font-semibold text-[#12372a]">
            Commitments awaiting evidence ({unmatched.length})
          </h3>
          <p className="mt-1 text-xs text-[#517166]">
            Absence of submitted evidence does not establish non-execution; human
            verification or report upload is still pending.
          </p>
          <ul className="mt-2 space-y-1 text-xs text-[#12372a]">
            {unmatched.map((c) => (
              <li key={c.id} className="rounded bg-white px-3 py-2">
                {c.statement}{" "}
                {c.original_deadline ? `(Due ${c.original_deadline})` : ""}
              </li>
            ))}
          </ul>
        </div>
      )}

      {approvedCommitments.length > 0 && activeEvidence.length > 0 && (
        <form
          onSubmit={handleManualLink}
          className="mt-6 space-y-3 rounded-xl border border-[#d8e3df] bg-[#f7faf8] p-4"
        >
          <h3 className="text-sm font-semibold text-[#12372a]">
            Manual commitment-to-evidence link
          </h3>
          <div className="grid gap-3 sm:grid-cols-3">
            <select
              aria-label="Commitment for manual link"
              value={manualCommitmentId}
              onChange={(e) => setManualCommitmentId(e.target.value)}
              className="min-h-10 rounded-lg border border-[#b8cbc5] bg-white px-3 text-xs"
            >
              {approvedCommitments.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.statement.slice(0, 80)}
                </option>
              ))}
            </select>

            <select
              aria-label="Evidence for manual link"
              value={manualEvidenceId}
              onChange={(e) => setManualEvidenceId(e.target.value)}
              className="min-h-10 rounded-lg border border-[#b8cbc5] bg-white px-3 text-xs"
            >
              {activeEvidence.map((ev) => (
                <option key={ev.id} value={ev.id}>
                  {ev.title} ({ev.evidence_tier})
                </option>
              ))}
            </select>

            <select
              aria-label="Manual link classification"
              value={manualStatus}
              onChange={(e) => setManualStatus(e.target.value as MatchStatus)}
              className="min-h-10 rounded-lg border border-[#b8cbc5] bg-white px-3 text-xs"
            >
              <option value="supports">Supports</option>
              <option value="partial_support">Partial support</option>
              <option value="contradicts">Contradicts</option>
              <option value="insufficient_evidence">
                Insufficient evidence
              </option>
            </select>
          </div>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              aria-label="Manual match rationale"
              placeholder="Explain why this evidence item relates to the commitment..."
              value={manualExplanation}
              onChange={(e) => setManualExplanation(e.target.value)}
              className="min-h-10 flex-1 rounded-lg border border-[#b8cbc5] bg-white px-3 text-xs"
            />
            <Button type="submit" disabled={savingManual}>
              {savingManual ? "Linking…" : "Link evidence manually"}
            </Button>
          </div>
        </form>
      )}
    </Card>
  );
}
