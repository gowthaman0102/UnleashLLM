import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectAccountabilityWorkspace } from "@/components/project-accountability-workspace";
import {
  createAmendment,
  createManualMatch,
  fetchAccountabilityRun,
  fetchAccountabilityRuns,
  fetchProjectAccountabilityDashboard,
  fetchProjectAmendments,
  fetchProjectCommitments,
  fetchProjectEvidence,
  fetchProjectFindings,
  fetchProjectMatches,
  fetchUnmatchedCommitments,
  reviewAmendment,
  reviewFinding,
  reviewMatch,
  startAccountabilityAnalysis,
} from "@/lib/api";

vi.mock("@/lib/api", () => ({
  fetchProjectAccountabilityDashboard: vi.fn(),
  fetchAccountabilityRuns: vi.fn(),
  fetchAccountabilityRun: vi.fn(),
  startAccountabilityAnalysis: vi.fn(),
  fetchProjectMatches: vi.fn(),
  createManualMatch: vi.fn(),
  reviewMatch: vi.fn(),
  fetchUnmatchedCommitments: vi.fn(),
  fetchProjectCommitments: vi.fn(),
  fetchProjectEvidence: vi.fn(),
  fetchProjectFindings: vi.fn(),
  reviewFinding: vi.fn(),
  fetchProjectAmendments: vi.fn(),
  createAmendment: vi.fn(),
  reviewAmendment: vi.fn(),
}));

const mockedDashboard = vi.mocked(fetchProjectAccountabilityDashboard);
const mockedRuns = vi.mocked(fetchAccountabilityRuns);
const mockedRun = vi.mocked(fetchAccountabilityRun);
const mockedStart = vi.mocked(startAccountabilityAnalysis);
const mockedMatches = vi.mocked(fetchProjectMatches);
const mockedManualMatch = vi.mocked(createManualMatch);
const mockedReviewMatch = vi.mocked(reviewMatch);
const mockedUnmatched = vi.mocked(fetchUnmatchedCommitments);
const mockedCommitments = vi.mocked(fetchProjectCommitments);
const mockedEvidence = vi.mocked(fetchProjectEvidence);
const mockedFindings = vi.mocked(fetchProjectFindings);
const mockedReviewFinding = vi.mocked(reviewFinding);
const mockedAmendments = vi.mocked(fetchProjectAmendments);
const mockedCreateAmendment = vi.mocked(createAmendment);
const mockedReviewAmendment = vi.mocked(reviewAmendment);

const sampleDashboard = {
  project_id: "proj-1",
  approved_commitments: 2,
  pending_commitments: 0,
  evidence_total: 1,
  evidence_verified: 0,
  evidence_unverified: 1,
  commitments_awaiting_evidence: 1,
  matched_commitments: 1,
  pending_human_reviews: 2,
  potential_discrepancies: 1,
  confirmed_discrepancies: 0,
  missed_reporting_periods_total: 1,
  amendments_pending: 1,
  reassessment_needed: true,
  reassessment_reason: "New Q2 evidence extracted after latest analysis.",
  latest_analysis_run: null,
  indicator_breakdown: {
    no_evidence_submitted: 1,
    evidence_submitted_unreviewed: 0,
    evidence_verified: 0,
    potential_discrepancy_identified: 1,
    discrepancy_confirmed: 0,
  },
  matrix: [
    {
      commitment_id: "c-1",
      statement: "Plant 5000 trees by 2026-03-31.",
      category: "afforestation_and_greenbelt",
      responsible_entity: "EcoBuild Ltd",
      target_quantity: "5000",
      unit: "trees",
      original_deadline: "2026-03-31",
      effective_target_quantity: "5000",
      effective_unit: "trees",
      effective_deadline: "2026-03-31",
      frequency: null,
      document_id: "doc-1",
      document_filename: "clearance.txt",
      source_section_ref: "section 1",
      indicator_status: "potential_discrepancy_identified" as const,
      indicator_label: "Potential discrepancy identified (needs review)",
      matched_evidence_count: 1,
      verified_evidence_count: 0,
      unreviewed_evidence_count: 1,
      pending_match_reviews: 1,
      potential_findings_count: 1,
      confirmed_findings_count: 0,
      missed_periodic_reports_count: 0,
      authorized_amendments_count: 0,
      unverified_amendments_count: 1,
    },
  ],
  timeline: [
    {
      event_type: "finding_detected",
      timestamp: "2026-12-30T10:00:00Z",
      title: "quantity shortfall (potential discrepancy)",
      summary: "Reported 1400 trees vs 5000 target.",
      status: "pending_review",
      document_id: "doc-ev-1",
      document_filename: "q1_report.txt",
      commitment_id: "c-1",
      evidence_id: "ev-1",
      finding_id: "f-1",
      amendment_id: null,
    },
  ],
};

