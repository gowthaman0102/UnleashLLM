import { afterEach, describe, expect, it, vi } from "vitest";

import {
  fetchDatabaseHealth,
  fetchLiveHealth,
  getApiBaseUrl,
} from "@/lib/api";

afterEach(() => {
  vi.unstubAllGlobals();
  delete process.env.NEXT_PUBLIC_API_BASE_URL;
});

describe("frontend API client", () => {
  it("uses the configured API base URL", () => {
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://api.example.test/";
    expect(getApiBaseUrl()).toBe("http://api.example.test");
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
});
