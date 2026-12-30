import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectEvidenceWorkspace } from "@/components/project-evidence-workspace";
import {
  createEvidenceAssessment,
  fetchEvidenceDetail,
  fetchEvidenceExtractionRun,
  fetchEvidenceExtractionRuns,
  fetchProjectDocuments,
  fetchProjectEvidence,
  reviewEvidence,
  reviewEvidenceAssessment,
  startEvidenceExtraction,
  updateEvidence,
} from "@/lib/api";

vi.mock("@/lib/api", () => ({
  fetchProjectDocuments: vi.fn(),
  fetchEvidenceExtractionRuns: vi.fn(),
  fetchEvidenceExtractionRun: vi.fn(),
  startEvidenceExtraction: vi.fn(),
  fetchProjectEvidence: vi.fn(),
  fetchEvidenceDetail: vi.fn(),
  updateEvidence: vi.fn(),
  createEvidenceAssessment: vi.fn(),
  reviewEvidence: vi.fn(),
  reviewEvidenceAssessment: vi.fn(),
}));

const mockedDocs = vi.mocked(fetchProjectDocuments);
const mockedRuns = vi.mocked(fetchEvidenceExtractionRuns);
const mockedRun = vi.mocked(fetchEvidenceExtractionRun);
const mockedStart = vi.mocked(startEvidenceExtraction);
const mockedEvidence = vi.mocked(fetchProjectEvidence);
const mockedDetail = vi.mocked(fetchEvidenceDetail);
const mockedUpdate = vi.mocked(updateEvidence);
const mockedCreateAssessment = vi.mocked(createEvidenceAssessment);
const mockedReview = vi.mocked(reviewEvidence);
const mockedReviewAssessment = vi.mocked(reviewEvidenceAssessment);

const sampleDoc = {
  id: "doc-ev-1",
  project_id: "proj-1",
  filename: "q1_monitoring.txt",
  mime_type: "text/plain",
  size_bytes: 512,
  sha256: "abc",
  document_role: "evidence_report" as const,
  status: "processed" as const,
  extraction_error: null,
  created_at: "2026-12-30T00:00:00Z",
  updated_at: "2026-12-30T00:00:00Z",
};

const sampleEvidence = {
  id: "ev-1",
  project_id: "proj-1",
  commitment_id: null,
  source_document_id: "doc-ev-1",
  source_document_filename: "q1_monitoring.txt",
  evidence_extraction_run_id: "run-ev-1",
  document_extraction_run_id: "text-run-1",
  document_page_id: "page-1",
  evidence_type: "monitoring_report",
  evidence_tier: "evidence_submitted",
  category: "afforestation_and_greenbelt",
  title: "Q1 sapling planting tally",
  description: "1,400 native saplings planted.",
  reported_activity: "Planted 1,400 saplings along Zone A.",
  measured_value: "1400",
  unit: "trees",
  evidence_date: "2026-04-02",
  reporting_period_start: "2026-01-01",
  reporting_period_end: "2026-03-31",
  reporting_period_label: "Q1 2026",
  responsible_entity: "Greenfield Environment Cell",
  location: "Zone A",
  source_page: 1,
  source_reference: "section 1",
  source_quote: "Planted 1,400 native saplings along Zone A.",
  source_section_ref: "section 1",
  source_char_start: 0,
  source_char_end: 42,
  source_references: [],
  ambiguous_or_missing: ["survival count"],
  validation_flags: [],
  confidence: "0.92",
  model_name: "qwen3:4b",
  prompt_version: "evidence-v1",
  schema_version: "evidence-schema-v1",
  extraction_timestamp: "2026-12-30T00:00:00Z",
  is_active: true,
  review_status: "pending_review",
  human_edited: false,
  reviewed_at: null,
  reviewer_notes: null,
  created_at: "2026-12-30T00:00:00Z",
  updated_at: "2026-12-30T00:00:00Z",
};

const sampleDetail = {
  ...sampleEvidence,
  ai_extraction_snapshot: {
    title: "Q1 sapling planting tally",
    evidence_tier: "evidence_submitted",
  },
  assessments: [
    {
      id: "assess-1",
      evidence_id: "ev-1",
      commitment_id: null,
      assessment_level: "output",
      status: "partially_supported",
      what_it_supports: "Confirms 1,400 saplings planted.",
      what_it_does_not_establish: "Long-term survival unverified.",
      limitations: null,
      confidence: "0.85",
      review_recommendation: null,
      source_citations: [],
      review_status: "pending_review",
      reviewed_at: null,
      reviewer_notes: null,
      created_at: "2026-12-30T00:00:00Z",
      updated_at: "2026-12-30T00:00:00Z",
    },
  ],
  reviews: [],
  source_pages: [
    {
      id: "page-1",
      document_id: "doc-ev-1",
      extraction_run_id: "text-run-1",
      page_number: 1,
      source_section: "form_feed_page",
      source_section_index: 1,
      source_section_ref: "section 1",
      extracted_text: "Planted 1,400 native saplings along Zone A.",
      extraction_warning: null,
    },
  ],
};

