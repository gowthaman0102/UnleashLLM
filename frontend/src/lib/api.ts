import type {
  AnalyticsFilters,
  PortfolioAnalyticsResponse,
} from "@/types/analytics";
import type {
  EvidenceCoordinatesUpdate,
  GeospatialMapFilters,
  GeospatialMapResponse,
  GeospatialSite,
  GeospatialSiteCreate,
  GeospatialSiteReviewRequest,
  GeospatialSiteUpdate,
} from "@/types/geospatial";
import type {
  DatabaseHealthResponse,
  LiveHealthResponse,
} from "@/types/health";
import type {
  ReportCreateRequest,
  ReportDetail,
  ReportExportFormat,
  ReportFilterParams,
  ReportItem,
  ReportRegenerateRequest,
  ReportStatusView,
} from "@/types/report";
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
import type {
  AccountabilityAnalysisRun,
  AccountabilityFinding,
  CommitmentAmendment,
  CommitmentAmendmentCreatePayload,
  CommitmentAmendmentReviewPayload,
  CommitmentEvidenceMatch,
  FindingReviewPayload,
  GlobalAccountabilitySummary,
  ManualMatchCreatePayload,
  MatchReviewPayload,
  ProjectAccountabilityDashboard,
} from "@/types/accountability";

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

export function startAccountabilityAnalysis(
  projectId: string,
  options: { reassess?: boolean; reassessment_reason?: string | null } = {},
): Promise<AccountabilityAnalysisRun> {
  return apiRequest<AccountabilityAnalysisRun>(
    `/api/v1/projects/${projectId}/accountability/analyze${options.reassess ? "?reassess=true" : ""}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(options),
    },
  );
}

export function fetchAccountabilityRuns(
  projectId: string,
): Promise<AccountabilityAnalysisRun[]> {
  return fetchJson<AccountabilityAnalysisRun[]>(
    `/api/v1/projects/${projectId}/accountability-runs`,
  );
}

export function fetchAccountabilityRun(
  projectId: string,
  runId: string,
): Promise<AccountabilityAnalysisRun> {
  return fetchJson<AccountabilityAnalysisRun>(
    `/api/v1/projects/${projectId}/accountability-runs/${runId}`,
  );
}

export function fetchProjectMatches(
  projectId: string,
  filters: {
    commitment_id?: string;
    evidence_id?: string;
    match_status?: string;
    review_status?: string;
  } = {},
): Promise<CommitmentEvidenceMatch[]> {
  const params = new URLSearchParams();
  if (filters.commitment_id) params.set("commitment_id", filters.commitment_id);
  if (filters.evidence_id) params.set("evidence_id", filters.evidence_id);
  if (filters.match_status) params.set("match_status", filters.match_status);
  if (filters.review_status) params.set("review_status", filters.review_status);
  const query = params.toString();
  return fetchJson<CommitmentEvidenceMatch[]>(
    `/api/v1/projects/${projectId}/matches${query ? `?${query}` : ""}`,
  );
}

export function createManualMatch(
  commitmentId: string,
  data: ManualMatchCreatePayload,
): Promise<CommitmentEvidenceMatch> {
  return apiRequest<CommitmentEvidenceMatch>(
    `/api/v1/commitments/${commitmentId}/matches`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    },
  );
}

export function reviewMatch(
  matchId: string,
  data: MatchReviewPayload,
): Promise<CommitmentEvidenceMatch> {
  return apiRequest<CommitmentEvidenceMatch>(`/api/v1/matches/${matchId}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function fetchUnmatchedCommitments(
  projectId: string,
): Promise<Commitment[]> {
  return fetchJson<Commitment[]>(
    `/api/v1/projects/${projectId}/unmatched-commitments`,
  );
}

export function fetchProjectFindings(
  projectId: string,
  filters: {
    finding_type?: string;
    discrepancy_status?: string;
    review_status?: string;
    commitment_id?: string;
  } = {},
): Promise<AccountabilityFinding[]> {
  const params = new URLSearchParams();
  if (filters.finding_type) params.set("finding_type", filters.finding_type);
  if (filters.discrepancy_status) {
    params.set("discrepancy_status", filters.discrepancy_status);
  }
  if (filters.review_status) params.set("review_status", filters.review_status);
  if (filters.commitment_id) params.set("commitment_id", filters.commitment_id);
  const query = params.toString();
  return fetchJson<AccountabilityFinding[]>(
    `/api/v1/projects/${projectId}/findings${query ? `?${query}` : ""}`,
  );
}

export function reviewFinding(
  findingId: string,
  data: FindingReviewPayload,
): Promise<AccountabilityFinding> {
  return apiRequest<AccountabilityFinding>(
    `/api/v1/findings/${findingId}/review`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    },
  );
}

export function fetchProjectAmendments(
  projectId: string,
  commitmentId?: string,
): Promise<CommitmentAmendment[]> {
  const query = commitmentId
    ? `?commitment_id=${encodeURIComponent(commitmentId)}`
    : "";
  return fetchJson<CommitmentAmendment[]>(
    `/api/v1/projects/${projectId}/amendments${query}`,
  );
}

export function createAmendment(
  commitmentId: string,
  data: CommitmentAmendmentCreatePayload,
): Promise<CommitmentAmendment> {
  return apiRequest<CommitmentAmendment>(
    `/api/v1/commitments/${commitmentId}/amendments`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    },
  );
}

