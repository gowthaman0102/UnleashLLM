import type {
  AdminPasswordResetIssue,
  AuthAuditEvent,
  AuthSessionResponse,
  ChangePasswordPayload,
  ForgotPasswordPayload,
  ForgotPasswordResponse,
  LoginPayload,
  PermissionDefinition,
  ProfileUpdatePayload,
  ProjectMember,
  ProjectMemberCreatePayload,
  RegisterPayload,
  ResetPasswordPayload,
  RoleDefinition,
  UserPublic,
  UserSessionInfo,
} from "@/types/auth";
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
const CSRF_COOKIE_NAME = "terratrace_csrf_token";
const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const AUTH_BYPASS_REFRESH_PATHS = new Set([
  "/api/v1/auth/login",
  "/api/v1/auth/register",
  "/api/v1/auth/refresh",
  "/api/v1/auth/logout",
  "/api/v1/auth/forgot-password",
  "/api/v1/auth/reset-password",
]);

let memoryCsrfToken: string | null = null;
let refreshInFlight: Promise<boolean> | null = null;

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export function setMemoryCsrfToken(token: string | null): void {
  memoryCsrfToken = token;
}

function readCookieValue(name: string): string | null {
  if (typeof document === "undefined" || !document.cookie) {
    return null;
  }
  const encodedPrefix = `${name}=`;
  for (const part of document.cookie.split(";")) {
    const trimmed = part.trim();
    if (trimmed.startsWith(encodedPrefix)) {
      return decodeURIComponent(trimmed.slice(encodedPrefix.length));
    }
  }
  return null;
}

function resolveCsrfToken(): string | null {
  return readCookieValue(CSRF_COOKIE_NAME) ?? memoryCsrfToken;
}

function buildHeaders(options: RequestInit): Record<string, string> {
  const merged: Record<string, string> = {
    Accept: "application/json",
  };
  if (options.headers) {
    if (options.headers instanceof Headers) {
      options.headers.forEach((value, key) => {
        merged[key] = value;
      });
    } else if (Array.isArray(options.headers)) {
      for (const [key, value] of options.headers) {
        merged[key] = value;
      }
    } else {
      Object.assign(merged, options.headers);
    }
  }
  const method = (options.method ?? "GET").toUpperCase();
  if (MUTATING_METHODS.has(method)) {
    const csrfToken = resolveCsrfToken();
    if (csrfToken && !merged["X-CSRF-Token"]) {
      merged["X-CSRF-Token"] = csrfToken;
    }
  }
  return merged;
}

async function attemptSilentRefresh(): Promise<boolean> {
  if (typeof fetch !== "function") {
    return false;
  }
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      try {
        const headers: Record<string, string> = { Accept: "application/json" };
        const csrfToken = resolveCsrfToken();
        if (csrfToken) {
          headers["X-CSRF-Token"] = csrfToken;
        }
        const res = await fetch(`${getApiBaseUrl()}/api/v1/auth/refresh`, {
          method: "POST",
          credentials: "include",
          headers,
        });
        if (!res.ok) {
          return false;
        }
        const body = (await res.json()) as Partial<AuthSessionResponse>;
        if (body?.csrf_token) {
          memoryCsrfToken = body.csrf_token;
        }
        return true;
      } catch {
        return false;
      } finally {
        refreshInFlight = null;
      }
    })();
  }
  return refreshInFlight;
}

