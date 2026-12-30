import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import ReportsPage from "@/app/reports/page";
import type { Project } from "@/types/project";
import type { ReportDetail, ReportItem } from "@/types/report";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    fetchProjects: vi.fn(),
    fetchReports: vi.fn(),
    fetchReportDetail: vi.fn(),
    fetchReportStatus: vi.fn(),
    generateReport: vi.fn(),
    regenerateReport: vi.fn(),
    deleteReport: vi.fn(),
  };
});

import {
  fetchProjects,
  fetchReportDetail,
  fetchReports,
  generateReport,
  regenerateReport,
} from "@/lib/api";

const sampleProjects: Project[] = [
  {
    id: "proj-1",
    name: "Salem Green Plant",
    project_type: "Energy",
    proponent: "TerraGrid",
    location: "Salem",
    state: "Tamil Nadu",
    district: "Salem",
    latitude: "11.664300",
    longitude: "78.146000",
    description: null,
    status: "active",
    created_by_id: null,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:00Z",
  },
];

const sampleReport: ReportItem = {
  id: "rep-1",
  project_id: "proj-1",
  project_name: "Salem Green Plant",
  parent_report_id: null,
  version: 1,
  report_type: "comprehensive_project",
  language: "en",
  status: "completed",
  title: "Comprehensive Environmental Accountability Report — Salem Green Plant",
  reporting_period_start: "2026-01-01",
  reporting_period_end: "2026-12-31",
  include_ai_summary: false,
  ai_summary_status: "not_requested",
  ai_model_name: null,
  executive_summary: "Salem Green Plant has 3 approved commitments and 1 verified monitoring site.",
  pdf_renderer_engine: "chromium_skia",
  pdf_size_bytes: 98000,
  pdf_sha256: "abc123pdfhash",
  pdf_page_count: 3,
  csv_size_bytes: 2100,
  csv_sha256: "def456csvhash",
  json_size_bytes: 5400,
  json_sha256: "ghi789jsonhash",
  pdf_available: true,
  csv_available: true,
  json_available: true,
  source_summary: {
    documents_count: 2,
    commitments_count: 3,
    evidence_count: 1,
  },
  error: null,
  error_code: null,
  started_at: "2026-12-30T17:00:00Z",
  completed_at: "2026-12-30T17:00:02Z",
  created_at: "2026-12-30T17:00:00Z",
  updated_at: "2026-12-30T17:00:02Z",
};

const sampleDetail: ReportDetail = {
  ...sampleReport,
  report_snapshot: { metadata: { report_id: "rep-1" } },
};

afterEach(() => {
  cleanup();
});

beforeEach(() => {
  vi.clearAllMocks();
});

describe("Phase 7 Reports UI", () => {
  it("renders empty state and validates date order before submitting", async () => {
    vi.mocked(fetchProjects).mockResolvedValue(sampleProjects);
    vi.mocked(fetchReports).mockResolvedValue([]);

    render(<ReportsPage />);

    await waitFor(() => {
      expect(
        screen.getByText("No reports generated matching the selected filters."),
      ).toBeVisible();
    });

    fireEvent.change(screen.getByLabelText("Reporting period start"), {
      target: { value: "2026-06-01" },
    });
    fireEvent.change(screen.getByLabelText("Reporting period end"), {
      target: { value: "2026-05-01" },
    });

    const form = screen
      .getByRole("button", { name: "Generate report" })
      .closest("form")!;
    fireEvent.submit(form);

    expect(
      screen.getByText("Reporting period end date must be on or after start date."),
    ).toBeVisible();
    expect(generateReport).not.toHaveBeenCalled();
  });

  it("generates a Tamil report, displays download links, inspects detail, and regenerates", async () => {
    vi.mocked(fetchProjects).mockResolvedValue(sampleProjects);
    vi.mocked(fetchReports).mockResolvedValue([sampleReport]);
    vi.mocked(generateReport).mockResolvedValue({
      ...sampleReport,
      id: "rep-ta",
      language: "ta",
      title: "முழுமையான சுற்றுச்சூழல் பொறுப்புணர்வு அறிக்கை",
    });
    vi.mocked(fetchReportDetail).mockResolvedValue(sampleDetail);
    vi.mocked(regenerateReport).mockResolvedValue({
      ...sampleReport,
      id: "rep-v2",
      version: 2,
      language: "ta",
    });

    render(<ReportsPage />);

    await waitFor(() => {
      expect(
        screen.getByText(
          "Comprehensive Environmental Accountability Report — Salem Green Plant",
        ),
      ).toBeVisible();
    });

    expect(screen.getByRole("link", { name: "PDF" })).toHaveAttribute(
      "href",
      "http://localhost:8000/api/v1/reports/rep-1/download/pdf",
    );
    expect(screen.getByRole("link", { name: "CSV" })).toHaveAttribute(
      "href",
      "http://localhost:8000/api/v1/reports/rep-1/download/csv",
    );
    expect(screen.getByRole("link", { name: "JSON" })).toHaveAttribute(
      "href",
      "http://localhost:8000/api/v1/reports/rep-1/download/json",
    );

    fireEvent.click(screen.getByRole("button", { name: "Inspect" }));
    await waitFor(() => {
      expect(screen.getByText("abc123pdfhash")).toBeVisible();
    });

    fireEvent.change(screen.getByLabelText("Report language"), {
      target: { value: "ta" },
    });
    const form = screen
      .getByRole("button", { name: "Generate report" })
      .closest("form")!;
    fireEvent.submit(form);

    await waitFor(() => {
      expect(generateReport).toHaveBeenCalledWith(
        expect.objectContaining({
          report_type: "comprehensive_project",
          project_id: "proj-1",
          language: "ta",
        }),
      );
    });

    fireEvent.click(
      screen.getByRole("button", { name: "Regenerate in Tamil (ta)" }),
    );
    await waitFor(() => {
      expect(regenerateReport).toHaveBeenCalledWith("rep-1", {
        language: "ta",
      });
    });
  });

  it("disables project selector for portfolio_accountability reports and surfaces API error", async () => {
    vi.mocked(fetchProjects).mockResolvedValue(sampleProjects);
    vi.mocked(fetchReports).mockRejectedValue(
      new Error("Reports service temporarily unavailable"),
    );

    render(<ReportsPage />);

    await waitFor(() => {
      expect(
        screen.getByText("Reports service temporarily unavailable"),
      ).toBeVisible();
    });

    fireEvent.change(screen.getByLabelText("Report type"), {
      target: { value: "portfolio_accountability" },
    });
    expect(screen.getByLabelText("Report project")).toBeDisabled();
  });
});