const sampleMatch = {
  id: "m-1",
  project_id: "proj-1",
  commitment_id: "c-1",
  evidence_id: "ev-1",
  analysis_run_id: "run-1",
  match_status: "partial_support",
  match_score: "0.7500",
  matched_dimensions: { category_match: true },
  mismatch_reasons: ["evidence_pending_human_verification"],
  explanation: "Partially supports afforestation commitment.",
  source_citations: [],
  created_by_mode: "ai_assisted",
  is_active: true,
  review_status: "pending_review",
  reviewed_at: null,
  reviewer_notes: null,
  commitment_statement: "Plant 5000 trees by 2026-03-31.",
  commitment_category: "afforestation_and_greenbelt",
  commitment_target_quantity: "5000",
  commitment_unit: "trees",
  commitment_deadline: "2026-03-31",
  evidence_title: "Q1 tree count",
  evidence_tier: "evidence_submitted",
  evidence_measured_value: "1400",
  evidence_unit: "trees",
  evidence_date: "2026-03-20",
  evidence_document_id: "doc-ev-1",
  evidence_document_filename: "q1_report.txt",
  evidence_source_section_ref: "section 1",
  evidence_source_quote: "Planted 1400 trees.",
  created_at: "2026-12-30T00:00:00Z",
  updated_at: "2026-12-30T00:00:00Z",
};

const sampleFinding = {
  id: "f-1",
  project_id: "proj-1",
  commitment_id: "c-1",
  evidence_id: "ev-1",
  match_id: "m-1",
  analysis_run_id: "run-1",
  amendment_id: null,
  finding_type: "quantity_shortfall",
  classification: "potential_drift",
  discrepancy_status: "potential_discrepancy",
  original_statement: "Plant 5000 trees by 2026-03-31.",
  later_statement: "Reported 1400 trees.",
  difference: "Cumulative reported 1400 trees is below target 5000 trees by 3600.",
  explanation: "Interim tally falls below commitment benchmark.",
  expected_value: "5000",
  reported_value: "1400",
  expected_unit: "trees",
  reported_unit: "trees",
  expected_deadline: "2026-03-31",
  reported_date: "2026-03-20",
  deterministic_metrics: { shortfall_abs: "3600" },
  missing_or_contradictory_details: ["quantity_below_target"],
  confidence: "0.93",
  source_citations: [],
  is_active: true,
  review_status: "pending_review",
  reviewed_at: null,
  reviewer_notes: null,
  created_at: "2026-12-30T00:00:00Z",
  updated_at: "2026-12-30T00:00:00Z",
};

const sampleAmendment = {
  id: "am-1",
  project_id: "proj-1",
  commitment_id: "c-1",
  source_document_id: null,
  amendment_title: "Addendum deadline revision",
  amendment_summary: "Extended phase I target to 2026-12-31.",
  amendment_date: "2026-04-01",
  new_target_quantity: "3000",
  new_unit: "trees",
  new_deadline: "2026-12-31",
  new_frequency: null,
  authorization_reference: "SEIAA/2026/01",
  source_page: null,
  source_quote: null,
  source_section_ref: null,
  is_authorized: false,
  review_status: "pending_review",
  reviewed_at: null,
  reviewer_notes: null,
  created_at: "2026-12-30T00:00:00Z",
  updated_at: "2026-12-30T00:00:00Z",
};

