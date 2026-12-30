"use client";

import { useCallback, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  fetchCommitmentDetail,
  fetchProjectCommitments,
  reviewCommitment,
  updateCommitment,
} from "@/lib/api";
import type {
  Commitment,
  CommitmentDetail,
  CommitmentFilterParams,
  CommitmentReviewStatus,
  CommitmentType,
  CommitmentUpdatePayload,
} from "@/types/commitment";

type Props = {
  projectId: string;
  refreshToken?: number;
  onReviewUpdated?: () => void;
};

const CATEGORY_OPTIONS = [
  "afforestation_and_greenbelt",
  "water_conservation",
  "air_pollution_control",
  "water_pollution_prevention",
  "waste_management",
  "hazardous_waste_management",
  "biodiversity_and_wildlife",
  "soil_conservation",
  "environmental_monitoring",
  "renewable_energy",
  "noise_pollution_control",
  "community_health_and_safety",
  "rehabilitation_and_resettlement",
  "environmental_compliance_reporting",
  "other_environmental",
];

function statusTone(status: CommitmentReviewStatus): "green" | "teal" | "neutral" {
  if (status === "approved") return "teal";
  if (status === "pending_review") return "green";
  return "neutral";
}

function formatStatusLabel(status: string): string {
  return status.replaceAll("_", " ");
}

