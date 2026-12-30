"use client";

import { useCallback, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  createAmendment,
  fetchProjectAmendments,
  fetchProjectCommitments,
  fetchProjectFindings,
  reviewAmendment,
  reviewFinding,
} from "@/lib/api";
import type {
  AccountabilityFinding,
  CommitmentAmendment,
  ReviewDecision,
} from "@/types/accountability";
import type { Commitment } from "@/types/commitment";

type Props = {
  projectId: string;
  refreshToken?: number;
  onUpdated?: () => void;
};

function discrepancyTone(status: string): "teal" | "green" | "neutral" {
  if (status === "confirmed_discrepancy") return "teal";
  if (status === "potential_discrepancy") return "green";
  return "neutral";
}

function formatLabel(val: string): string {
  return val.replaceAll("_", " ");
}

export function DriftFindingsPanel({
  projectId,
  refreshToken = 0,
  onUpdated,
}: Props) {
  const [findings, setFindings] = useState<AccountabilityFinding[]>([]);
  const [amendments, setAmendments] = useState<CommitmentAmendment[]>([]);
  const [approvedCommitments, setApprovedCommitments] = useState<Commitment[]>(
    [],
  );

  const [typeFilter, setTypeFilter] = useState("");
  const [discFilter, setDiscFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [findingNotes, setFindingNotes] = useState<Record<string, string>>({});
  const [actingId, setActingId] = useState<string | null>(null);

  // Proposed amendment form
  const [amCommitmentId, setAmCommitmentId] = useState("");
  const [amTitle, setAmTitle] = useState("");
  const [amSummary, setAmSummary] = useState("");
  const [amTarget, setAmTarget] = useState("");
  const [amUnit, setAmUnit] = useState("");
  const [amDeadline, setAmDeadline] = useState("");
  const [amAuthRef, setAmAuthRef] = useState("");
  const [savingAmendment, setSavingAmendment] = useState(false);

  const reloadData = useCallback(async () => {
    try {
      const [fList, aList, cList] = await Promise.all([
        fetchProjectFindings(projectId, {
          finding_type: typeFilter || undefined,
          discrepancy_status: discFilter || undefined,
        }),
        fetchProjectAmendments(projectId),
        fetchProjectCommitments(projectId, { review_status: "approved" }),
      ]);
      setFindings(fList);
      setAmendments(aList);
      setApprovedCommitments(cList);
      setAmCommitmentId((curr) => curr || cList[0]?.id || "");
      setError(null);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to load promise drift findings.",
      );
    } finally {
      setLoading(false);
    }
  }, [projectId, typeFilter, discFilter]);

  useEffect(() => {
    let active = true;
    Promise.all([
      fetchProjectFindings(projectId, {
        finding_type: typeFilter || undefined,
        discrepancy_status: discFilter || undefined,
      }),
      fetchProjectAmendments(projectId),
      fetchProjectCommitments(projectId, { review_status: "approved" }),
    ])
      .then(([fList, aList, cList]) => {
        if (!active) return;
        setFindings(fList);
        setAmendments(aList);
        setApprovedCommitments(cList);
        setAmCommitmentId((curr) => curr || cList[0]?.id || "");
        setError(null);
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Unable to load promise drift findings.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId, typeFilter, discFilter, refreshToken]);

  async function handleFindingDecision(
    findingId: string,
    decision: ReviewDecision,
  ) {
    setActingId(findingId);
    setError(null);
    setSuccess(null);
    try {
      await reviewFinding(findingId, {
        decision,
        comments: findingNotes[findingId] || null,
      });
      setSuccess(`Finding review recorded (${formatLabel(decision)}).`);
      await reloadData();
      onUpdated?.();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to submit finding verification.",
      );
    } finally {
      setActingId(null);
    }
  }

  async function handleAmendmentDecision(
    amendmentId: string,
    decision: ReviewDecision,
    authorize: boolean,
  ) {
    setActingId(amendmentId);
    setError(null);
    setSuccess(null);
    try {
      await reviewAmendment(amendmentId, {
        decision,
        is_authorized: authorize,
      });
      setSuccess(
        authorize && decision === "approved"
          ? "Amendment verified and formally authorized. Reassess project to update benchmarks."
          : `Amendment marked as ${formatLabel(decision)}.`,
      );
      await reloadData();
      onUpdated?.();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to review amendment proposal.",
      );
    } finally {
      setActingId(null);
    }
  }

  async function handleCreateAmendment(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!amCommitmentId || !amTitle.trim() || !amSummary.trim()) return;
    setSavingAmendment(true);
    setError(null);
    setSuccess(null);
    try {
      await createAmendment(amCommitmentId, {
        amendment_title: amTitle.trim(),
        amendment_summary: amSummary.trim(),
        new_target_quantity: amTarget !== "" ? Number(amTarget) : null,
        new_unit: amUnit.trim() || null,
        new_deadline: amDeadline || null,
        authorization_reference: amAuthRef.trim() || null,
      });
      setAmTitle("");
      setAmSummary("");
      setAmTarget("");
      setAmUnit("");
      setAmDeadline("");
      setAmAuthRef("");
      setSuccess(
        "Amendment proposal recorded as pending review (unverified proposals do not alter original targets).",
      );
      await reloadData();
      onUpdated?.();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to record amendment proposal.",
      );
    } finally {
      setSavingAmendment(false);
    }
  }

  return (
    <div className="space-y-5">
      <Card>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="text-lg font-semibold text-[#12372a]">
              Promise drift detection & discrepancy verification
            </h2>
            <p className="mt-1 text-sm text-[#517166]">
              Deterministic comparisons identify potential deadlines missed,
              quantity shortfalls, missing periodic reports, contradictions, and
              amendments. Findings remain potential until confirmed by a human
              reviewer.
            </p>
          </div>
          <Button
            type="button"
            variant="secondary"
            onClick={() => {
              setLoading(true);
              setTypeFilter("");
              setDiscFilter("");
            }}
          >
            Reset filters
          </Button>
        </div>

        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <select
            aria-label="Filter findings by type"
            value={typeFilter}
            onChange={(e) => {
              setLoading(true);
              setTypeFilter(e.target.value);
            }}
            className="min-h-10 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          >
            <option value="">All finding types</option>
            <option value="missed_deadline">Missed deadline</option>
            <option value="delayed_implementation">Delayed implementation</option>
            <option value="missing_periodic_report">
              Missing periodic report
            </option>
            <option value="quantity_shortfall">Quantity shortfall</option>
            <option value="contradictory_evidence">
              Contradictory evidence
            </option>
            <option value="incomplete_evidence">Incomplete evidence</option>
            <option value="unauthorized_amendment">
              Unauthorized amendment
            </option>
            <option value="amendment_variance">Amendment variance</option>
          </select>

          <select
            aria-label="Filter findings by discrepancy state"
            value={discFilter}
            onChange={(e) => {
              setLoading(true);
              setDiscFilter(e.target.value);
            }}
            className="min-h-10 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          >
            <option value="">All discrepancy states</option>
            <option value="potential_discrepancy">
              Potential discrepancy (needs review)
            </option>
            <option value="confirmed_discrepancy">
              Discrepancy confirmed by human
            </option>
            <option value="no_discrepancy">No discrepancy / informational</option>
            <option value="dismissed">Dismissed</option>
          </select>
        </div>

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

        {loading && (
          <p className="mt-4 text-sm text-[#517166]">Loading findings…</p>
        )}

        {!loading && findings.length === 0 && (
          <p className="mt-4 rounded-lg border border-dashed border-[#b8cbc5] p-5 text-center text-sm text-[#517166]">
            No drift findings recorded for current filters.
          </p>
        )}

        {!loading && findings.length > 0 && (
          <div className="mt-5 space-y-4">
            {findings.map((f) => (
              <div
                key={f.id}
                className="rounded-xl border border-[#d8e3df] bg-[#f7faf8] p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={discrepancyTone(f.discrepancy_status)}>
                      {formatLabel(f.discrepancy_status)}
                    </Badge>
                    <Badge tone="neutral">{formatLabel(f.finding_type)}</Badge>
                    <Badge tone="neutral">
                      Review: {formatLabel(f.review_status)}
                    </Badge>
                  </div>
                  {f.confidence !== null && (
                    <span className="text-xs text-[#517166]">
                      {Math.round(Number(f.confidence) * 100)}% det. confidence
                    </span>
                  )}
                </div>

                <p className="mt-3 text-sm font-semibold text-[#12372a]">
                  {f.difference}
                </p>
                <p className="mt-1 text-xs leading-5 text-[#517166]">
                  {f.explanation}
                </p>

                <div className="mt-3 grid gap-3 lg:grid-cols-2">
                  <div className="rounded-lg bg-white p-3 text-xs">
                    <p className="font-semibold text-[#517166]">
                      Original promise benchmark
                    </p>
                    <p className="mt-1 text-[#12372a]">{f.original_statement}</p>
                    {(f.expected_value !== null || f.expected_deadline) && (
                      <p className="mt-1 text-[#517166]">
                        Expected:{" "}
                        {f.expected_value !== null
                          ? `${f.expected_value} ${f.expected_unit ?? ""}`.trim()
                          : "—"}{" "}
                        · Deadline: {f.expected_deadline ?? "—"}
                      </p>
                    )}
                  </div>
                  <div className="rounded-lg bg-white p-3 text-xs">
                    <p className="font-semibold text-[#517166]">
                      Reported progress / variance
                    </p>
                    <p className="mt-1 text-[#12372a]">{f.later_statement}</p>
                    {(f.reported_value !== null || f.reported_date) && (
                      <p className="mt-1 text-[#517166]">
                        Reported:{" "}
                        {f.reported_value !== null
                          ? `${f.reported_value} ${f.reported_unit ?? ""}`.trim()
                          : "—"}{" "}
                        · Date: {f.reported_date ?? "—"}
                      </p>
                    )}
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[#d8e3df] pt-3">
                  <input
                    aria-label={`Finding verification note for ${f.id}`}
                    placeholder="Verification rationale or follow-up comment..."
                    value={findingNotes[f.id] ?? ""}
                    onChange={(e) =>
                      setFindingNotes((prev) => ({
                        ...prev,
                        [f.id]: e.target.value,
                      }))
                    }
                    className="min-h-9 flex-1 rounded-lg border border-[#b8cbc5] bg-white px-3 text-xs"
                  />
                  <Button
                    type="button"
                    disabled={actingId === f.id}
                    onClick={() => handleFindingDecision(f.id, "approved")}
                  >
                    Confirm finding
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={actingId === f.id}
                    onClick={() =>
                      handleFindingDecision(f.id, "needs_correction")
                    }
                  >
                    Needs correction
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={actingId === f.id}
                    onClick={() => handleFindingDecision(f.id, "rejected")}
                  >
                    Dismiss
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card>
        <h3 className="text-base font-semibold text-[#12372a]">
          Commitment amendments ({amendments.length})
        </h3>
        <p className="mt-1 text-xs text-[#517166]">
          Original commitments remain immutable. Only amendments explicitly
          approved and marked authorized adjust downstream targets or deadlines.
        </p>

        {amendments.length > 0 && (
          <div className="mt-4 space-y-3">
            {amendments.map((am) => (
              <div
                key={am.id}
                className="rounded-lg border border-[#d8e3df] bg-[#f7faf8] p-3 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={am.is_authorized ? "teal" : "neutral"}>
                      {am.is_authorized
                        ? "Formally authorized"
                        : "Not authorized"}
                    </Badge>
                    <Badge tone="green">{formatLabel(am.review_status)}</Badge>
                    <span className="font-semibold text-[#12372a]">
                      {am.amendment_title}
                    </span>
                  </div>
                  {am.authorization_reference && (
                    <span className="text-[#517166]">
                      Ref: {am.authorization_reference}
                    </span>
                  )}
                </div>
                <p className="mt-1 text-[#12372a]">{am.amendment_summary}</p>
                <p className="mt-1 text-[#517166]">
                  Proposed:{" "}
                  {am.new_target_quantity
                    ? `${am.new_target_quantity} ${am.new_unit ?? ""}`.trim()
                    : "Target unchanged"}{" "}
                  · Deadline: {am.new_deadline ?? "Unchanged"}
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <Button
                    type="button"
                    disabled={actingId === am.id}
                    onClick={() =>
                      handleAmendmentDecision(am.id, "approved", true)
                    }
                  >
                    Approve & authorize
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={actingId === am.id}
                    onClick={() =>
                      handleAmendmentDecision(am.id, "rejected", false)
                    }
                  >
                    Reject amendment
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}

        {approvedCommitments.length > 0 && (
          <form
            onSubmit={handleCreateAmendment}
            className="mt-4 space-y-3 rounded-lg border border-[#d8e3df] bg-[#f7faf8] p-4 text-xs"
          >
            <p className="font-semibold text-[#12372a]">
              Record proposed commitment amendment
            </p>
            <select
              aria-label="Commitment to amend"
              value={amCommitmentId}
              onChange={(e) => setAmCommitmentId(e.target.value)}
              className="min-h-9 w-full rounded-lg border border-[#b8cbc5] bg-white px-3"
            >
              {approvedCommitments.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.statement.slice(0, 90)}
                </option>
              ))}
            </select>
            <div className="grid gap-2 sm:grid-cols-2">
              <input
                aria-label="Amendment title"
                placeholder="Amendment title (e.g. EC Addendum 2)"
                value={amTitle}
                onChange={(e) => setAmTitle(e.target.value)}
                required
                className="min-h-9 rounded-lg border border-[#b8cbc5] bg-white px-3"
              />
              <input
                aria-label="Authorization reference"
                placeholder="Approval ref (if formally issued)"
                value={amAuthRef}
                onChange={(e) => setAmAuthRef(e.target.value)}
                className="min-h-9 rounded-lg border border-[#b8cbc5] bg-white px-3"
              />
              <input
                aria-label="New target quantity"
                type="number"
                step="any"
                placeholder="Revised target quantity (optional)"
                value={amTarget}
                onChange={(e) => setAmTarget(e.target.value)}
                className="min-h-9 rounded-lg border border-[#b8cbc5] bg-white px-3"
              />
              <input
                aria-label="New target unit"
                placeholder="Unit (optional)"
                value={amUnit}
                onChange={(e) => setAmUnit(e.target.value)}
                className="min-h-9 rounded-lg border border-[#b8cbc5] bg-white px-3"
              />
              <input
                aria-label="New deadline"
                type="date"
                value={amDeadline}
                onChange={(e) => setAmDeadline(e.target.value)}
                className="min-h-9 rounded-lg border border-[#b8cbc5] bg-white px-3"
              />
            </div>
            <textarea
              aria-label="Amendment summary"
              placeholder="Describe the proposed or authorized modification..."
              value={amSummary}
              onChange={(e) => setAmSummary(e.target.value)}
              required
              rows={2}
              className="w-full rounded-lg border border-[#b8cbc5] bg-white p-2"
            />
            <Button type="submit" disabled={savingAmendment}>
              {savingAmendment ? "Saving…" : "Record amendment proposal"}
            </Button>
          </form>
        )}
      </Card>
    </div>
  );
}
