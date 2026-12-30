"use client";

import { useCallback, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  createEvidenceAssessment,
  fetchEvidenceDetail,
  fetchProjectEvidence,
  reviewEvidence,
  reviewEvidenceAssessment,
  updateEvidence,
} from "@/lib/api";
import type {
  AssessmentLevel,
  EvidenceDetail,
  EvidenceFilterParams,
  EvidenceItem,
  EvidenceReviewStatus,
  EvidenceTier,
  EvidenceUpdatePayload,
} from "@/types/evidence";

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

function reviewTone(status: string): "green" | "teal" | "neutral" {
  if (status === "approved") return "teal";
  if (status === "pending_review") return "green";
  return "neutral";
}

function tierTone(tier: string): "green" | "teal" | "neutral" {
  if (tier === "outcome_verified") return "teal";
  if (tier === "evidence_submitted") return "green";
  return "neutral";
}

function formatLabel(value: string): string {
  return value.replaceAll("_", " ");
}

export function EvidenceReviewPanel({
  projectId,
  refreshToken = 0,
  onReviewUpdated,
}: Props) {
  const [evidenceItems, setEvidenceItems] = useState<EvidenceItem[]>([]);
  const [filters, setFilters] = useState<EvidenceFilterParams>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  const [selectedDetail, setSelectedDetail] = useState<EvidenceDetail | null>(
    null,
  );
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [activeSourceIndex, setActiveSourceIndex] = useState(0);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editForm, setEditForm] = useState<EvidenceUpdatePayload>({});
  const [savingEdit, setSavingEdit] = useState(false);

  const [reviewComments, setReviewComments] = useState<Record<string, string>>(
    {},
  );
  const [reviewingId, setReviewingId] = useState<string | null>(null);

  const [assessmentLevel, setAssessmentLevel] =
    useState<AssessmentLevel>("output");
  const [assessmentStatus, setAssessmentStatus] =
    useState("partially_supported");
  const [whatSupports, setWhatSupports] = useState("");
  const [whatDoesNotEstablish, setWhatDoesNotEstablish] = useState("");
  const [limitations, setLimitations] = useState("");
  const [addingAssessment, setAddingAssessment] = useState(false);

  const loadList = useCallback(
    async (activeFilters: EvidenceFilterParams) => {
      setLoading(true);
      try {
        const items = await fetchProjectEvidence(projectId, activeFilters);
        setEvidenceItems(items);
        setError(null);
      } catch (cause) {
        setError(
          cause instanceof Error
            ? cause.message
            : "Unable to load extracted evidence.",
        );
      } finally {
        setLoading(false);
      }
    },
    [projectId],
  );

  useEffect(() => {
    let active = true;
    fetchProjectEvidence(projectId, filters)
      .then((items) => {
        if (active) {
          setEvidenceItems(items);
          setError(null);
        }
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Unable to load extracted evidence.",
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

  async function inspectDetail(evidenceId: string) {
    setLoadingDetail(true);
    setError(null);
    setActiveSourceIndex(0);
    try {
      const detail = await fetchEvidenceDetail(evidenceId);
      setSelectedDetail(detail);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to load evidence source details.",
      );
    } finally {
      setLoadingDetail(false);
    }
  }

  function startEdit(item: EvidenceItem) {
    setEditingId(item.id);
    setActionSuccess(null);
    setEditForm({
      title: item.title,
      description: item.description ?? "",
      reported_activity: item.reported_activity ?? "",
      evidence_type: item.evidence_type,
      evidence_tier: (item.evidence_tier as EvidenceTier) ?? "evidence_submitted",
      category: item.category ?? "other_environmental",
      responsible_entity: item.responsible_entity ?? "",
      measured_value:
        item.measured_value !== null ? Number(item.measured_value) : null,
      unit: item.unit ?? "",
      evidence_date: item.evidence_date ?? "",
      reporting_period_start: item.reporting_period_start ?? "",
      reporting_period_end: item.reporting_period_end ?? "",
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
      const updated = await updateEvidence(editingId, {
        ...editForm,
        description: editForm.description || null,
        reported_activity: editForm.reported_activity || null,
        responsible_entity: editForm.responsible_entity || null,
        unit: editForm.unit || null,
        evidence_date: editForm.evidence_date || null,
        reporting_period_start: editForm.reporting_period_start || null,
        reporting_period_end: editForm.reporting_period_end || null,
        location: editForm.location || null,
        reviewer_notes: editForm.reviewer_notes || null,
      });
      setEditingId(null);
      setActionSuccess(
        "Evidence updated. Original AI extraction snapshot remains preserved.",
      );
      if (selectedDetail?.id === updated.id) {
        setSelectedDetail(updated);
      }
      await loadList(filters);
      onReviewUpdated?.();
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Unable to save evidence edits.",
      );
    } finally {
      setSavingEdit(false);
    }
  }

  async function submitReview(
    evidenceId: string,
    decision: "approved" | "rejected" | "needs_correction",
  ) {
    setReviewingId(evidenceId);
    setError(null);
    setActionSuccess(null);
    try {
      const updated = await reviewEvidence(evidenceId, {
        decision,
        comments: reviewComments[evidenceId] || null,
      });
      setActionSuccess(
        `Evidence item marked as ${formatLabel(decision)}.`,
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
          : "Unable to record evidence review decision.",
      );
    } finally {
      setReviewingId(null);
    }
  }

  async function submitAssessment(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedDetail) return;
    setAddingAssessment(true);
    setError(null);
    try {
      await createEvidenceAssessment(selectedDetail.id, {
        assessment_level: assessmentLevel,
        status: assessmentStatus,
        what_it_supports: whatSupports || null,
        what_it_does_not_establish: whatDoesNotEstablish || null,
        limitations: limitations || null,
      });
      setWhatSupports("");
      setWhatDoesNotEstablish("");
      setLimitations("");
      const refreshed = await fetchEvidenceDetail(selectedDetail.id);
      setSelectedDetail(refreshed);
      setActionSuccess("Evidence assessment recorded for review.");
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to create evidence assessment.",
      );
    } finally {
      setAddingAssessment(false);
    }
  }

  async function submitAssessmentDecision(
    assessmentId: string,
    decision: "approved" | "rejected" | "needs_correction",
  ) {
    if (!selectedDetail) return;
    setError(null);
    try {
      await reviewEvidenceAssessment(assessmentId, { decision });
      const refreshed = await fetchEvidenceDetail(selectedDetail.id);
      setSelectedDetail(refreshed);
      setActionSuccess(`Assessment marked as ${formatLabel(decision)}.`);
      onReviewUpdated?.();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to review evidence assessment.",
      );
    }
  }

  return (
    <Card>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-[#12372a]">
            Evidence review & tier verification
          </h2>
          <p className="mt-1 text-sm text-[#517166]">
            Review extracted measurements, verify whether evidence reflects
            self-reported activity or verified outcomes, and inspect source
            pages.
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

      <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <input
          aria-label="Search evidence"
          value={filters.search ?? ""}
          onChange={(event) => {
            setLoading(true);
            setFilters((prev) => ({
              ...prev,
              search: event.target.value || undefined,
            }));
          }}
          placeholder="Search title, activity, quote..."
          className="min-h-11 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
        />

        <select
          aria-label="Filter evidence by review status"
          value={filters.review_status ?? ""}
          onChange={(event) => {
            setLoading(true);
            setFilters((prev) => ({
              ...prev,
              review_status: event.target.value as EvidenceReviewStatus | "",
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
          aria-label="Filter evidence by tier"
          value={filters.evidence_tier ?? ""}
          onChange={(event) => {
            setLoading(true);
            setFilters((prev) => ({
              ...prev,
              evidence_tier: event.target.value as EvidenceTier | "",
            }));
          }}
          className="min-h-11 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
        >
          <option value="">All evidence tiers</option>
          <option value="activity_reported">Activity reported</option>
          <option value="evidence_submitted">Evidence submitted</option>
          <option value="outcome_verified">Outcome verified</option>
        </select>

        <select
          aria-label="Filter evidence by category"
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
              {formatLabel(cat)}
            </option>
          ))}
        </select>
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

      {loading && (
        <p className="mt-4 text-sm text-[#517166]">Loading evidence…</p>
      )}

      {!loading && evidenceItems.length === 0 && (
        <p className="mt-4 rounded-lg border border-dashed border-[#b8cbc5] p-6 text-center text-sm text-[#517166]">
          No evidence items match the current filters. Run AI evidence
          extraction on an uploaded report first.
        </p>
      )}

      {!loading && evidenceItems.length > 0 && (
        <div className="mt-5 grid gap-5 lg:grid-cols-12">
          <div
            className={`space-y-4 ${selectedDetail ? "lg:col-span-7" : "lg:col-span-12"}`}
          >
            {evidenceItems.map((item) => (
              <div
                key={item.id}
                className="rounded-xl border border-[#d8e3df] bg-[#f7faf8] p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone={reviewTone(item.review_status)}>
                        {formatLabel(item.review_status)}
                      </Badge>
                      <Badge tone={tierTone(item.evidence_tier)}>
                        {formatLabel(item.evidence_tier)}
                      </Badge>
                      {item.category && (
                        <Badge tone="neutral">
                          {formatLabel(item.category)}
                        </Badge>
                      )}
                      {item.human_edited && (
                        <Badge tone="teal">Human edited</Badge>
                      )}
                    </div>
                    <h3 className="text-sm font-semibold text-[#12372a]">
                      {item.title}
                    </h3>
                    {item.reported_activity && (
                      <p className="text-xs text-[#517166]">
                        Reported activity: {item.reported_activity}
                      </p>
                    )}
                  </div>
                  <span className="text-xs font-medium text-[#517166]">
                    {item.confidence !== null
                      ? `${Math.round(Number(item.confidence) * 100)}% conf.`
                      : ""}
                  </span>
                </div>

                <dl className="mt-3 grid gap-2 text-xs text-[#517166] sm:grid-cols-2 lg:grid-cols-3">
                  <div>
                    <dt className="font-semibold text-[#12372a]">Measurement</dt>
                    <dd>
                      {item.measured_value !== null
                        ? `${item.measured_value} ${item.unit ?? ""}`.trim()
                        : "Not reported"}
                    </dd>
                  </div>
                  <div>
                    <dt className="font-semibold text-[#12372a]">
                      Date / Period
                    </dt>
                    <dd>
                      {item.reporting_period_label ??
                        (item.reporting_period_start || item.reporting_period_end
                          ? `${item.reporting_period_start ?? "?"} to ${item.reporting_period_end ?? "?"}`
                          : item.evidence_date ?? "Not specified")}
                    </dd>
                  </div>
                  <div>
                    <dt className="font-semibold text-[#12372a]">
                      Responsible party
                    </dt>
                    <dd>{item.responsible_entity ?? "Unattributed"}</dd>
                  </div>
                  <div>
                    <dt className="font-semibold text-[#12372a]">Location</dt>
                    <dd>{item.location ?? "Unspecified"}</dd>
                  </div>
                  <div>
                    <dt className="font-semibold text-[#12372a]">Source</dt>
                    <dd>
                      {item.source_document_filename ?? "Document"} ·{" "}
                      {item.source_section_ref ??
                        (item.source_page ? `page ${item.source_page}` : "n/a")}
                    </dd>
                  </div>
                </dl>

                {item.source_quote && (
                  <blockquote className="mt-3 rounded-lg border-l-4 border-[#1c6b58] bg-white p-3 text-xs text-[#12372a]">
                    “{item.source_quote}”
                  </blockquote>
                )}

                {item.validation_flags.length > 0 && (
                  <p className="mt-2 text-xs text-[#517166]">
                    Validation flags: {item.validation_flags.join(", ")}
                  </p>
                )}

                {editingId === item.id ? (
                  <form
                    onSubmit={saveEdit}
                    className="mt-4 space-y-3 rounded-lg border border-[#b8cbc5] bg-white p-4"
                  >
                    <p className="text-xs font-semibold uppercase tracking-wide text-[#12372a]">
                      Edit evidence fields (AI snapshot stays preserved)
                    </p>
                    <input
                      aria-label="Edit evidence title"
                      value={editForm.title ?? ""}
                      onChange={(e) =>
                        setEditForm((prev) => ({
                          ...prev,
                          title: e.target.value,
                        }))
                      }
                      required
                      className="min-h-10 w-full rounded-lg border border-[#b8cbc5] px-3 text-sm"
                    />
                    <div className="grid gap-3 sm:grid-cols-2">
                      <select
                        aria-label="Edit evidence tier"
                        value={editForm.evidence_tier ?? "evidence_submitted"}
                        onChange={(e) =>
                          setEditForm((prev) => ({
                            ...prev,
                            evidence_tier: e.target.value as EvidenceTier,
                          }))
                        }
                        className="min-h-10 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
                      >
                        <option value="activity_reported">
                          Activity reported
                        </option>
                        <option value="evidence_submitted">
                          Evidence submitted
                        </option>
                        <option value="outcome_verified">
                          Outcome verified
                        </option>
                      </select>
                      <select
                        aria-label="Edit evidence category"
                        value={editForm.category ?? "other_environmental"}
                        onChange={(e) =>
                          setEditForm((prev) => ({
                            ...prev,
                            category: e.target.value,
                          }))
                        }
                        className="min-h-10 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
                      >
                        {CATEGORY_OPTIONS.map((cat) => (
                          <option key={cat} value={cat}>
                            {formatLabel(cat)}
                          </option>
                        ))}
                      </select>
                      <input
                        aria-label="Edit measured value"
                        type="number"
                        step="any"
                        placeholder="Measured value"
                        value={editForm.measured_value ?? ""}
                        onChange={(e) =>
                          setEditForm((prev) => ({
                            ...prev,
                            measured_value:
                              e.target.value === ""
                                ? null
                                : Number(e.target.value),
                          }))
                        }
                        className="min-h-10 rounded-lg border border-[#b8cbc5] px-3 text-sm"
                      />
                      <input
                        aria-label="Edit unit"
                        placeholder="Unit (trees, mg/L, ha...)"
                        value={editForm.unit ?? ""}
                        onChange={(e) =>
                          setEditForm((prev) => ({
                            ...prev,
                            unit: e.target.value,
                          }))
                        }
                        className="min-h-10 rounded-lg border border-[#b8cbc5] px-3 text-sm"
                      />
                      <input
                        aria-label="Edit evidence date"
                        type="date"
                        value={editForm.evidence_date ?? ""}
                        onChange={(e) =>
                          setEditForm((prev) => ({
                            ...prev,
                            evidence_date: e.target.value,
                          }))
                        }
                        className="min-h-10 rounded-lg border border-[#b8cbc5] px-3 text-sm"
                      />
                      <input
                        aria-label="Edit location"
                        placeholder="Location"
                        value={editForm.location ?? ""}
                        onChange={(e) =>
                          setEditForm((prev) => ({
                            ...prev,
                            location: e.target.value,
                          }))
                        }
                        className="min-h-10 rounded-lg border border-[#b8cbc5] px-3 text-sm"
                      />
                    </div>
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
                  <div className="mt-4 flex flex-col gap-3 border-t border-[#d8e3df] pt-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        variant="secondary"
                        onClick={() => inspectDetail(item.id)}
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
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <input
                        aria-label={`Review note for ${item.title}`}
                        placeholder="Review comment (optional)"
                        value={reviewComments[item.id] ?? ""}
                        onChange={(e) =>
                          setReviewComments((prev) => ({
                            ...prev,
                            [item.id]: e.target.value,
                          }))
                        }
                        className="min-h-10 rounded-lg border border-[#b8cbc5] bg-white px-3 text-xs"
                      />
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
                )}
              </div>
            ))}
          </div>

          {selectedDetail && (
            <div className="space-y-4 lg:col-span-5">
              <div className="rounded-xl border border-[#b8cbc5] bg-white p-4">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-[#12372a]">
                    Source evidence & AI snapshot
                  </h3>
                  <Button
                    type="button"
                    variant="secondary"
                    onClick={() => setSelectedDetail(null)}
                  >
                    Close
                  </Button>
                </div>

                {loadingDetail ? (
                  <p className="mt-3 text-xs text-[#517166]">Loading…</p>
                ) : (
                  <div className="mt-3 space-y-4">
                    {selectedDetail.source_pages.length > 0 && (
                      <div>
                        <div className="flex flex-wrap gap-2">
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
                          <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap rounded-lg bg-[#f7faf8] p-3 text-xs leading-5 text-[#12372a]">
                            {
                              selectedDetail.source_pages[activeSourceIndex]
                                .extracted_text
                            }
                          </pre>
                        )}
                      </div>
                    )}

                    <div className="rounded-lg bg-[#f7faf8] p-3 text-xs">
                      <p className="font-semibold text-[#517166]">
                        Immutable AI extraction snapshot (
                        {selectedDetail.model_name ?? "LLM"})
                      </p>
                      <p className="mt-1 text-[#12372a]">
                        {String(
                          selectedDetail.ai_extraction_snapshot?.title ??
                            selectedDetail.title,
                        )}{" "}
                        · Tier:{" "}
                        {String(
                          selectedDetail.ai_extraction_snapshot
                            ?.evidence_tier ?? selectedDetail.evidence_tier,
                        )}
                      </p>
                    </div>

                    <div className="border-t border-[#d8e3df] pt-3">
                      <p className="text-xs font-semibold text-[#12372a]">
                        Activity vs outcome assessments (
                        {selectedDetail.assessments.length})
                      </p>
                      {selectedDetail.assessments.map((assess) => (
                        <div
                          key={assess.id}
                          className="mt-2 rounded-lg border border-[#d8e3df] p-3 text-xs"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-[#12372a]">
                              {assess.assessment_level} · {assess.status}
                            </span>
                            <Badge tone={reviewTone(assess.review_status)}>
                              {formatLabel(assess.review_status)}
                            </Badge>
                          </div>
                          {assess.what_it_supports && (
                            <p className="mt-1 text-[#517166]">
                              Supports: {assess.what_it_supports}
                            </p>
                          )}
                          {assess.what_it_does_not_establish && (
                            <p className="mt-1 text-[#517166]">
                              Does not establish:{" "}
                              {assess.what_it_does_not_establish}
                            </p>
                          )}
                          <div className="mt-2 flex flex-wrap gap-2">
                            <Button
                              type="button"
                              variant="secondary"
                              onClick={() =>
                                submitAssessmentDecision(assess.id, "approved")
                              }
                            >
                              Approve assessment
                            </Button>
                            <Button
                              type="button"
                              variant="secondary"
                              onClick={() =>
                                submitAssessmentDecision(assess.id, "rejected")
                              }
                            >
                              Reject assessment
                            </Button>
                          </div>
                        </div>
                      ))}

                      <form
                        onSubmit={submitAssessment}
                        className="mt-3 space-y-2 rounded-lg border border-[#d8e3df] bg-[#f7faf8] p-3 text-xs"
                      >
                        <p className="font-semibold text-[#12372a]">
                          Record activity/outcome assessment
                        </p>
                        <div className="grid gap-2 sm:grid-cols-2">
                          <select
                            aria-label="Assessment level"
                            value={assessmentLevel}
                            onChange={(e) =>
                              setAssessmentLevel(
                                e.target.value as AssessmentLevel,
                              )
                            }
                            className="min-h-9 rounded-lg border border-[#b8cbc5] bg-white px-2"
                          >
                            <option value="activity">Activity</option>
                            <option value="output">Output</option>
                            <option value="outcome">Outcome</option>
                            <option value="long_term_impact">
                              Long-term impact
                            </option>
                          </select>
                          <input
                            aria-label="Assessment status"
                            value={assessmentStatus}
                            onChange={(e) =>
                              setAssessmentStatus(e.target.value)
                            }
                            required
                            className="min-h-9 rounded-lg border border-[#b8cbc5] bg-white px-2"
                          />
                        </div>
                        <input
                          aria-label="What this evidence supports"
                          placeholder="What this evidence supports..."
                          value={whatSupports}
                          onChange={(e) => setWhatSupports(e.target.value)}
                          className="min-h-9 w-full rounded-lg border border-[#b8cbc5] bg-white px-2"
                        />
                        <input
                          aria-label="What this evidence does not establish"
                          placeholder="What this evidence does not establish..."
                          value={whatDoesNotEstablish}
                          onChange={(e) =>
                            setWhatDoesNotEstablish(e.target.value)
                          }
                          className="min-h-9 w-full rounded-lg border border-[#b8cbc5] bg-white px-2"
                        />
                        <input
                          aria-label="Limitations"
                          placeholder="Limitations or missing verification..."
                          value={limitations}
                          onChange={(e) => setLimitations(e.target.value)}
                          className="min-h-9 w-full rounded-lg border border-[#b8cbc5] bg-white px-2"
                        />
                        <Button type="submit" disabled={addingAssessment}>
                          {addingAssessment ? "Saving…" : "Save assessment"}
                        </Button>
                      </form>
                    </div>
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
