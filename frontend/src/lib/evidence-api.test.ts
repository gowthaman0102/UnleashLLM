import { afterEach, describe, expect, it, vi } from "vitest";

import {
  createEvidenceAssessment,
  fetchDocumentEvidence,
  fetchEvidenceDetail,
  fetchEvidenceExtractionRun,
  fetchEvidenceExtractionRuns,
  fetchProjectEvidence,
  reviewEvidence,
  reviewEvidenceAssessment,
  startEvidenceExtraction,
  updateEvidence,
} from "@/lib/api";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("evidence API client", () => {
  it("starts extraction and fetches run history/status", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 202,
      json: async () => ({ id: "ev-run-1", status: "processing" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await startEvidenceExtraction("doc-1", true);
    await fetchEvidenceExtractionRuns("doc-1");
    await fetchEvidenceExtractionRun("doc-1", "ev-run-1");
    await fetchDocumentEvidence("doc-1");

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      "http://localhost:8000/api/v1/documents/doc-1/evidence/extract?reextract=true",
      expect.objectContaining({ method: "POST" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      "http://localhost:8000/api/v1/documents/doc-1/evidence-extraction-runs",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      3,
      "http://localhost:8000/api/v1/documents/doc-1/evidence-extraction-runs/ev-run-1",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      4,
      "http://localhost:8000/api/v1/documents/doc-1/evidence",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
  });

  it("queries filtered project evidence and sends edit/assessment/review requests", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ id: "ev-1" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await fetchProjectEvidence("proj-1", {
      search: "saplings",
      evidence_tier: "outcome_verified",
      review_status: "pending_review",
      category: "afforestation_and_greenbelt",
    });
    await fetchEvidenceDetail("ev-1");
    await updateEvidence("ev-1", {
      measured_value: 1400,
      unit: "trees",
      evidence_tier: "outcome_verified",
    });
    await createEvidenceAssessment("ev-1", {
      assessment_level: "output",
      status: "partially_supported",
      what_it_supports: "Confirms planting count.",
    });
    await reviewEvidence("ev-1", {
      decision: "approved",
      comments: "Signed field sheet matches.",
    });
    await reviewEvidenceAssessment("assess-1", {
      decision: "approved",
      comments: "Assessment verified.",
    });

    const listUrl = fetchMock.mock.calls[0]?.[0] as string;
    expect(listUrl).toContain("/api/v1/projects/proj-1/evidence?");
    expect(listUrl).toContain("search=saplings");
    expect(listUrl).toContain("evidence_tier=outcome_verified");
    expect(listUrl).toContain("review_status=pending_review");
    expect(listUrl).toContain("category=afforestation_and_greenbelt");

    expect(fetchMock).toHaveBeenNthCalledWith(
      3,
      "http://localhost:8000/api/v1/evidence/ev-1",
      expect.objectContaining({ method: "PATCH" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      4,
      "http://localhost:8000/api/v1/evidence/ev-1/assessments",
      expect.objectContaining({ method: "POST" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      5,
      "http://localhost:8000/api/v1/evidence/ev-1/review",
      expect.objectContaining({ method: "POST" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      6,
      "http://localhost:8000/api/v1/assessments/assess-1/review",
      expect.objectContaining({ method: "POST" }),
    );
  });
});
