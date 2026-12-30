import { afterEach, describe, expect, it, vi } from "vitest";

import {
  createAmendment,
  createManualMatch,
  fetchAccountabilityRun,
  fetchAccountabilityRuns,
  fetchGlobalAccountabilitySummary,
  fetchProjectAccountabilityDashboard,
  fetchProjectAmendments,
  fetchProjectFindings,
  fetchProjectMatches,
  fetchUnmatchedCommitments,
  reviewAmendment,
  reviewFinding,
  reviewMatch,
  startAccountabilityAnalysis,
} from "@/lib/api";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("accountability API client", () => {
  it("triggers analysis, reassessment, and queries dashboard & runs", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 202,
      json: async () => ({ id: "run-1", status: "processing" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await startAccountabilityAnalysis("proj-1", {
      reassess: true,
      reassessment_reason: "New Q2 monitoring report",
    });
    await fetchAccountabilityRuns("proj-1");
    await fetchAccountabilityRun("proj-1", "run-1");
    await fetchProjectAccountabilityDashboard("proj-1");
    await fetchGlobalAccountabilitySummary();

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      "http://localhost:8000/api/v1/projects/proj-1/accountability/analyze?reassess=true",
      expect.objectContaining({ method: "POST" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      4,
      "http://localhost:8000/api/v1/projects/proj-1/accountability",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      5,
      "http://localhost:8000/api/v1/accountability/summary",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
  });

  it("queries matches/findings/amendments and submits human verification decisions", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ id: "item-1" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await fetchProjectMatches("proj-1", { match_status: "partial_support" });
    await fetchUnmatchedCommitments("proj-1");
    await createManualMatch("c-1", {
      evidence_id: "e-1",
      match_status: "supports",
    });
    await reviewMatch("m-1", { decision: "approved", comments: "Checked" });
    await fetchProjectFindings("proj-1", {
      discrepancy_status: "potential_discrepancy",
    });
    await reviewFinding("f-1", { decision: "approved", comments: "Confirmed" });
    await fetchProjectAmendments("proj-1");
    await createAmendment("c-1", {
      amendment_title: "Addendum 1",
      amendment_summary: "Extended deadline",
    });
    await reviewAmendment("a-1", {
      decision: "approved",
      is_authorized: true,
    });

    expect((fetchMock.mock.calls[0]?.[0] as string)).toContain(
      "match_status=partial_support",
    );
    expect((fetchMock.mock.calls[4]?.[0] as string)).toContain(
      "discrepancy_status=potential_discrepancy",
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      4,
      "http://localhost:8000/api/v1/matches/m-1/review",
      expect.objectContaining({ method: "POST" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      6,
      "http://localhost:8000/api/v1/findings/f-1/review",
      expect.objectContaining({ method: "POST" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      9,
      "http://localhost:8000/api/v1/amendments/a-1/review",
      expect.objectContaining({ method: "POST" }),
    );
  });
});
