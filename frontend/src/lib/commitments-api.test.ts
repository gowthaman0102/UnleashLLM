import { afterEach, describe, expect, it, vi } from "vitest";

import {
  fetchCommitmentDetail,
  fetchCommitmentExtractionRun,
  fetchCommitmentExtractionRuns,
  fetchDocumentCommitments,
  fetchLlmHealth,
  fetchProjectCommitments,
  fetchProjectCommitmentSummary,
  reviewCommitment,
  startCommitmentExtraction,
  updateCommitment,
} from "@/lib/api";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("commitment API client", () => {
  it("fetches LLM health and project commitment summary", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ status: "healthy" }) })
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ total_candidates: 4 }) });
    vi.stubGlobal("fetch", fetchMock);

    await fetchLlmHealth();
    await fetchProjectCommitmentSummary("proj-1");

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      "http://localhost:8000/api/v1/health/llm",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      "http://localhost:8000/api/v1/projects/proj-1/commitments/summary",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
  });

  it("starts extraction and fetches run history/status", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 202,
      json: async () => ({ id: "run-1", status: "processing" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await startCommitmentExtraction("doc-1", true);
    await fetchCommitmentExtractionRuns("doc-1");
    await fetchCommitmentExtractionRun("doc-1", "run-1");
    await fetchDocumentCommitments("doc-1");

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      "http://localhost:8000/api/v1/documents/doc-1/commitments/extract?reextract=true",
      expect.objectContaining({ method: "POST" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      "http://localhost:8000/api/v1/documents/doc-1/commitment-extraction-runs",
      expect.anything(),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      3,
      "http://localhost:8000/api/v1/documents/doc-1/commitment-extraction-runs/run-1",
      expect.anything(),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      4,
      "http://localhost:8000/api/v1/documents/doc-1/commitments",
      expect.anything(),
    );
  });

  it("builds filtered project commitment query and submits edits/reviews", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({}),
    });
    vi.stubGlobal("fetch", fetchMock);

    await fetchProjectCommitments("proj-1", {
      search: "trees",
      category: "afforestation_and_greenbelt",
      review_status: "pending_review",
      responsible_entity: "GreenCorp",
      location: "Salem",
      deadline_after: "2026-01-01",
      deadline_before: "2028-01-01",
    });
    await fetchCommitmentDetail("comm-1");
    await updateCommitment("comm-1", { target_quantity: 5500 });
    await reviewCommitment("comm-1", {
      decision: "approved",
      comments: "Looks accurate",
    });

    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://localhost:8000/api/v1/projects/proj-1/commitments?search=trees&category=afforestation_and_greenbelt&review_status=pending_review&responsible_entity=GreenCorp&location=Salem&deadline_before=2028-01-01&deadline_after=2026-01-01",
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      "http://localhost:8000/api/v1/commitments/comm-1",
      expect.anything(),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      3,
      "http://localhost:8000/api/v1/commitments/comm-1",
      expect.objectContaining({ method: "PATCH" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      4,
      "http://localhost:8000/api/v1/commitments/comm-1/review",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("extracts sanitized API error message from error responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 409,
        json: async () => ({
          error: {
            code: "HTTP_ERROR",
            message: "Commitment extraction already in progress.",
          },
        }),
      }),
    );

    await expect(startCommitmentExtraction("doc-1")).rejects.toThrow(
      "Commitment extraction already in progress.",
    );
  });
});