export function reviewAmendment(
  amendmentId: string,
  data: CommitmentAmendmentReviewPayload,
): Promise<CommitmentAmendment> {
  return apiRequest<CommitmentAmendment>(
    `/api/v1/amendments/${amendmentId}/review`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    },
  );
}

export function fetchProjectAccountabilityDashboard(
  projectId: string,
): Promise<ProjectAccountabilityDashboard> {
  return fetchJson<ProjectAccountabilityDashboard>(
    `/api/v1/projects/${projectId}/accountability`,
  );
}

export function fetchGlobalAccountabilitySummary(): Promise<GlobalAccountabilitySummary> {
  return fetchJson<GlobalAccountabilitySummary>("/api/v1/accountability/summary");
}

function buildQueryString(
  params: Record<string, string | number | undefined | null>,
): string {
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && String(value).trim() !== "") {
      qs.set(key, String(value));
    }
  }
  const encoded = qs.toString();
  return encoded ? `?${encoded}` : "";
}

export function fetchPortfolioAnalytics(
  filters: AnalyticsFilters = {},
): Promise<PortfolioAnalyticsResponse> {
  return fetchJson<PortfolioAnalyticsResponse>(
    `/api/v1/analytics/overview${buildQueryString(filters)}`,
  );
}

export function fetchProjectAnalytics(
  projectId: string,
  filters: Omit<AnalyticsFilters, "project_id"> = {},
): Promise<PortfolioAnalyticsResponse> {
  return fetchJson<PortfolioAnalyticsResponse>(
    `/api/v1/analytics/projects/${projectId}${buildQueryString(filters)}`,
  );
}

export function fetchGeospatialMap(
  filters: GeospatialMapFilters = {},
): Promise<GeospatialMapResponse> {
  return fetchJson<GeospatialMapResponse>(
    `/api/v1/geospatial/map${buildQueryString(filters)}`,
  );
}

export function fetchProjectSites(projectId: string): Promise<GeospatialSite[]> {
  return fetchJson<GeospatialSite[]>(`/api/v1/projects/${projectId}/sites`);
}

export function createGeospatialSite(
  projectId: string,
  data: GeospatialSiteCreate,
): Promise<GeospatialSite> {
  return apiRequest<GeospatialSite>(`/api/v1/projects/${projectId}/sites`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function updateGeospatialSite(
  siteId: string,
  data: GeospatialSiteUpdate,
): Promise<GeospatialSite> {
  return apiRequest<GeospatialSite>(`/api/v1/geospatial/sites/${siteId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function reviewGeospatialSite(
  siteId: string,
  data: GeospatialSiteReviewRequest,
): Promise<GeospatialSite> {
  return apiRequest<GeospatialSite>(
    `/api/v1/geospatial/sites/${siteId}/review`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    },
  );
}

export async function deleteGeospatialSite(siteId: string): Promise<void> {
  await apiRequest<void>(`/api/v1/geospatial/sites/${siteId}`, {
    method: "DELETE",
  });
}

export function updateEvidenceCoordinates(
  evidenceId: string,
  data: EvidenceCoordinatesUpdate,
): Promise<EvidenceItem> {
  return apiRequest<EvidenceItem>(`/api/v1/evidence/${evidenceId}/coordinates`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function generateReport(data: ReportCreateRequest): Promise<ReportItem> {
  return apiRequest<ReportItem>("/api/v1/reports", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function fetchReports(
  filters: ReportFilterParams = {},
): Promise<ReportItem[]> {
  return fetchJson<ReportItem[]>(
    `/api/v1/reports${buildQueryString(filters)}`,
  );
}

export function fetchReportDetail(reportId: string): Promise<ReportDetail> {
  return fetchJson<ReportDetail>(`/api/v1/reports/${reportId}`);
}

export function fetchReportStatus(reportId: string): Promise<ReportStatusView> {
  return fetchJson<ReportStatusView>(`/api/v1/reports/${reportId}/status`);
}

export function regenerateReport(
  reportId: string,
  data: ReportRegenerateRequest = {},
): Promise<ReportItem> {
  return apiRequest<ReportItem>(`/api/v1/reports/${reportId}/regenerate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export async function deleteReport(reportId: string): Promise<void> {
  await apiRequest<void>(`/api/v1/reports/${reportId}`, {
    method: "DELETE",
  });
}

export function getReportDownloadUrl(
  reportId: string,
  format: ReportExportFormat,
): string {
  return `${getApiBaseUrl()}/api/v1/reports/${reportId}/download/${format}`;
}
