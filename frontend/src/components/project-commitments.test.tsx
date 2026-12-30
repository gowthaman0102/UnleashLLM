import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { CommitmentExtractionPanel } from "@/components/commitment-extraction-panel";
import { CommitmentOverviewCard } from "@/components/commitment-overview-card";
import { CommitmentReviewPanel } from "@/components/commitment-review-panel";
import {
  fetchCommitmentDetail,
  fetchCommitmentExtractionRun,
  fetchCommitmentExtractionRuns,
  fetchLlmHealth,
  fetchProjectCommitments,
  fetchProjectCommitmentSummary,
  fetchProjectDocuments,
  reviewCommitment,
  startCommitmentExtraction,
  updateCommitment,
} from "@/lib/api";
import type { Commitment, CommitmentDetail, CommitmentExtractionRun } from "@/types/commitment";

vi.mock("@/lib/api", () => ({
  fetchLlmHealth: vi.fn(),
  fetchProjectCommitmentSummary: vi.fn(),
  fetchProjectDocuments: vi.fn(),
  fetchCommitmentExtractionRuns: vi.fn(),
  fetchCommitmentExtractionRun: vi.fn(),
  startCommitmentExtraction: vi.fn(),
  fetchProjectCommitments: vi.fn(),
  fetchCommitmentDetail: vi.fn(),
  updateCommitment: vi.fn(),
  reviewCommitment: vi.fn(),
}));

const mockedLlmHealth = vi.mocked(fetchLlmHealth);
const mockedSummary = vi.mocked(fetchProjectCommitmentSummary);
const mockedDocs = vi.mocked(fetchProjectDocuments);
const mockedRuns = vi.mocked(fetchCommitmentExtractionRuns);
const mockedRun = vi.mocked(fetchCommitmentExtractionRun);
const mockedStart = vi.mocked(startCommitmentExtraction);
const mockedCommitments = vi.mocked(fetchProjectCommitments);
const mockedDetail = vi.mocked(fetchCommitmentDetail);
const mockedUpdate = vi.mocked(updateCommitment);
const mockedReview = vi.mocked(reviewCommitment);

function sampleCommitment(overrides: Partial<Commitment> = {}): Commitment {
  return {
    id: "comm-1",
    project_id: "proj-1",
    document_id: "doc-1",
    document_filename: "clearance.pdf",
    commitment_extraction_run_id: "run-1",
    document_extraction_run_id: "text-run-1",
    document_page_id: "page-1",
    statement: "Plant 5,000 native trees along the northern boundary by 2027.",
    normalized_description: "Plant 5,000 native trees.",
    commitment_type: "explicit",
    category: "afforestation_and_greenbelt",
    responsible_entity: "Greenfield Infra Ltd",
    responsible_department: "Environment Cell",
    target_quantity: "5000.000000",
    unit: "trees",
    original_deadline: "2027-12-31",
    deadline_text: "December 31, 2027",
    frequency: "once",
    location: "Northern Boundary",
    required_activity: null,
    expected_outcome: null,
    source_page: 2,
    source_quote: "Plant 5,000 native trees along the northern boundary by 2027.",
    source_section_ref: "page 2",
    source_char_start: 12,
    source_char_end: 74,
    source_references: [],
    ambiguous_or_missing: [],
    validation_flags: [],
    confidence: "0.9300",
    ai_raw_statement: "Plant 5,000 native trees along the northern boundary by 2027.",
    model_name: "qwen3:4b",
    prompt_version: "commitment-extraction-v1.0.0",
    schema_version: "commitment-schema-v1.0.0",
    extraction_timestamp: "2026-12-30T10:00:00Z",
    is_active: true,
    review_status: "pending_review",
    human_edited: false,
    reviewed_at: null,
    reviewer_notes: null,
    created_at: "2026-12-30T10:00:00Z",
    updated_at: "2026-12-30T10:00:00Z",
    ...overrides,
  };
}