export function CommitmentReviewPanel({
  projectId,
  refreshToken = 0,
  onReviewUpdated,
}: Props) {
  const [commitments, setCommitments] = useState<Commitment[]>([]);
  const [filters, setFilters] = useState<CommitmentFilterParams>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  const [selectedDetail, setSelectedDetail] = useState<CommitmentDetail | null>(
    null,
  );
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [activeSourceIndex, setActiveSourceIndex] = useState(0);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editForm, setEditForm] = useState<CommitmentUpdatePayload>({});
  const [savingEdit, setSavingEdit] = useState(false);

  const [reviewComments, setReviewComments] = useState<Record<string, string>>(
    {},
  );
  const [reviewingId, setReviewingId] = useState<string | null>(null);

  const loadList = useCallback(
    async (activeFilters: CommitmentFilterParams) => {
      setLoading(true);
      try {
        const items = await fetchProjectCommitments(projectId, activeFilters);
        setCommitments(items);
        setError(null);
      } catch (cause) {
        setError(
          cause instanceof Error
            ? cause.message
            : "Unable to load extracted commitments.",
        );
      } finally {
        setLoading(false);
      }
    },
    [projectId],
  );

  useEffect(() => {
    let active = true;
    fetchProjectCommitments(projectId, filters)
      .then((items) => {
        if (active) {
          setCommitments(items);
          setError(null);
        }
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Unable to load extracted commitments.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId, filters, refreshToken]);

  async function inspectSource(commitmentId: string) {
    setLoadingDetail(true);
    setError(null);
    setActiveSourceIndex(0);
    try {
      const detail = await fetchCommitmentDetail(commitmentId);
      setSelectedDetail(detail);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to load commitment source details.",
      );
    } finally {
      setLoadingDetail(false);
    }
  }

  function startEdit(item: Commitment) {
    setEditingId(item.id);
    setActionSuccess(null);
    setEditForm({
      statement: item.statement,
      normalized_description: item.normalized_description ?? "",
      commitment_type:
        (item.commitment_type as CommitmentType | null) ?? "explicit",
      category: item.category ?? "other_environmental",
      responsible_entity: item.responsible_entity ?? "",
      responsible_department: item.responsible_department ?? "",
      target_quantity:
        item.target_quantity !== null ? Number(item.target_quantity) : null,
      unit: item.unit ?? "",
      original_deadline: item.original_deadline ?? "",
      deadline_text: item.deadline_text ?? "",
      frequency: item.frequency ?? "",
      location: item.location ?? "",
      reviewer_notes: item.reviewer_notes ?? "",
    });
  }

  async function saveEdit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editingId) return;
    setSavingEdit(true);
    setError(null);
    setActionSuccess(null);
    try {
      const payload: CommitmentUpdatePayload = {
        ...editForm,
        original_deadline: editForm.original_deadline || null,
        deadline_text: editForm.deadline_text || null,
        responsible_entity: editForm.responsible_entity || null,
        responsible_department: editForm.responsible_department || null,
        unit: editForm.unit || null,
        frequency: editForm.frequency || null,
        location: editForm.location || null,
        normalized_description: editForm.normalized_description || null,
        reviewer_notes: editForm.reviewer_notes || null,
      };
      const updated = await updateCommitment(editingId, payload);
      setEditingId(null);
      setActionSuccess(
        "Commitment updated. Original AI extraction remains preserved.",
      );
      if (selectedDetail?.id === updated.id) {
        setSelectedDetail(updated);
      }
      await loadList(filters);
      onReviewUpdated?.();
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Unable to save edits.",
      );
    } finally {
      setSavingEdit(false);
    }
  }

  async function submitReview(
    commitmentId: string,
    decision: "approved" | "rejected" | "needs_correction",
  ) {
    setReviewingId(commitmentId);
    setError(null);
    setActionSuccess(null);
    try {
      const updated = await reviewCommitment(commitmentId, {
        decision,
        comments: reviewComments[commitmentId] || null,
      });
      setActionSuccess(
        `Commitment marked as ${formatStatusLabel(decision)}.`,
      );
      if (selectedDetail?.id === updated.id) {
        setSelectedDetail(updated);
      }
      await loadList(filters);
      onReviewUpdated?.();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to record review decision.",
      );
    } finally {
      setReviewingId(null);
    }
  }

  return (
    <Card>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-[#12372a]">
            Commitment review & verification
          </h2>
          <p className="mt-1 text-sm text-[#517166]">
            Inspect supporting source text, verify extracted attributes, edit
            inaccuracies, and record human review decisions.
          </p>
        </div>
        <Button
          type="button"
          variant="secondary"
          onClick={() => {
            setLoading(true);
            setFilters({});
          }}
        >
          Reset filters
        </Button>
      </div>

      <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <input
          aria-label="Search commitments"
          value={filters.search ?? ""}
          onChange={(event) => {
            setLoading(true);
            setFilters((prev) => ({
              ...prev,
              search: event.target.value || undefined,
            }));
          }}
          placeholder="Search statement, quote, authority..."
          className="min-h-11 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
        />

        <select
          aria-label="Filter by review status"
          value={filters.review_status ?? ""}
          onChange={(event) => {
            setLoading(true);
            setFilters((prev) => ({
              ...prev,
              review_status: event.target.value as CommitmentReviewStatus | "",
            }));
          }}
          className="min-h-11 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
        >
          <option value="">All review statuses</option>
          <option value="pending_review">Pending review</option>
          <option value="approved">Approved</option>
          <option value="needs_correction">Needs correction</option>
          <option value="rejected">Rejected</option>
        </select>

        <select
          aria-label="Filter by category"
          value={filters.category ?? ""}
          onChange={(event) => {
            setLoading(true);
            setFilters((prev) => ({
              ...prev,
              category: event.target.value || undefined,
            }));
          }}
          className="min-h-11 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
        >
          <option value="">All categories</option>
          {CATEGORY_OPTIONS.map((cat) => (
            <option key={cat} value={cat}>
              {cat.replaceAll("_", " ")}
            </option>
          ))}
        </select>

        <input
          aria-label="Filter by responsible authority"
          value={filters.responsible_entity ?? ""}
          onChange={(event) => {
            setLoading(true);
            setFilters((prev) => ({
              ...prev,
              responsible_entity: event.target.value || undefined,
            }));
          }}
          placeholder="Responsible authority..."
          className="min-h-11 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
        />

        <input
          aria-label="Filter by location"
          value={filters.location ?? ""}
          onChange={(event) => {
            setLoading(true);
            setFilters((prev) => ({
              ...prev,
              location: event.target.value || undefined,
            }));
          }}
          placeholder="Location..."
          className="min-h-11 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
        />

        <div className="grid grid-cols-2 gap-2">
          <input
            aria-label="Deadline after"
            type="date"
            value={filters.deadline_after ?? ""}
            onChange={(event) => {
              setLoading(true);
              setFilters((prev) => ({
                ...prev,
                deadline_after: event.target.value || undefined,
              }));
            }}
            className="min-h-11 rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
          />
          <input
            aria-label="Deadline before"
            type="date"
            value={filters.deadline_before ?? ""}
            onChange={(event) => {
              setLoading(true);
              setFilters((prev) => ({
                ...prev,
                deadline_before: event.target.value || undefined,
              }));
            }}
            className="min-h-11 rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
          />
        </div>
      </div>

      {error && (
        <p className="mt-4 rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-3 text-sm text-[#7a3926]">
          {error}
        </p>
      )}
      {actionSuccess && (
        <p className="mt-4 rounded-lg border border-[#b8e2d8] bg-[#eef9f6] p-3 text-sm text-[#0f766e]">
          {actionSuccess}
        </p>
      )}

      <div className="mt-6">
        {loading && (
          <p className="text-sm text-[#517166]">Loading commitments…</p>
        )}

        {!loading && commitments.length === 0 && (
          <div className="rounded-lg border border-dashed border-[#b8cbc5] p-6 text-center text-sm text-[#517166]">
            No commitments match the current filters. Run AI extraction on an
            extracted document or adjust filters.
          </div>
        )}

        {!loading && commitments.length > 0 && (
          <div className="space-y-4">
            {commitments.map((item) => (
              <div
                key={item.id}
                className="rounded-xl border border-[#d8e3df] bg-white p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={statusTone(item.review_status)}>
                      {formatStatusLabel(item.review_status)}
                    </Badge>
                    {item.commitment_type && (
                      <Badge tone="neutral">{item.commitment_type}</Badge>
                    )}
                    {item.category && (
                      <Badge tone="neutral">
                        {item.category.replaceAll("_", " ")}
                      </Badge>
                    )}
                    {item.human_edited && (
                      <Badge tone="green">human edited</Badge>
                    )}
                  </div>
                  <span className="text-xs text-[#517166]">
                    {item.document_filename ?? "Document"} ·{" "}
                    {item.source_section_ref ??
                      (item.source_page ? `page ${item.source_page}` : "source")}{" "}
                    {item.confidence !== null
                      ? `· ${Math.round(Number(item.confidence) * 100)}% confidence`
                      : ""}
                  </span>
                </div>

                <p className="mt-3 text-sm font-semibold text-[#12372a]">
                  {item.statement}
                </p>

                {item.normalized_description &&
                  item.normalized_description !== item.statement && (
                    <p className="mt-1 text-xs text-[#517166]">
                      Normalized: {item.normalized_description}
                    </p>
                  )}

                <dl className="mt-3 grid gap-2 text-xs sm:grid-cols-2 lg:grid-cols-4">
                  <div>
                    <dt className="text-[#517166]">Responsible authority</dt>
                    <dd className="font-medium text-[#12372a]">
                      {item.responsible_entity ?? "Unstated"}
                      {item.responsible_department
                        ? ` (${item.responsible_department})`
                        : ""}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[#517166]">Target</dt>
                    <dd className="font-medium text-[#12372a]">
                      {item.target_quantity !== null
                        ? `${Number(item.target_quantity)} ${item.unit ?? ""}`.trim()
                        : "Unstated"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[#517166]">Location</dt>
                    <dd className="font-medium text-[#12372a]">
                      {item.location ?? "Unstated"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[#517166]">Deadline / Frequency</dt>
                    <dd className="font-medium text-[#12372a]">
                      {item.original_deadline ??
                        item.deadline_text ??
                        "Unstated"}
                      {item.frequency ? ` · ${item.frequency}` : ""}
                    </dd>
                  </div>
                </dl>

                {item.source_quote && (
                  <blockquote className="mt-3 rounded-lg border-l-4 border-[#0f766e] bg-[#f4f8f6] p-3 text-xs text-[#17342b]">
                    <span className="font-semibold text-[#0f766e]">
                      Source quote:{" "}
                    </span>
                    “{item.source_quote}”
                  </blockquote>
                )}

                {item.ambiguous_or_missing.length > 0 && (
                  <p className="mt-2 text-xs text-[#92400e]">
                    Missing / ambiguous:{" "}
                    {item.ambiguous_or_missing.join(", ")}
                  </p>
                )}

                {editingId === item.id ? (
                  <form
                    onSubmit={saveEdit}
                    className="mt-4 space-y-3 rounded-lg border border-[#b8cbc5] bg-[#f7faf8] p-4"
                  >
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-[#12372a]">
                      Edit extracted commitment (AI baseline preserved)
                    </h4>
                    <label className="block text-xs font-medium text-[#12372a]">
                      Statement
                      <textarea
                        required
                        rows={2}
                        value={editForm.statement ?? ""}
                        onChange={(e) =>
                          setEditForm((prev) => ({
                            ...prev,
                            statement: e.target.value,
                          }))
                        }
                        className="mt-1 w-full rounded-lg border border-[#b8cbc5] bg-white p-2 text-sm"
                      />
                    </label>
                    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                      <label className="text-xs font-medium text-[#12372a]">
                        Category
                        <input
                          value={editForm.category ?? ""}
                          onChange={(e) =>
                            setEditForm((prev) => ({
                              ...prev,
                              category: e.target.value,
                            }))
                          }
                          className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
                        />
                      </label>
                      <label className="text-xs font-medium text-[#12372a]">
                        Commitment type
                        <select
                          value={editForm.commitment_type ?? "explicit"}
                          onChange={(e) =>
                            setEditForm((prev) => ({
                              ...prev,
                              commitment_type: e.target.value as CommitmentType,
                            }))
                          }
                          className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
                        >
                          <option value="explicit">Explicit</option>
                          <option value="conditional">Conditional</option>
                          <option value="ambiguous">Ambiguous</option>
                        </select>
                      </label>
                      <label className="text-xs font-medium text-[#12372a]">
                        Responsible authority
                        <input
                          value={editForm.responsible_entity ?? ""}
                          onChange={(e) =>
                            setEditForm((prev) => ({
                              ...prev,
                              responsible_entity: e.target.value,
                            }))
                          }
                          className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
                        />
                      </label>
                      <label className="text-xs font-medium text-[#12372a]">
                        Target quantity
                        <input
                          type="number"
                          step="any"
                          min="0"
                          value={editForm.target_quantity ?? ""}
                          onChange={(e) =>
                            setEditForm((prev) => ({
                              ...prev,
                              target_quantity:
                                e.target.value === ""
                                  ? null
                                  : Number(e.target.value),
                            }))
                          }
                          className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
                        />
                      </label>
                      <label className="text-xs font-medium text-[#12372a]">
                        Unit
                        <input
                          value={editForm.unit ?? ""}
                          onChange={(e) =>
                            setEditForm((prev) => ({
                              ...prev,
                              unit: e.target.value,
                            }))
                          }
                          className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
                        />
                      </label>
                      <label className="text-xs font-medium text-[#12372a]">
                        Location
                        <input
                          value={editForm.location ?? ""}
                          onChange={(e) =>
                            setEditForm((prev) => ({
                              ...prev,
                              location: e.target.value,
                            }))
                          }
                          className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
                        />
                      </label>
                      <label className="text-xs font-medium text-[#12372a]">
                        Exact deadline (YYYY-MM-DD)
                        <input
                          type="date"
                          value={editForm.original_deadline ?? ""}
                          onChange={(e) =>
                            setEditForm((prev) => ({
                              ...prev,
                              original_deadline: e.target.value,
                            }))
                          }
                          className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
                        />
                      </label>
                      <label className="text-xs font-medium text-[#12372a]">
                        Deadline description
                        <input
                          value={editForm.deadline_text ?? ""}
                          onChange={(e) =>
                            setEditForm((prev) => ({
                              ...prev,
                              deadline_text: e.target.value,
                            }))
                          }
                          className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
                        />
                      </label>
                      <label className="text-xs font-medium text-[#12372a]">
                        Frequency
                        <input
                          value={editForm.frequency ?? ""}
                          onChange={(e) =>
                            setEditForm((prev) => ({
                              ...prev,
                              frequency: e.target.value,
                            }))
                          }
                          className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
                        />
                      </label>
                    </div>
                    <label className="block text-xs font-medium text-[#12372a]">
                      Reviewer notes
                      <input
                        value={editForm.reviewer_notes ?? ""}
                        onChange={(e) =>
                          setEditForm((prev) => ({
                            ...prev,
                            reviewer_notes: e.target.value,
                          }))
                        }
                        className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-2 text-xs"
                      />
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <Button type="submit" disabled={savingEdit}>
                        {savingEdit ? "Saving…" : "Save changes"}
                      </Button>
                      <Button
                        type="button"
                        variant="secondary"
                        onClick={() => setEditingId(null)}
                      >
                        Cancel
                      </Button>
                    </div>
                  </form>
                ) : (
                  <div className="mt-4 space-y-3 border-t border-[#eef2f0] pt-3">
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                      <input
                        aria-label={`Review note for ${item.statement}`}
                        value={reviewComments[item.id] ?? ""}
                        onChange={(e) =>
                          setReviewComments((prev) => ({
                            ...prev,
                            [item.id]: e.target.value,
                          }))
                        }
                        placeholder="Optional review comment..."
                        className="min-h-10 flex-1 rounded-lg border border-[#d8e3df] px-3 text-xs"
                      />
                      <div className="flex flex-wrap gap-2">
                        <Button
                          type="button"
                          variant="secondary"
                          onClick={() => inspectSource(item.id)}
                        >
                          Inspect source
                        </Button>
                        <Button
                          type="button"
                          variant="secondary"
                          onClick={() => startEdit(item)}
                        >
                          Edit
                        </Button>
                        <Button
                          type="button"
                          disabled={reviewingId === item.id}
                          onClick={() => submitReview(item.id, "approved")}
                        >
                          Approve
                        </Button>
                        <Button
                          type="button"
                          variant="secondary"
                          disabled={reviewingId === item.id}
                          onClick={() =>
                            submitReview(item.id, "needs_correction")
                          }
                        >
                          Needs correction
                        </Button>
                        <Button
                          type="button"
                          variant="secondary"
                          disabled={reviewingId === item.id}
                          onClick={() => submitReview(item.id, "rejected")}
                        >
                          Reject
                        </Button>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {(loadingDetail || selectedDetail) && (
        <div className="mt-6 rounded-xl border border-[#0f766e]/40 bg-[#f4f8f6] p-5">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h3 className="text-base font-semibold text-[#12372a]">
                Source evidence & AI comparison
              </h3>
              <p className="mt-1 text-xs text-[#517166]">
                Distinguishes verified extracted document evidence from AI
                interpretation and human edits.
              </p>
            </div>
            {selectedDetail && (
              <Button
                type="button"
                variant="secondary"
                onClick={() => setSelectedDetail(null)}
              >
                Close inspection
              </Button>
            )}
          </div>

          {loadingDetail && (
            <p className="mt-3 text-sm text-[#517166]">
              Loading source pages and audit trail…
            </p>
          )}

          {!loadingDetail && selectedDetail && (
            <div className="mt-4 grid gap-4 lg:grid-cols-2">
              <div className="rounded-lg border border-[#d8e3df] bg-white p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-[#0f766e]">
                  Original extracted source text (Evidence)
                </p>
                {selectedDetail.source_pages.length > 0 ? (
                  <>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {selectedDetail.source_pages.map((pg, idx) => (
                        <button
                          key={pg.id}
                          type="button"
                          onClick={() => setActiveSourceIndex(idx)}
                          className={`rounded-md px-2 py-1 text-xs font-medium ${
                            idx === activeSourceIndex
                              ? "bg-[#12372a] text-white"
                              : "border border-[#b8cbc5] text-[#12372a]"
                          }`}
                        >
                          {pg.source_section_ref}
                        </button>
                      ))}
                    </div>
                    {selectedDetail.source_pages[activeSourceIndex] && (
                      <div className="mt-3">
                        <p className="text-xs font-semibold text-[#517166]">
                          {
                            selectedDetail.source_pages[activeSourceIndex]
                              .source_section_ref
                          }
                          {selectedDetail.source_char_start !== null &&
                          selectedDetail.source_char_end !== null
                            ? ` · chars ${selectedDetail.source_char_start}–${selectedDetail.source_char_end}`
                            : ""}
                        </p>
                        <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap rounded-lg bg-[#f7faf8] p-3 text-xs leading-5 text-[#12372a]">
                          {
                            selectedDetail.source_pages[activeSourceIndex]
                              .extracted_text
                          }
                        </pre>
                      </div>
                    )}
                  </>
                ) : (
                  <p className="mt-2 text-xs text-[#517166]">
                    Source page text unavailable. Quote:{" "}
                    {selectedDetail.source_quote ?? "None"}
                  </p>
                )}
              </div>

              <div className="space-y-3 rounded-lg border border-[#d8e3df] bg-white p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-[#12372a]">
                  AI-generated extraction vs Human-reviewed state
                </p>
                <div className="rounded-lg bg-[#f7faf8] p-3 text-xs">
                  <p className="font-semibold text-[#517166]">
                    Original AI candidate ({selectedDetail.model_name ?? "LLM"}{" "}
                    · {selectedDetail.prompt_version ?? "v1"})
                  </p>
                  <p className="mt-1 text-[#12372a]">
                    {String(
                      selectedDetail.ai_extraction_snapshot?.statement ??
                        selectedDetail.ai_raw_statement ??
                        selectedDetail.statement,
                    )}
                  </p>
                </div>
                <div className="rounded-lg border border-[#d8e3df] p-3 text-xs">
                  <p className="font-semibold text-[#517166]">
                    Current human-reviewed record (
                    {formatStatusLabel(selectedDetail.review_status)})
                  </p>
                  <p className="mt-1 text-[#12372a]">
                    {selectedDetail.statement}
                  </p>
                  {selectedDetail.reviewer_notes && (
                    <p className="mt-2 text-[#517166]">
                      Notes: {selectedDetail.reviewer_notes}
                    </p>
                  )}
                </div>
                {selectedDetail.reviews.length > 0 && (
                  <div className="text-xs">
                    <p className="font-semibold text-[#12372a]">
                      Review history ({selectedDetail.reviews.length})
                    </p>
                    <ul className="mt-1 space-y-1 text-[#517166]">
                      {selectedDetail.reviews.map((rev) => (
                        <li key={rev.id}>
                          {formatStatusLabel(rev.decision)}
                          {rev.comments ? ` — “${rev.comments}”` : ""}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
