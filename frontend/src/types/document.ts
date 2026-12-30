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
  status: DocumentStatus;
  extraction_error: string | null;
  created_at: string;
  updated_at: string;
};
