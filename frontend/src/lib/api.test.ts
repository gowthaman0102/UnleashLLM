import { afterEach, describe, expect, it, vi } from "vitest";

import {
  apiRequest,
  fetchDatabaseHealth,
  fetchLiveHealth,
  getApiBaseUrl,
  setMemoryCsrfToken,
} from "@/lib/api";

afterEach(() => {
  vi.unstubAllGlobals();
  setMemoryCsrfToken(null);
  delete process.env.NEXT_PUBLIC_API_BASE_URL;
});

describe("frontend API client", () => {
  it("uses the configured API base URL and supports empty same-origin proxy base URL", () => {
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://api.example.test/";
    expect(getApiBaseUrl()).toBe("http://api.example.test");

    process.env.NEXT_PUBLIC_API_BASE_URL = "";
    expect(getApiBaseUrl()).toBe("");

    process.env.NEXT_PUBLIC_API_BASE_URL = "/";
    expect(getApiBaseUrl()).toBe("");
  });

  it("fetches live health from the backend", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        status: "ok",
        application: {
          name: "TerraTrace AI",
          version: "0.1.0",
          environment: "development",
        },
      }),
    });
    vi.stubGlobal("fetch", fetchMock);
    await fetchLiveHealth();
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/health/live",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
  });

  it("fetches database health from the backend", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        status: "healthy",
        application: {
          name: "TerraTrace AI",
          version: "0.1.0",
          environment: "development",
        },
        database: {
          status: "healthy",
          backend: "postgresql",
          connection_tested: true,
          detail: "SELECT 1 succeeded.",
        },
      }),
    });
    vi.stubGlobal("fetch", fetchMock);
    await fetchDatabaseHealth();
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/health",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
  });

  it("includes credentials and X-CSRF-Token header on state-changing requests and retries once after 401 refresh", async () => {
    setMemoryCsrfToken("csrf-secret-xyz");
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: false,
        status: 401,
        json: async () => ({ error: { message: "Expired access token" } }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ csrf_token: "csrf-rotated-abc" }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ id: "proj-1", name: "Solar Grid" }),
      });

    vi.stubGlobal("fetch", fetchMock);
    const result = await apiRequest<{ id: string }>("/api/v1/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: "Solar Grid" }),
    });

    expect(result.id).toBe("proj-1");
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(fetchMock.mock.calls[0][1]).toMatchObject({
      method: "POST",
      credentials: "include",
      headers: expect.objectContaining({ "X-CSRF-Token": "csrf-secret-xyz" }),
    });
    expect(fetchMock.mock.calls[1][0]).toBe(
      "http://localhost:8000/api/v1/auth/refresh",
    );
    expect(fetchMock.mock.calls[2][1]).toMatchObject({
      method: "POST",
      credentials: "include",
      headers: expect.objectContaining({ "X-CSRF-Token": "csrf-rotated-abc" }),
    });
  });
});