beforeEach(() => {
  mockedDashboard.mockReset();
  mockedRuns.mockReset();
  mockedRun.mockReset();
  mockedStart.mockReset();
  mockedMatches.mockReset();
  mockedManualMatch.mockReset();
  mockedReviewMatch.mockReset();
  mockedUnmatched.mockReset();
  mockedCommitments.mockReset();
  mockedEvidence.mockReset();
  mockedFindings.mockReset();
  mockedReviewFinding.mockReset();
  mockedAmendments.mockReset();
  mockedCreateAmendment.mockReset();
  mockedReviewAmendment.mockReset();

  mockedDashboard.mockResolvedValue(sampleDashboard);
  mockedRuns.mockResolvedValue([]);
  mockedMatches.mockResolvedValue([sampleMatch]);
  mockedUnmatched.mockResolvedValue([]);
  mockedCommitments.mockResolvedValue([
    {
      id: "c-1",
      project_id: "proj-1",
      document_id: "doc-1",
      document_filename: "clearance.txt",
      commitment_extraction_run_id: null,
      document_extraction_run_id: null,
      document_page_id: null,
      statement: "Plant 5000 trees by 2026-03-31.",
      normalized_description: null,
      commitment_type: "explicit",
      category: "afforestation_and_greenbelt",
      responsible_entity: "EcoBuild Ltd",
      responsible_department: null,
      target_quantity: "5000",
      unit: "trees",
      original_deadline: "2026-03-31",
      deadline_text: null,
      frequency: null,
      location: null,
      required_activity: null,
      expected_outcome: null,
      source_page: 1,
      source_quote: null,
      source_section_ref: null,
      source_char_start: null,
      source_char_end: null,
      source_references: [],
      ambiguous_or_missing: [],
      validation_flags: [],
      confidence: "0.9",
      ai_raw_statement: null,
      model_name: null,
      prompt_version: null,
      schema_version: null,
      extraction_timestamp: null,
      is_active: true,
      review_status: "approved",
      human_edited: false,
      reviewed_at: null,
      reviewer_notes: null,
      created_at: "2026-12-30T00:00:00Z",
      updated_at: "2026-12-30T00:00:00Z",
    },
  ]);
  mockedEvidence.mockResolvedValue([]);
  mockedFindings.mockResolvedValue([sampleFinding]);
  mockedAmendments.mockResolvedValue([sampleAmendment]);
  mockedStart.mockResolvedValue({
    id: "run-2",
    project_id: "proj-1",
    status: "processing",
    trigger_type: "reassessment",
    model_name: "qwen3:4b",
    prompt_version: "matching-v1",
    schema_version: "matching-schema-v1",
    commitments_analyzed: 1,
    evidence_analyzed: 1,
    matches_created: 1,
    findings_created: 1,
    reassessment_reason: "New Q2 evidence extracted after latest analysis.",
    started_at: "2026-12-30T00:00:00Z",
    completed_at: null,
    error: null,
    error_code: null,
    created_at: "2026-12-30T00:00:00Z",
    updated_at: "2026-12-30T00:00:00Z",
  });
  mockedReviewMatch.mockResolvedValue({
    ...sampleMatch,
    review_status: "approved",
  });
  mockedReviewFinding.mockResolvedValue({
    ...sampleFinding,
    review_status: "approved",
    discrepancy_status: "confirmed_discrepancy",
  });
  mockedReviewAmendment.mockResolvedValue({
    ...sampleAmendment,
    review_status: "approved",
    is_authorized: true,
  });
});

afterEach(() => {
  cleanup();
});

describe("ProjectAccountabilityWorkspace", () => {
  it("displays 5-state dashboard indicators, reassessment banner, match/finding/amendment reviews, and triggers analysis", async () => {
    render(<ProjectAccountabilityWorkspace projectId="proj-1" />);

    expect(
      await screen.findByText(/Project accountability status & evidence coverage/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/No evidence submitted: 1/i)).toBeInTheDocument();
    expect(
      screen.getByText(/Potential discrepancy identified: 1/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/New Q2 evidence extracted after latest analysis/i),
    ).toBeInTheDocument();
    expect(
      screen.getAllByText(/q1_report\.txt/i).length,
    ).toBeGreaterThan(0);

    // Trigger reassessment
    fireEvent.click(
      screen.getByRole("button", { name: "Reassess with new evidence" }),
    );
    expect(
      await screen.findByText(/Reassessment started/i),
    ).toBeInTheDocument();
    expect(mockedStart).toHaveBeenCalledWith(
      "proj-1",
      expect.objectContaining({ reassess: true }),
    );

    // Approve match
    fireEvent.click(
      await screen.findByRole("button", { name: "Approve match" }),
    );
    expect(
      await screen.findByText("Match marked as approved."),
    ).toBeInTheDocument();
    expect(mockedReviewMatch).toHaveBeenCalledWith("m-1", {
      decision: "approved",
      match_status: undefined,
      comments: null,
    });

    // Confirm finding
    fireEvent.click(
      await screen.findByRole("button", { name: "Confirm finding" }),
    );
    expect(
      await screen.findByText("Finding review recorded (approved)."),
    ).toBeInTheDocument();
    expect(mockedReviewFinding).toHaveBeenCalledWith("f-1", {
      decision: "approved",
      comments: null,
    });

    // Authorize amendment
    fireEvent.click(
      await screen.findByRole("button", { name: "Approve & authorize" }),
    );
    expect(
      await screen.findByText(/Amendment verified and formally authorized/i),
    ).toBeInTheDocument();
    expect(mockedReviewAmendment).toHaveBeenCalledWith("am-1", {
      decision: "approved",
      is_authorized: true,
    });
  });

  it("handles API failure gracefully when dashboard load fails", async () => {
    mockedDashboard.mockRejectedValue(
      new Error("Accountability service offline"),
    );
    render(<ProjectAccountabilityWorkspace projectId="proj-1" />);
    expect(
      await screen.findByText("Accountability service offline"),
    ).toBeInTheDocument();
  });
});
