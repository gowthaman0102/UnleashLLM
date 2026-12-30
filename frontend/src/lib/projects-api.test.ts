import { afterEach, describe, expect, it, vi } from "vitest";

import { createProject, fetchProjects } from "@/lib/api";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("project API client", () => {
  it("fetches project list with search and status", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => [],
    });
    vi.stubGlobal("fetch", fetchMock);
    await fetchProjects("mining", "active");
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/projects?search=mining&status=active",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
  });

  it("creates project with JSON body", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ id: "project-id" }),
    });
    vi.stubGlobal("fetch", fetchMock);
    await createProject({
      name: "Synthetic project",
      project_type: "Mining",
      proponent: "Synthetic proponent",
      location: "Synthetic location",
    });
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/projects",
      expect.objectContaining({
        method: "POST",
        headers: expect.objectContaining({
          "Content-Type": "application/json",
        }),
      }),
    );
  });
});