function notifyAuthExpired(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("terratrace:auth-expired"));
  }
}

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL;
  if (configured !== undefined) {
    return configured.replace(/\/$/, "");
  }
  if (
    typeof window !== "undefined" &&
    process.env.NODE_ENV === "production"
  ) {
    return "";
  }
  return DEFAULT_API_BASE_URL;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  allowRetry = true,
): Promise<T> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    ...options,
    credentials: options.credentials ?? "include",
    headers: buildHeaders(options),
  });

  if (
    response.status === 401 &&
    allowRetry &&
    !AUTH_BYPASS_REFRESH_PATHS.has(path)
  ) {
    const refreshed = await attemptSilentRefresh();
    if (refreshed) {
      return apiRequest<T>(path, options, false);
    }
    if (path !== "/api/v1/auth/me") {
      notifyAuthExpired();
    }
  }

  if (!response.ok) {
    let message = `API request failed with status ${response.status}`;
    let errorCode: string | undefined;
    if (typeof response.json === "function") {
      try {
        const body = (await response.json()) as {
          error?: { code?: string; message?: string };
          detail?: string | { code?: string; message?: string };
        };
        if (body?.error?.message) {
          message = body.error.message;
          errorCode = body.error.code;
        } else if (typeof body?.detail === "string") {
          message = body.detail;
        } else if (
          body?.detail &&
          typeof body.detail === "object" &&
          body.detail.message
        ) {
          message = body.detail.message;
          errorCode = body.detail.code;
        }
      } catch {
        // Ignore parse failures on non-JSON error payloads
      }
    }
    throw new ApiError(message, response.status, errorCode);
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

export function getDocumentDownloadUrl(documentId: string): string {
  return `${getApiBaseUrl()}/api/v1/documents/${documentId}/download`;
}

export function registerAccount(data: RegisterPayload): Promise<UserPublic> {
  return apiRequest<UserPublic>("/api/v1/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export async function loginAccount(
  data: LoginPayload,
): Promise<AuthSessionResponse> {
  const res = await apiRequest<AuthSessionResponse>("/api/v1/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  setMemoryCsrfToken(res.csrf_token);
  return res;
}

export async function refreshSession(): Promise<AuthSessionResponse> {
  const res = await apiRequest<AuthSessionResponse>("/api/v1/auth/refresh", {
    method: "POST",
  });
  setMemoryCsrfToken(res.csrf_token);
  return res;
}

export async function logoutAccount(): Promise<void> {
  try {
    await apiRequest<void>("/api/v1/auth/logout", { method: "POST" });
  } finally {
    setMemoryCsrfToken(null);
  }
}

export function fetchCurrentUser(): Promise<UserPublic> {
  return fetchJson<UserPublic>("/api/v1/auth/me");
}

export function updateCurrentProfile(
  data: ProfileUpdatePayload,
): Promise<UserPublic> {
  return apiRequest<UserPublic>("/api/v1/auth/me", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export async function changeOwnPassword(
  data: ChangePasswordPayload,
): Promise<AuthSessionResponse> {
  const res = await apiRequest<AuthSessionResponse>(
    "/api/v1/auth/change-password",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    },
  );
  setMemoryCsrfToken(res.csrf_token);
  return res;
}

export function requestPasswordReset(
  data: ForgotPasswordPayload,
): Promise<ForgotPasswordResponse> {
  return apiRequest<ForgotPasswordResponse>("/api/v1/auth/forgot-password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function resetPasswordWithToken(
  data: ResetPasswordPayload,
): Promise<void> {
  return apiRequest<void>("/api/v1/auth/reset-password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function fetchOwnSessions(): Promise<UserSessionInfo[]> {
  return fetchJson<UserSessionInfo[]>("/api/v1/auth/sessions");
}

export function revokeOwnSession(sessionId: string): Promise<UserSessionInfo> {
  return apiRequest<UserSessionInfo>(
    `/api/v1/auth/sessions/${sessionId}/revoke`,
    { method: "POST" },
  );
}

export function fetchProjectMembers(
  projectId: string,
): Promise<ProjectMember[]> {
  return fetchJson<ProjectMember[]>(`/api/v1/projects/${projectId}/members`);
}

export function assignProjectMember(
  projectId: string,
  data: ProjectMemberCreatePayload,
): Promise<ProjectMember> {
  return apiRequest<ProjectMember>(`/api/v1/projects/${projectId}/members`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function removeProjectMember(
  projectId: string,
  userId: string,
): Promise<void> {
  return apiRequest<void>(`/api/v1/projects/${projectId}/members/${userId}`, {
    method: "DELETE",
  });
}

export function fetchAdminUsers(params?: {
  search?: string;
  role?: string;
  is_active?: boolean;
}): Promise<UserPublic[]> {
  const qs = new URLSearchParams();
  if (params?.search) qs.set("search", params.search);
  if (params?.role) qs.set("role", params.role);
  if (typeof params?.is_active === "boolean") {
    qs.set("is_active", String(params.is_active));
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return fetchJson<UserPublic[]>(`/api/v1/admin/users${suffix}`);
}

export function updateAdminUserRoles(
  userId: string,
  roles: string[],
): Promise<UserPublic> {
  return apiRequest<UserPublic>(`/api/v1/admin/users/${userId}/roles`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ roles }),
  });
}

export function updateAdminUserStatus(
  userId: string,
  isActive: boolean,
  reason?: string,
): Promise<UserPublic> {
  return apiRequest<UserPublic>(`/api/v1/admin/users/${userId}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ is_active: isActive, reason: reason || null }),
  });
}

export function issueAdminUserPasswordReset(
  userId: string,
): Promise<AdminPasswordResetIssue> {
  return apiRequest<AdminPasswordResetIssue>(
    `/api/v1/admin/users/${userId}/password-reset-token`,
    { method: "POST" },
  );
}

export function fetchAdminRoles(): Promise<RoleDefinition[]> {
  return fetchJson<RoleDefinition[]>("/api/v1/admin/roles");
}

export function fetchAdminPermissions(): Promise<PermissionDefinition[]> {
  return fetchJson<PermissionDefinition[]>("/api/v1/admin/permissions");
}

export function fetchAdminSessions(activeOnly = true): Promise<UserSessionInfo[]> {
  return fetchJson<UserSessionInfo[]>(
    `/api/v1/admin/sessions?active_only=${String(activeOnly)}`,
  );
}

export function revokeAdminSession(
  sessionId: string,
): Promise<UserSessionInfo> {
  return apiRequest<UserSessionInfo>(
    `/api/v1/admin/sessions/${sessionId}/revoke`,
    { method: "POST" },
  );
}

export function fetchAdminAuditEvents(params?: {
  event_type?: string;
  outcome?: string;
}): Promise<AuthAuditEvent[]> {
  const qs = new URLSearchParams();
  if (params?.event_type) qs.set("event_type", params.event_type);
  if (params?.outcome) qs.set("outcome", params.outcome);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return fetchJson<AuthAuditEvent[]>(`/api/v1/admin/audit-events${suffix}`);
}
