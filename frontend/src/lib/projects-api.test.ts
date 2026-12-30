import { afterEach, describe, expect, it, vi } from "vitest";

import {
  createProject,
  extractDocument,
  fetchProjectDocuments,
  fetchExtractionRunPages,
  fetchProjects,
  uploadProjectDocument,
} from "@/lib/api";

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

  it("uploads document with multipart form data", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ id: "document-id" }),
    });
    vi.stubGlobal("fetch", fetchMock);
    const file = new File(["hello"], "sample.txt", { type: "text/plain" });
    await uploadProjectDocument("project-id", file);
    const [url, options] = fetchMock.mock.calls[0];
    expect(url).toBe(
      "http://localhost:8000/api/v1/projects/project-id/documents",
    );
    expect(options.method).toBe("POST");
    expect(options.body).toBeInstanceOf(FormData);
  });

  it("fetches project documents", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => [{ id: "document-id" }],
    });
    vi.stubGlobal("fetch", fetchMock);
    await fetchProjectDocuments("project-id");
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/projects/project-id/documents",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
  });

  it("extracts document with explicit re-extraction query", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ id: "run-id" }) });
    vi.stubGlobal("fetch", fetchMock);
    await extractDocument("document-id", true);
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/documents/document-id/extract?reextract=true",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("fetches pages for a specific extraction run", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => [{ id: "page-id", extraction_run_id: "run-id" }],
    });
    vi.stubGlobal("fetch", fetchMock);
    await fetchExtractionRunPages("document-id", "run-id");
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/documents/document-id/extraction-runs/run-id/pages",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
  });
});
