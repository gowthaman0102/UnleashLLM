import type {
  ChunkStatus,
  CommitmentSourceReference,
  ReviewRecord,
  SourcePageExcerpt,
} from "@/types/commitment";

export type EvidenceReviewStatus =
  | "pending_review"
  | "approved"
  | "rejected"
  | "needs_correction";

export type EvidenceTier =
  | "activity_reported"
  | "evidence_submitted"
  | "outcome_verified";

export type AssessmentLevel =
  | "activity"
  | "output"
  | "outcome"
  | "long_term_impact";

export type EvidenceExtractionRun = {
  id: string;
  document_id: string;
  document_extraction_run_id: string | null;
  status: "processing" | "completed" | "partial_completed" | "failed" | string;
  trigger_type: "manual" | "retry" | "reextract" | string;
  model_name: string;
  prompt_version: string;
  schema_version: string;
  chunk_count: number;
  processed_chunks: number;
  failed_chunks: number;
  candidate_count: number;
  rejected_candidates_count: number;
  deduplicated_count: number;
  chunk_statuses: ChunkStatus[];
  started_at: string;
  completed_at: string | null;
  error: string | null;
  error_code: string | null;
  created_at: string;
  updated_at: string;
};

export type EvidenceAssessment = {
  id: string;
  evidence_id: string;
  commitment_id: string | null;
  assessment_level: AssessmentLevel | string;
  status: string;
  what_it_supports: string | null;
  what_it_does_not_establish: string | null;
  limitations: string | null;
  confidence: string | null;
  review_recommendation: string | null;
  source_citations: Record<string, unknown>[];
  review_status: EvidenceReviewStatus | string;
  reviewed_at: string | null;
  reviewer_notes: string | null;
  created_at: string;
  updated_at: string;
};

export type EvidenceItem = {
  id: string;
  project_id: string;
  commitment_id: string | null;
  source_document_id: string | null;
  source_document_filename: string | null;
  evidence_extraction_run_id: string | null;
  document_extraction_run_id: string | null;
  document_page_id: string | null;
  evidence_type: string;
  evidence_tier: EvidenceTier | string;
  category: string | null;
  title: string;
  description: string | null;
  reported_activity: string | null;
  measured_value: string | null;
  unit: string | null;
  evidence_date: string | null;
  reporting_period_start: string | null;
  reporting_period_end: string | null;
  reporting_period_label: string | null;
  responsible_entity: string | null;
  location: string | null;
  latitude?: string | null;
  longitude?: string | null;
  spatial_precision?: string | null;
  source_page: number | null;
  source_reference: string | null;
  source_quote: string | null;
  source_section_ref: string | null;
  source_char_start: number | null;
  source_char_end: number | null;
  source_references: CommitmentSourceReference[];
  ambiguous_or_missing: string[];
  validation_flags: string[];
  confidence: string | null;
  model_name: string | null;
  prompt_version: string | null;
  schema_version: string | null;
  extraction_timestamp: string | null;
  is_active: boolean;
  review_status: EvidenceReviewStatus | string;
  human_edited: boolean;
  reviewed_at: string | null;
  reviewer_notes: string | null;
  created_at: string;
  updated_at: string;
};

export type EvidenceDetail = EvidenceItem & {
  ai_extraction_snapshot: Record<string, unknown> | null;
  assessments: EvidenceAssessment[];
  reviews: ReviewRecord[];
  source_pages: SourcePageExcerpt[];
};

export type EvidenceFilterParams = {
  search?: string;
  category?: string;
  review_status?: EvidenceReviewStatus | "";
  evidence_tier?: EvidenceTier | "";
  reporting_period_start?: string;
  reporting_period_end?: string;
  document_id?: string;
  include_superseded?: boolean;
};

export type EvidenceUpdatePayload = {
  title?: string;
  description?: string | null;
  reported_activity?: string | null;
  evidence_type?: string | null;
  evidence_tier?: EvidenceTier | null;
  category?: string | null;
  responsible_entity?: string | null;
  measured_value?: number | null;
  unit?: string | null;
  evidence_date?: string | null;
  reporting_period_start?: string | null;
  reporting_period_end?: string | null;
  reporting_period_label?: string | null;
  location?: string | null;
  reviewer_notes?: string | null;
};

export type EvidenceAssessmentCreatePayload = {
  commitment_id?: string | null;
  assessment_level: AssessmentLevel;
  status: string;
  what_it_supports?: string | null;
  what_it_does_not_establish?: string | null;
  limitations?: string | null;
  confidence?: number | null;
  review_recommendation?: string | null;
};

export type EvidenceReviewPayload = {
  decision: "approved" | "rejected" | "needs_correction";
  comments?: string | null;
};
