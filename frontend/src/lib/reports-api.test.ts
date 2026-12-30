import { afterEach, describe, expect, it, vi } from "vitest";

import {
  deleteReport,
  fetchReportDetail,
  fetchReports,
  fetchReportStatus,
  generateReport,
  getReportDownloadUrl,
  regenerateReport,
} from "@/lib/api";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Phase 7 reports API client", () => {
  it("submits report generation request and builds filtered history URL", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ id: "rep-1" }) })
      .mockResolvedValueOnce({ ok: true, json: async () => [] });
    vi.stubGlobal("fetch", fetchMock);

    await generateReport({
      report_type: "comprehensive_project",
      project_id: "proj-1",
      language: "ta",
      include_ai_summary: true,
    });
    await fetchReports({
      project_id: "proj-1",
      report_type: "comprehensive_project",
      language: "ta",
    });

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      "http://localhost:8000/api/v1/reports",
      expect.objectContaining({ method: "POST" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      "http://localhost:8000/api/v1/reports?project_id=proj-1&report_type=comprehensive_project&language=ta",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
  });

  it("loads detail, polls status, regenerates, deletes, and formats download URLs", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ id: "rep-1" }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ id: "rep-1", status: "completed" }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ id: "rep-2", version: 2 }) })
      .mockResolvedValueOnce({ ok: true, status: 204 });
    vi.stubGlobal("fetch", fetchMock);

    await fetchReportDetail("rep-1");
    await fetchReportStatus("rep-1");
    await regenerateReport("rep-1", { language: "ta" });
    await deleteReport("rep-1");

    expect(getReportDownloadUrl("rep-1", "pdf")).toBe(
      "http://localhost:8000/api/v1/reports/rep-1/download/pdf",
    );
    expect(getReportDownloadUrl("rep-1", "csv")).toBe(
      "http://localhost:8000/api/v1/reports/rep-1/download/csv",
    );
    expect(getReportDownloadUrl("rep-1", "json")).toBe(
      "http://localhost:8000/api/v1/reports/rep-1/download/json",
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      3,
      "http://localhost:8000/api/v1/reports/rep-1/regenerate",
      expect.objectContaining({ method: "POST" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      4,
      "http://localhost:8000/api/v1/reports/rep-1",
      expect.objectContaining({ method: "DELETE" }),
    );
  });
});