beforeEach(() => {
  mockedDocs.mockReset();
  mockedRuns.mockReset();
  mockedRun.mockReset();
  mockedStart.mockReset();
  mockedEvidence.mockReset();
  mockedDetail.mockReset();
  mockedUpdate.mockReset();
  mockedCreateAssessment.mockReset();
  mockedReview.mockReset();
  mockedReviewAssessment.mockReset();

  mockedDocs.mockResolvedValue([sampleDoc]);
  mockedRuns.mockResolvedValue([]);
  mockedEvidence.mockResolvedValue([sampleEvidence]);
  mockedDetail.mockResolvedValue(sampleDetail);
  mockedUpdate.mockResolvedValue({ ...sampleDetail, human_edited: true });
  mockedReview.mockResolvedValue({ ...sampleDetail, review_status: "approved" });
  mockedCreateAssessment.mockResolvedValue(sampleDetail.assessments[0]);
  mockedReviewAssessment.mockResolvedValue({
    ...sampleDetail.assessments[0],
    review_status: "approved",
  });
});

afterEach(() => {
  cleanup();
});

describe("ProjectEvidenceWorkspace", () => {
  it("initiates evidence extraction, filters by tier, inspects source, edits, assesses, and approves", async () => {
    mockedStart.mockResolvedValue({
      id: "ev-run-1",
      document_id: "doc-ev-1",
      document_extraction_run_id: "text-run-1",
      status: "completed",
      trigger_type: "manual",
      model_name: "qwen3:4b",
      prompt_version: "evidence-v1",
      schema_version: "evidence-schema-v1",
      chunk_count: 1,
      processed_chunks: 1,
      failed_chunks: 0,
      candidate_count: 1,
      rejected_candidates_count: 0,
      deduplicated_count: 0,
      chunk_statuses: [],
      started_at: "2026-12-30T00:00:00Z",
      completed_at: "2026-12-30T00:00:01Z",
      error: null,
      error_code: null,
      created_at: "2026-12-30T00:00:00Z",
      updated_at: "2026-12-30T00:00:01Z",
    });

    render(<ProjectEvidenceWorkspace projectId="proj-1" />);

    expect(
      await screen.findByText("Q1 sapling planting tally"),
    ).toBeInTheDocument();

    // Start evidence extraction
    fireEvent.click(
      screen.getByRole("button", { name: "Extract evidence (AI)" }),
    );
    expect(
      await screen.findByText(/Evidence extraction complete: 1 candidate/i),
    ).toBeInTheDocument();
    expect(mockedStart).toHaveBeenCalledWith("doc-ev-1", false);

    // Filter by evidence_tier
    fireEvent.change(screen.getByLabelText("Filter evidence by tier"), {
      target: { value: "outcome_verified" },
    });
    expect(mockedEvidence).toHaveBeenCalledWith("proj-1", {
      evidence_tier: "outcome_verified",
    });

    // Inspect source & immutable snapshot & assessment controls
    fireEvent.click(
      await screen.findByRole("button", { name: "Inspect source" }),
    );
    expect(
      await screen.findByText(/Source evidence & AI snapshot/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Long-term survival unverified/i),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "Approve assessment" }),
    );
    expect(
      await screen.findByText("Assessment marked as approved."),
    ).toBeInTheDocument();
    expect(mockedReviewAssessment).toHaveBeenCalledWith("assess-1", {
      decision: "approved",
    });

    // Edit evidence item
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText("Edit evidence tier"), {
      target: { value: "outcome_verified" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
    expect(
      await screen.findByText(/Original AI extraction snapshot remains preserved/i),
    ).toBeInTheDocument();
    expect(mockedUpdate).toHaveBeenCalled();

    // Approve evidence item
    fireEvent.change(
      screen.getByLabelText("Review note for Q1 sapling planting tally"),
      { target: { value: "Verified tally" } },
    );
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(
      await screen.findByText("Evidence item marked as approved."),
    ).toBeInTheDocument();
    expect(mockedReview).toHaveBeenCalledWith("ev-1", {
      decision: "approved",
      comments: "Verified tally",
    });
  });

  it("handles API failure gracefully when loading evidence", async () => {
    mockedEvidence.mockRejectedValue(new Error("Evidence service unavailable"));
    render(<ProjectEvidenceWorkspace projectId="proj-1" />);
    expect(
      await screen.findByText("Evidence service unavailable"),
    ).toBeInTheDocument();
  });
});
