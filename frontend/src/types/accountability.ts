export type ReviewDecision = "approved" | "rejected" | "needs_correction";

export type MatchStatus =
  | "supports"
  | "partial_support"
  | "contradicts"
  | "insufficient_evidence"
  | "unrelated";

export type DiscrepancyStatus =
  | "no_discrepancy"
  | "potential_discrepancy"
  | "confirmed_discrepancy"
  | "dismissed";

export type AccountabilityIndicatorStatus =
  | "no_evidence_submitted"
  | "evidence_submitted_unreviewed"
  | "evidence_verified"
  | "potential_discrepancy_identified"
  | "discrepancy_confirmed";

export type AccountabilityAnalysisRun = {
  id: string;
  project_id: string;
  status: "processing" | "completed" | "partial_completed" | "failed" | string;
  trigger_type: "manual" | "retry" | "reassessment" | string;
  model_name: string;
  prompt_version: string;
  schema_version: string;
  commitments_analyzed: number;
  evidence_analyzed: number;
  matches_created: number;
  findings_created: number;
  reassessment_reason: string | null;
  started_at: string;
  completed_at: string | null;
  error: string | null;
  error_code: string | null;
  created_at: string;
  updated_at: string;
};

export type CommitmentEvidenceMatch = {
  id: string;
  project_id: string;
  commitment_id: string;
  evidence_id: string;
  analysis_run_id: string | null;
  match_status: MatchStatus | string;
  match_score: string | null;
  matched_dimensions: Record<string, unknown>;
  mismatch_reasons: string[];
  explanation: string | null;
  source_citations: Record<string, unknown>[];
  created_by_mode: "ai_assisted" | "manual" | string;
  is_active: boolean;
  review_status: string;
  reviewed_at: string | null;
  reviewer_notes: string | null;
  commitment_statement: string | null;
  commitment_category: string | null;
  commitment_target_quantity: string | null;
  commitment_unit: string | null;
  commitment_deadline: string | null;
  evidence_title: string | null;
  evidence_tier: string | null;
  evidence_measured_value: string | null;
  evidence_unit: string | null;
  evidence_date: string | null;
  evidence_document_id: string | null;
  evidence_document_filename: string | null;
  evidence_source_section_ref: string | null;
  evidence_source_quote: string | null;
  created_at: string;
  updated_at: string;
};

export type CommitmentAmendment = {
  id: string;
  project_id: string;
  commitment_id: string;
  source_document_id: string | null;
  amendment_title: string;
  amendment_summary: string;
  amendment_date: string | null;
  new_target_quantity: string | null;
  new_unit: string | null;
  new_deadline: string | null;
  new_frequency: string | null;
  authorization_reference: string | null;
  source_page: number | null;
  source_quote: string | null;
  source_section_ref: string | null;
  is_authorized: boolean;
  review_status: string;
  reviewed_at: string | null;
  reviewer_notes: string | null;
  created_at: string;
  updated_at: string;
};

export type AccountabilityFinding = {
  id: string;
  project_id: string;
  commitment_id: string;
  evidence_id: string | null;
  match_id: string | null;
  analysis_run_id: string | null;
  amendment_id: string | null;
  finding_type: string;
  classification: string;
  discrepancy_status: DiscrepancyStatus | string;
  original_statement: string;
  later_statement: string;
  difference: string;
  explanation: string;
  expected_value: string | null;
  reported_value: string | null;
  expected_unit: string | null;
  reported_unit: string | null;
  expected_deadline: string | null;
  reported_date: string | null;
  deterministic_metrics: Record<string, unknown>;
  missing_or_contradictory_details: string[];
  confidence: string | null;
  source_citations: Record<string, unknown>[];
  is_active: boolean;
  review_status: string;
  reviewed_at: string | null;
  reviewer_notes: string | null;
  created_at: string;
  updated_at: string;
};

export type CommitmentAccountabilityRow = {
  commitment_id: string;
  statement: string;
  category: string | null;
  responsible_entity: string | null;
  target_quantity: string | null;
  unit: string | null;
  original_deadline: string | null;
  effective_target_quantity: string | null;
  effective_unit: string | null;
  effective_deadline: string | null;
  frequency: string | null;
  document_id: string | null;
  document_filename: string | null;
  source_section_ref: string | null;
  indicator_status: AccountabilityIndicatorStatus;
  indicator_label: string;
  matched_evidence_count: number;
  verified_evidence_count: number;
  unreviewed_evidence_count: number;
  pending_match_reviews: number;
  potential_findings_count: number;
  confirmed_findings_count: number;
  missed_periodic_reports_count: number;
  authorized_amendments_count: number;
  unverified_amendments_count: number;
};

export type AccountabilityTimelineEvent = {
  event_type: string;
  timestamp: string;
  title: string;
  summary: string;
  status: string | null;
  document_id: string | null;
  document_filename: string | null;
  commitment_id: string | null;
  evidence_id: string | null;
  finding_id: string | null;
  amendment_id: string | null;
};

export type ProjectAccountabilityDashboard = {
  project_id: string;
  approved_commitments: number;
  pending_commitments: number;
  evidence_total: number;
  evidence_verified: number;
  evidence_unverified: number;
  commitments_awaiting_evidence: number;
  matched_commitments: number;
  pending_human_reviews: number;
  potential_discrepancies: number;
  confirmed_discrepancies: number;
  missed_reporting_periods_total: number;
  amendments_pending: number;
  reassessment_needed: boolean;
  reassessment_reason: string | null;
  latest_analysis_run: AccountabilityAnalysisRun | null;
  indicator_breakdown: Record<string, number>;
  matrix: CommitmentAccountabilityRow[];
  timeline: AccountabilityTimelineEvent[];
};

export type GlobalAccountabilitySummary = {
  projects_count: number;
  approved_commitments: number;
  pending_commitments: number;
  evidence_total: number;
  evidence_verified: number;
  commitments_awaiting_evidence: number;
  pending_human_reviews: number;
  potential_discrepancies: number;
  confirmed_discrepancies: number;
  recent_events: AccountabilityTimelineEvent[];
};

export type ManualMatchCreatePayload = {
  evidence_id: string;
  match_status: MatchStatus;
  explanation?: string | null;
  mismatch_reasons?: string[];
};

export type MatchReviewPayload = {
  decision: ReviewDecision;
  match_status?: MatchStatus | null;
  comments?: string | null;
};

export type FindingReviewPayload = {
  decision: ReviewDecision;
  discrepancy_status?: DiscrepancyStatus | null;
  explanation?: string | null;
  comments?: string | null;
};

export type CommitmentAmendmentCreatePayload = {
  amendment_title: string;
  amendment_summary: string;
  source_document_id?: string | null;
  amendment_date?: string | null;
  new_target_quantity?: number | null;
  new_unit?: string | null;
  new_deadline?: string | null;
  new_frequency?: string | null;
  authorization_reference?: string | null;
};

export type CommitmentAmendmentReviewPayload = {
  decision: ReviewDecision;
  is_authorized: boolean;
  comments?: string | null;
};
