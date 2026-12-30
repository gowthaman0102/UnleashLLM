export type ReportType =
  | "project_accountability"
  | "environmental_commitments"
  | "evidence_verification"
  | "promise_drift_discrepancy"
  | "environmental_analytics"
  | "geospatial_project"
  | "comprehensive_project"
  | "portfolio_accountability";

export type ReportLanguage = "en" | "ta";

export type ReportStatus = "processing" | "completed" | "failed";

export type ReportExportFormat = "pdf" | "csv" | "json";

export type ReportCreateRequest = {
  report_type: ReportType;
  project_id?: string | null;
  language: ReportLanguage;
  title?: string | null;
  reporting_period_start?: string | null;
  reporting_period_end?: string | null;
  include_ai_summary: boolean;
};

export type ReportRegenerateRequest = {
  language?: ReportLanguage;
  title?: string | null;
  reporting_period_start?: string | null;
  reporting_period_end?: string | null;
  include_ai_summary?: boolean;
};

export type ReportItem = {
  id: string;
  project_id: string | null;
  project_name: string | null;
  parent_report_id: string | null;
  version: number;
  report_type: ReportType | string;
  language: ReportLanguage | string;
  status: ReportStatus | string;
  title: string;
  reporting_period_start: string | null;
  reporting_period_end: string | null;
  include_ai_summary: boolean;
  ai_summary_status: string | null;
  ai_model_name: string | null;
  executive_summary: string | null;
  pdf_renderer_engine: string | null;
  pdf_size_bytes: number | null;
  pdf_sha256: string | null;
  pdf_page_count: number | null;
  csv_size_bytes: number | null;
  csv_sha256: string | null;
  json_size_bytes: number | null;
  json_sha256: string | null;
  pdf_available: boolean;
  csv_available: boolean;
  json_available: boolean;
  source_summary: Record<string, unknown>;
  error: string | null;
  error_code: string | null;
  started_at: string;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
};

export type ReportDetail = ReportItem & {
  report_snapshot: Record<string, unknown> | null;
};

export type ReportStatusView = {
  id: string;
  project_id: string | null;
  report_type: ReportType | string;
  language: ReportLanguage | string;
  version: number;
  status: ReportStatus | string;
  ai_summary_status: string | null;
  pdf_renderer_engine: string | null;
  pdf_page_count: number | null;
  pdf_available: boolean;
  csv_available: boolean;
  json_available: boolean;
  error: string | null;
  error_code: string | null;
  started_at: string;
  completed_at: string | null;
};

export type ReportFilterParams = {
  project_id?: string;
  report_type?: ReportType | "";
  status?: ReportStatus | "";
  language?: ReportLanguage | "";
  limit?: number;
  offset?: number;
};
