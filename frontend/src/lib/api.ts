import type {
  DatabaseHealthResponse,
  LiveHealthResponse,
} from "@/types/health";
import type {
  Project,
  ProjectCreate,
  ProjectUpdate,
  ProjectStatus,
} from "@/types/project";
import type {
  DocumentMetadataUpdatePayload,
  DocumentPage,
  DocumentRole,
  DocumentUploadMetadata,
  ExtractionRun,
  ProjectDocument,
} from "@/types/document";
import type {
  Commitment,
  CommitmentDetail,
  CommitmentExtractionRun,
  CommitmentFilterParams,
  CommitmentReviewPayload,
  CommitmentUpdatePayload,
  LLMHealthResponse,
  ProjectCommitmentSummary,
} from "@/types/commitment";
import type {
  EvidenceAssessment,
  EvidenceAssessmentCreatePayload,
  EvidenceDetail,
  EvidenceExtractionRun,
  EvidenceFilterParams,
  EvidenceItem,
  EvidenceReviewPayload,
  EvidenceUpdatePayload,
} from "@/types/evidence";

const DEFAULT_API_BASE_URL = "http://localhost:8000";

export function getApiBaseUrl(): string {
  return (
    process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ??
    DEFAULT_API_BASE_URL
  );
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    ...options,
    headers: {
      Accept: "application/json",
      ...options.headers,
    },
  });
  if (!response.ok) {
    let message = `API request failed with status ${response.status}`;
    if (typeof response.json === "function") {
      try {
        const body = (await response.json()) as {
          error?: { message?: string };
          detail?: string | { message?: string };
        };
        if (body?.error?.message) {
          message = body.error.message;
        } else if (typeof body?.detail === "string") {
          message = body.detail;
        } else if (
          body?.detail &&
          typeof body.detail === "object" &&
          body.detail.message
        ) {
          message = body.detail.message;
        }
      } catch {
        // Ignore parse failures on non-JSON error payloads
      }
    }
    throw new Error(message);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

async function fetchJson<T>(path: string): Promise<T> {
  return apiRequest<T>(path);
}

export function fetchLiveHealth(): Promise<LiveHealthResponse> {
  return fetchJson<LiveHealthResponse>("/api/v1/health/live");
}

export function fetchDatabaseHealth(): Promise<DatabaseHealthResponse> {
  return fetchJson<DatabaseHealthResponse>("/api/v1/health");
}

export function fetchProjects(
  search?: string,
  status?: ProjectStatus,
): Promise<Project[]> {
  const params = new URLSearchParams();
  if (search) params.set("search", search);
  if (status) params.set("status", status);
  const query = params.toString();
  return fetchJson<Project[]>(`/api/v1/projects${query ? `?${query}` : ""}`);
}

export function createProject(data: ProjectCreate): Promise<Project> {
  return apiRequest<Project>("/api/v1/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function fetchProject(id: string): Promise<Project> {
  return fetchJson<Project>(`/api/v1/projects/${id}`);
}

export function updateProject(
  id: string,
  data: ProjectUpdate,
): Promise<Project> {
  return apiRequest<Project>(`/api/v1/projects/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export async function deleteProject(id: string): Promise<void> {
  await apiRequest<void>(`/api/v1/projects/${id}`, { method: "DELETE" });
}

export function fetchProjectDocuments(
  projectId: string,
  documentRole?: DocumentRole,
): Promise<ProjectDocument[]> {
  const query = documentRole
    ? `?document_role=${encodeURIComponent(documentRole)}`
    : "";
  return fetchJson<ProjectDocument[]>(
    `/api/v1/projects/${projectId}/documents${query}`,
  );
}

export async function uploadProjectDocument(
  projectId: string,
  file: File,
  metadata?: DocumentUploadMetadata,
): Promise<ProjectDocument> {
  const form = new FormData();
  form.append("file", file);
  if (metadata?.document_role) {
    form.append("document_role", metadata.document_role);
  }
  if (metadata?.document_date) {
    form.append("document_date", metadata.document_date);
  }
  if (metadata?.reporting_period_start) {
    form.append("reporting_period_start", metadata.reporting_period_start);
  }
  if (metadata?.reporting_period_end) {
    form.append("reporting_period_end", metadata.reporting_period_end);
  }
  if (metadata?.description) {
    form.append("description", metadata.description);
  }
  return apiRequest<ProjectDocument>(
    `/api/v1/projects/${projectId}/documents`,
    { method: "POST", body: form },
  );
}

export function updateDocumentMetadata(
  documentId: string,
  data: DocumentMetadataUpdatePayload,
): Promise<ProjectDocument> {
  return apiRequest<ProjectDocument>(
    `/api/v1/documents/${documentId}/metadata`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    },
  );
}

export async function deleteProjectDocument(documentId: string): Promise<void> {
  await apiRequest<void>(`/api/v1/documents/${documentId}`, {
    method: "DELETE",
  });
}

export function extractDocument(
  documentId: string,
  reextract = false,
): Promise<ExtractionRun> {
  return apiRequest<ExtractionRun>(
    `/api/v1/documents/${documentId}/extract${reextract ? "?reextract=true" : ""}`,
    { method: "POST" },
  );
}

export function fetchDocumentPages(documentId: string): Promise<DocumentPage[]> {
  return fetchJson<DocumentPage[]>(
    `/api/v1/documents/${documentId}/pages`,
  );
}

export function fetchExtractionRuns(documentId: string): Promise<ExtractionRun[]> {
  return fetchJson<ExtractionRun[]>(
    `/api/v1/documents/${documentId}/extraction-runs`,
  );
}

export function fetchExtractionRunPages(
  documentId: string,
  runId: string,
): Promise<DocumentPage[]> {
  return fetchJson<DocumentPage[]>(
    `/api/v1/documents/${documentId}/extraction-runs/${runId}/pages`,
  );
}

export function fetchLlmHealth(): Promise<LLMHealthResponse> {
  return fetchJson<LLMHealthResponse>("/api/v1/health/llm");
}

export function startCommitmentExtraction(
  documentId: string,
  reextract = false,
): Promise<CommitmentExtractionRun> {
  return apiRequest<CommitmentExtractionRun>(
    `/api/v1/documents/${documentId}/commitments/extract${reextract ? "?reextract=true" : ""}`,
    { method: "POST" },
  );
}

export function fetchCommitmentExtractionRuns(
  documentId: string,
): Promise<CommitmentExtractionRun[]> {
  return fetchJson<CommitmentExtractionRun[]>(
    `/api/v1/documents/${documentId}/commitment-extraction-runs`,
  );
}

export function fetchCommitmentExtractionRun(
  documentId: string,
  runId: string,
): Promise<CommitmentExtractionRun> {
  return fetchJson<CommitmentExtractionRun>(
    `/api/v1/documents/${documentId}/commitment-extraction-runs/${runId}`,
  );
}

export function fetchDocumentCommitments(
  documentId: string,
): Promise<Commitment[]> {
  return fetchJson<Commitment[]>(
    `/api/v1/documents/${documentId}/commitments`,
  );
}

export function fetchProjectCommitments(
  projectId: string,
  filters: CommitmentFilterParams = {},
): Promise<Commitment[]> {
  const params = new URLSearchParams();
  if (filters.search) params.set("search", filters.search);
  if (filters.category) params.set("category", filters.category);
  if (filters.review_status) params.set("review_status", filters.review_status);
  if (filters.responsible_entity)
    params.set("responsible_entity", filters.responsible_entity);
  if (filters.location) params.set("location", filters.location);
  if (filters.deadline_before)
    params.set("deadline_before", filters.deadline_before);
  if (filters.deadline_after) params.set("deadline_after", filters.deadline_after);
  if (filters.document_id) params.set("document_id", filters.document_id);
  if (filters.include_superseded) params.set("include_superseded", "true");
  const query = params.toString();
  return fetchJson<Commitment[]>(
    `/api/v1/projects/${projectId}/commitments${query ? `?${query}` : ""}`,
  );
}

export function fetchProjectCommitmentSummary(
  projectId: string,
): Promise<ProjectCommitmentSummary> {
  return fetchJson<ProjectCommitmentSummary>(
    `/api/v1/projects/${projectId}/commitments/summary`,
  );
}

export function fetchCommitmentDetail(
  commitmentId: string,
): Promise<CommitmentDetail> {
  return fetchJson<CommitmentDetail>(`/api/v1/commitments/${commitmentId}`);
}

export function updateCommitment(
  commitmentId: string,
  data: CommitmentUpdatePayload,
): Promise<CommitmentDetail> {
  return apiRequest<CommitmentDetail>(`/api/v1/commitments/${commitmentId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function reviewCommitment(
  commitmentId: string,
  data: CommitmentReviewPayload,
): Promise<CommitmentDetail> {
  return apiRequest<CommitmentDetail>(
    `/api/v1/commitments/${commitmentId}/review`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    },
  );
}

export function startEvidenceExtraction(
  documentId: string,
  reextract = false,
): Promise<EvidenceExtractionRun> {
  return apiRequest<EvidenceExtractionRun>(
    `/api/v1/documents/${documentId}/evidence/extract${reextract ? "?reextract=true" : ""}`,
    { method: "POST" },
  );
}

export function fetchEvidenceExtractionRuns(
  documentId: string,
): Promise<EvidenceExtractionRun[]> {
  return fetchJson<EvidenceExtractionRun[]>(
    `/api/v1/documents/${documentId}/evidence-extraction-runs`,
  );
}

export function fetchEvidenceExtractionRun(
  documentId: string,
  runId: string,
): Promise<EvidenceExtractionRun> {
  return fetchJson<EvidenceExtractionRun>(
    `/api/v1/documents/${documentId}/evidence-extraction-runs/${runId}`,
  );
}

export function fetchDocumentEvidence(
  documentId: string,
): Promise<EvidenceItem[]> {
  return fetchJson<EvidenceItem[]>(
    `/api/v1/documents/${documentId}/evidence`,
  );
}

export function fetchProjectEvidence(
  projectId: string,
  filters: EvidenceFilterParams = {},
): Promise<EvidenceItem[]> {
  const params = new URLSearchParams();
  if (filters.search) params.set("search", filters.search);
  if (filters.category) params.set("category", filters.category);
  if (filters.review_status) params.set("review_status", filters.review_status);
  if (filters.evidence_tier) params.set("evidence_tier", filters.evidence_tier);
  if (filters.reporting_period_start) {
    params.set("reporting_period_start", filters.reporting_period_start);
  }
  if (filters.reporting_period_end) {
    params.set("reporting_period_end", filters.reporting_period_end);
  }
  if (filters.document_id) params.set("document_id", filters.document_id);
  if (filters.include_superseded) params.set("include_superseded", "true");
  const query = params.toString();
  return fetchJson<EvidenceItem[]>(
    `/api/v1/projects/${projectId}/evidence${query ? `?${query}` : ""}`,
  );
}

export function fetchEvidenceDetail(
  evidenceId: string,
): Promise<EvidenceDetail> {
  return fetchJson<EvidenceDetail>(`/api/v1/evidence/${evidenceId}`);
}

export function updateEvidence(
  evidenceId: string,
  data: EvidenceUpdatePayload,
): Promise<EvidenceDetail> {
  return apiRequest<EvidenceDetail>(`/api/v1/evidence/${evidenceId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function createEvidenceAssessment(
  evidenceId: string,
  data: EvidenceAssessmentCreatePayload,
): Promise<EvidenceAssessment> {
  return apiRequest<EvidenceAssessment>(
    `/api/v1/evidence/${evidenceId}/assessments`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    },
  );
}

export function reviewEvidence(
  evidenceId: string,
  data: EvidenceReviewPayload,
): Promise<EvidenceDetail> {
  return apiRequest<EvidenceDetail>(`/api/v1/evidence/${evidenceId}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function reviewEvidenceAssessment(
  assessmentId: string,
  data: EvidenceReviewPayload,
): Promise<EvidenceAssessment> {
  return apiRequest<EvidenceAssessment>(
    `/api/v1/assessments/${assessmentId}/review`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    },
  );
}