function sampleRun(overrides: Partial<CommitmentExtractionRun> = {}): CommitmentExtractionRun {
  return {
    id: "run-1",
    document_id: "doc-1",
    document_extraction_run_id: "text-run-1",
    status: "completed",
    trigger_type: "manual",
    model_name: "qwen3:4b",
    prompt_version: "commitment-extraction-v1.0.0",
    schema_version: "commitment-schema-v1.0.0",
    chunk_count: 2,
    processed_chunks: 2,
    failed_chunks: 0,
    candidate_count: 3,
    rejected_candidates_count: 0,
    deduplicated_count: 1,
    chunk_statuses: [],
    started_at: "2026-12-30T10:00:00Z",
    completed_at: "2026-12-30T10:00:05Z",
    error: null,
    error_code: null,
    created_at: "2026-12-30T10:00:00Z",
    updated_at: "2026-12-30T10:00:05Z",
    ...overrides,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  mockedLlmHealth.mockResolvedValue({
    status: "healthy",
    application: { name: "TerraTrace AI", version: "0.1.0", environment: "development" },
    llm: {
      status: "healthy",
      provider: "ollama",
      model: "qwen3:4b",
      model_available: true,
      available_models: ["qwen3:4b"],
      detail: "ok",
    },
  });
  mockedSummary.mockResolvedValue({
    project_id: "proj-1",
    total_candidates: 4,
    pending_review: 2,
    approved: 1,
    rejected: 1,
    needs_correction: 0,
    failed_extraction_jobs: 1,
    processing_extraction_jobs: 0,
    completed_extraction_jobs: 2,
    total_extraction_jobs: 3,
    categories: { afforestation_and_greenbelt: 4 },
  });
  mockedDocs.mockResolvedValue([
    {
      id: "doc-1",
      project_id: "proj-1",
      filename: "clearance.pdf",
      mime_type: "application/pdf",
      size_bytes: 1024,
      sha256: "abc",
      status: "processed",
      extraction_error: null,
      created_at: "2026-12-30T09:00:00Z",
      updated_at: "2026-12-30T09:00:00Z",
    },
  ]);
  mockedRuns.mockResolvedValue([]);
  mockedCommitments.mockResolvedValue([]);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("CommitmentOverviewCard", () => {
  it("renders backend commitment summary counts and handles API failure", async () => {
    render(<CommitmentOverviewCard projectId="proj-1" />);
    expect(await screen.findByText("Total candidates")).toBeVisible();
    expect(screen.getByText("4")).toBeVisible();
    expect(screen.getByText("2")).toBeVisible();
    expect(screen.getByText(/Ollama · qwen3:4b · ready/)).toBeVisible();

    cleanup();
    mockedSummary.mockRejectedValueOnce(new Error("Summary unavailable"));
    render(<CommitmentOverviewCard projectId="proj-1" />);
    expect(await screen.findByText("Summary unavailable")).toBeVisible();
  });
});

describe("CommitmentExtractionPanel", () => {
  it("initiates extraction, displays processing status, polls to completion, and handles failure/retry", async () => {
    const onDone = vi.fn();
    mockedStart.mockResolvedValueOnce(
      sampleRun({ status: "processing", processed_chunks: 1, chunk_count: 2 }),
    );
    mockedRun.mockResolvedValueOnce(
      sampleRun({ status: "completed", processed_chunks: 2, chunk_count: 2, candidate_count: 3 }),
    );

    render(<CommitmentExtractionPanel projectId="proj-1" onExtractionCompleted={onDone} />);
    const extractBtn = await screen.findByRole("button", { name: "Extract commitments (AI)" });
    fireEvent.click(extractBtn);

    expect(await screen.findByText(/Processing commitment extraction via qwen3:4b/)).toBeVisible();
    await waitFor(
      () => {
        expect(screen.getByText(/AI extraction completed: 3 candidate\(s\) extracted\./)).toBeVisible();
      },
      { timeout: 4000 },
    );
    expect(onDone).toHaveBeenCalled();

    // Failed run displays error and Retry button
    cleanup();
    mockedRuns.mockResolvedValueOnce([
      sampleRun({
        id: "run-fail",
        status: "failed",
        error: "Local AI service (Ollama) is unreachable.",
        candidate_count: 0,
      }),
    ]);
    mockedStart.mockResolvedValueOnce(
      sampleRun({ id: "run-retry", status: "completed", trigger_type: "retry", candidate_count: 2 }),
    );

    render(<CommitmentExtractionPanel projectId="proj-1" />);
    expect(await screen.findByText("Local AI service (Ollama) is unreachable.")).toBeVisible();
    const retryBtn = screen.getByRole("button", { name: "Retry AI extraction" });
    fireEvent.click(retryBtn);
    expect(
      await screen.findByText("AI extraction complete: 2 candidate(s) ready for review."),
    ).toBeVisible();
  });
});

describe("CommitmentReviewPanel", () => {
  it("renders empty state, search/filter queries, source inspection, inline edit, and review actions", async () => {
    render(<CommitmentReviewPanel projectId="proj-1" />);
    expect(
      await screen.findByText(/No commitments match the current filters/),
    ).toBeVisible();

    cleanup();
    const item = sampleCommitment();
    const detail: CommitmentDetail = {
      ...item,
      ai_extraction_snapshot: { statement: item.statement },
      reviews: [{ id: "rev-1", decision: "approved", status: "completed", comments: "Verified", created_at: "2026-12-30T10:10:00Z" }],
      source_pages: [
        {
          id: "page-1",
          document_id: "doc-1",
          extraction_run_id: "text-run-1",
          page_number: 2,
          source_section: "page",
          source_section_index: 2,
          source_section_ref: "page 2",
          extracted_text: "Condition 4: Plant 5,000 native trees along the northern boundary by 2027.",
          extraction_warning: null,
        },
      ],
    };
    mockedCommitments.mockResolvedValue([item]);
    mockedDetail.mockResolvedValue(detail);
    mockedUpdate.mockResolvedValue({ ...detail, target_quantity: "6000.000000", human_edited: true });
    mockedReview.mockResolvedValue({ ...detail, review_status: "approved" });

    const onUpdated = vi.fn();
    render(<CommitmentReviewPanel projectId="proj-1" onReviewUpdated={onUpdated} />);

    expect(
      await screen.findByText("Plant 5,000 native trees along the northern boundary by 2027."),
    ).toBeVisible();

    // Filter triggers backend search
    fireEvent.change(screen.getByLabelText("Search commitments"), {
      target: { value: "native trees" },
    });
    await waitFor(() => {
      expect(mockedCommitments).toHaveBeenCalledWith(
        "proj-1",
        expect.objectContaining({ search: "native trees" }),
      );
    });

    // Source inspection renders original evidence vs AI extraction
    fireEvent.click(screen.getByRole("button", { name: "Inspect source" }));
    expect(await screen.findByText("Original extracted source text (Evidence)")).toBeVisible();
    expect(screen.getByText(/Condition 4: Plant 5,000 native trees/)).toBeVisible();

    // Inline editing saves changes while preserving AI baseline
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText("Target quantity"), {
      target: { value: "6000" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => {
      expect(mockedUpdate).toHaveBeenCalledWith(
        "comm-1",
        expect.objectContaining({ target_quantity: 6000 }),
      );
    });
    expect(await screen.findByText(/Original AI extraction remains preserved/)).toBeVisible();

    // Approve / Reject / Needs correction actions
    fireEvent.change(
      screen.getByLabelText("Review note for Plant 5,000 native trees along the northern boundary by 2027."),
      { target: { value: "Confirmed against EC letter" } },
    );
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => {
      expect(mockedReview).toHaveBeenCalledWith("comm-1", {
        decision: "approved",
        comments: "Confirmed against EC letter",
      });
    });

    fireEvent.click(screen.getByRole("button", { name: "Reject" }));
    await waitFor(() => {
      expect(mockedReview).toHaveBeenCalledWith("comm-1", {
        decision: "rejected",
        comments: "Confirmed against EC letter",
      });
    });
    expect(onUpdated).toHaveBeenCalled();

    // API failure renders user-friendly error
    mockedReview.mockRejectedValueOnce(new Error("Server error 500"));
    fireEvent.click(screen.getByRole("button", { name: "Needs correction" }));
    expect(await screen.findByText("Server error 500")).toBeVisible();
  });
});
