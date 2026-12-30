import type {
  DatabaseHealthResponse,
  LiveHealthResponse,
} from "@/types/health";

const DEFAULT_API_BASE_URL = "http://localhost:8000";

export function getApiBaseUrl(): string {
  return (
    process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ??
    DEFAULT_API_BASE_URL
  );
}

async function fetchJson<T>(path: string): Promise<T> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    throw new Error(`API request failed with status ${response.status}`);
  }
  return (await response.json()) as T;
}

export function fetchLiveHealth(): Promise<LiveHealthResponse> {
  return fetchJson<LiveHealthResponse>("/api/v1/health/live");
}

export function fetchDatabaseHealth(): Promise<DatabaseHealthResponse> {
  return fetchJson<DatabaseHealthResponse>("/api/v1/health");
}
