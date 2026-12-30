export type DocumentRole =
  | "commitment_source"
  | "evidence_report"
  | "amendment"
  | "general";

export type DocumentStatus =
  | "uploaded"
  | "processing"
  | "processed"
  | "processed_with_warning"
  | "failed";

export type ProjectDocument = {
  id: string;
  project_id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  document_role?: DocumentRole;
  document_date?: string | null;
  reporting_period_start?: string | null;
  reporting_period_end?: string | null;
  description?: string | null;
  status: DocumentStatus;
  extraction_error: string | null;
  extraction_error_code?: string | null;
  is_locked?: boolean;
  lock_reason?: string | null;
  created_at: string;
  updated_at: string;
};

export type DocumentUploadMetadata = {
  document_role?: DocumentRole;
  document_date?: string;
  reporting_period_start?: string;
  reporting_period_end?: string;
  description?: string;
};

export type DocumentMetadataUpdatePayload = {
  document_role?: DocumentRole;
  document_date?: string | null;
  reporting_period_start?: string | null;
  reporting_period_end?: string | null;
  description?: string | null;
};

export type DocumentPage = {
  id: string;
  document_id: string;
  extraction_run_id: string | null;
  page_number: number;
  extracted_text: string;
  extraction_method: string;
  extraction_warning: string | null;
  source_section: string | null;
  source_section_index: number | null;
  extraction_timestamp: string | null;
  extraction_method_version: string | null;
  created_at: string;
};

export type ExtractionRun = {
  id: string;
  document_id: string;
  status: string;
  extraction_method: string;
  method_version: string;
  started_at: string;
  completed_at: string | null;
  error: string | null;
  trigger_type: string;
  created_at: string;
  updated_at: string;
};
