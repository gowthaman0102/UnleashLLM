export type CommitmentReviewStatus =
  | "pending_review"
  | "approved"
  | "rejected"
  | "needs_correction";

export type CommitmentType = "explicit" | "conditional" | "ambiguous";

export type CommitmentSourceReference = {
  document_id: string;
  extraction_run_id: string;
  document_page_id: string;
  page_number: number;
  source_section: string | null;
  source_section_index: number | null;
  source_section_ref: string;
  quote: string;
  char_start: number;
  char_end: number;
};

export type ChunkStatus = {
  chunk_index: number;
  chunk_id: string;
  status: string;
  page_ids?: string[];
  candidate_count?: number;
  error_code?: string | null;
  error_message?: string | null;
};

export type CommitmentExtractionRun = {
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

export type Commitment = {
  id: string;
  project_id: string;
  document_id: string | null;
  document_filename: string | null;
  commitment_extraction_run_id: string | null;
  document_extraction_run_id: string | null;
  document_page_id: string | null;
  statement: string;
  normalized_description: string | null;
  commitment_type: CommitmentType | string | null;
  category: string | null;
  responsible_entity: string | null;
  responsible_department: string | null;
  target_quantity: string | null;
  unit: string | null;
  original_deadline: string | null;
  deadline_text: string | null;
  frequency: string | null;
  location: string | null;
  required_activity: string | null;
  expected_outcome: string | null;
  source_page: number | null;
  source_quote: string | null;
  source_section_ref: string | null;
  source_char_start: number | null;
  source_char_end: number | null;
  source_references: CommitmentSourceReference[];
  ambiguous_or_missing: string[];
  validation_flags: string[];
  confidence: string | null;
  ai_raw_statement: string | null;
  model_name: string | null;
  prompt_version: string | null;
  schema_version: string | null;
  extraction_timestamp: string | null;
  is_active: boolean;
  review_status: CommitmentReviewStatus;
  human_edited: boolean;
  reviewed_at: string | null;
  reviewer_notes: string | null;
  created_at: string;
  updated_at: string;
};

export type ReviewRecord = {
  id: string;
  decision: string;
  status: string;
  comments: string | null;
  created_at: string;
};

export type SourcePageExcerpt = {
  id: string;
  document_id: string;
  extraction_run_id: string | null;
  page_number: number;
  source_section: string | null;
  source_section_index: number | null;
  source_section_ref: string;
  extracted_text: string;
  extraction_warning: string | null;
};

export type CommitmentDetail = Commitment & {
  ai_extraction_snapshot: Record<string, unknown> | null;
  reviews: ReviewRecord[];
  source_pages: SourcePageExcerpt[];
};

export type CommitmentUpdatePayload = {
  statement?: string;
  normalized_description?: string | null;
  commitment_type?: CommitmentType | null;
  category?: string | null;
  responsible_entity?: string | null;
  responsible_department?: string | null;
  target_quantity?: number | null;
  unit?: string | null;
  original_deadline?: string | null;
  deadline_text?: string | null;
  frequency?: string | null;
  location?: string | null;
  required_activity?: string | null;
  expected_outcome?: string | null;
  reviewer_notes?: string | null;
};

export type CommitmentReviewPayload = {
  decision: "approved" | "rejected" | "needs_correction";
  comments?: string | null;
};

export type CommitmentFilterParams = {
  search?: string;
  category?: string;
  review_status?: CommitmentReviewStatus | "";
  responsible_entity?: string;
  location?: string;
  deadline_before?: string;
  deadline_after?: string;
  document_id?: string;
  include_superseded?: boolean;
};

export type ProjectCommitmentSummary = {
  project_id: string;
  total_candidates: number;
  pending_review: number;
  approved: number;
  rejected: number;
  needs_correction: number;
  failed_extraction_jobs: number;
  processing_extraction_jobs: number;
  completed_extraction_jobs: number;
  total_extraction_jobs: number;
  categories: Record<string, number>;
};

export type LLMHealthResponse = {
  status: "healthy" | "degraded";
  application: {
    name: string;
    version: string;
    environment: string;
  };
  llm: {
    status: string;
    provider: string;
    model: string;
    model_available: boolean;
    available_models: string[];
    detail: string;
  };
};
