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
import type { ProjectDocument } from "@/types/document";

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
    throw new Error(`API request failed with status ${response.status}`);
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

export function fetchProjectDocuments(projectId: string): Promise<ProjectDocument[]> {
  return fetchJson<ProjectDocument[]>(
    `/api/v1/projects/${projectId}/documents`,
  );
}

export async function uploadProjectDocument(
  projectId: string,
  file: File,
): Promise<ProjectDocument> {
  const form = new FormData();
  form.append("file", file);
  return apiRequest<ProjectDocument>(
    `/api/v1/projects/${projectId}/documents`,
    { method: "POST", body: form },
  );
}
