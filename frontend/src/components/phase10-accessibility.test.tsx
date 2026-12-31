import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  useParams: () => ({ id: "proj-1" }),
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    fetchProjects: vi.fn(),
    fetchProject: vi.fn(),
    deleteProject: vi.fn(),
    fetchReports: vi.fn(),
    deleteReport: vi.fn(),
    fetchProjectDocuments: vi.fn(),
    fetchProjectCommitments: vi.fn(),
    fetchProjectEvidence: vi.fn(),
    fetchProjectAccountabilityDashboard: vi.fn(),
    fetchProjectSites: vi.fn(),
    fetchProjectMembers: vi.fn(),
    fetchAccountabilityRuns: vi.fn(),
    fetchProjectMatches: vi.fn(),
    fetchProjectFindings: vi.fn(),
    fetchProjectAmendments: vi.fn(),
  };
});

import ProjectDetailPage from "@/app/projects/[id]/page";
import { DashboardShell } from "@/components/dashboard-shell";
import { GeospatialMapViewer } from "@/components/geospatial-map-viewer";
import { ReportsWorkspace } from "@/components/reports-workspace";
import * as api from "@/lib/api";
import type { GeospatialMapResponse } from "@/types/geospatial";
import type { ReportItem } from "@/types/report";

const sampleMapData: GeospatialMapResponse = {
  generated_at: "2026-12-31T00:00:00Z",
  geojson: {
    type: "FeatureCollection",
    bbox: [78.1, 11.6, 78.9, 12.1],
    features: [
      {
        type: "Feature",
        id: "site-alpha",
        geometry: { type: "Point", coordinates: [78.146, 11.6643] },
        properties: {
          feature_kind: "geospatial_site",
          site_id: "site-alpha",
          name: "Alpha Monitoring Station",
          indicator_status: "evidence_verified",
          verification_status: "verified",
          project_id: "proj-1",
          project_name: "Salem Green Plant",
        },
      },
      {
        type: "Feature",
        id: "site-beta",
        geometry: { type: "Point", coordinates: [78.9, 12.1] },
        properties: {
          feature_kind: "geospatial_site",
          site_id: "site-beta",
          name: "Beta Outfall Point",
          indicator_status: "potential_discrepancy_identified",
          verification_status: "pending_verification",
          spatial_alignment_status: "outside_advisory_buffer",
          project_id: "proj-1",
          project_name: "Salem Green Plant",
        },
      },
    ],
  },
  summary: {
    total_projects: 1,
    filtered_projects: 1,
    mapped_projects: 1,
    unmapped_projects: 0,
    geospatial_sites_total: 2,
    verified_sites: 1,
    disputed_sites: 0,
    geo_tagged_evidence_total: 0,
    outside_buffer_alerts: 1,
    states_represented: 1,
  },
  spatial_alerts: [],
  regional_breakdown: [],
  unmapped_projects_list: [],
  satellite_integration: {
    available: false,
    provider: "sentinel2",
    status: "unavailable",
    message: "Satellite imagery and NDVI remote sensing are unavailable.",
  },
  disclaimer: "Coordinates are database-backed only.",
};

const sampleReport: ReportItem = {
  id: "rep-10",
  project_id: "proj-1",
  project_name: "Salem Green Plant",
  parent_report_id: null,
  version: 1,
  report_type: "comprehensive_project",
  language: "en",
  status: "completed",
  title: "Accountability Dossier — Salem",
  reporting_period_start: null,
  reporting_period_end: null,
  include_ai_summary: false,
  ai_summary_status: "not_requested",
  ai_model_name: null,
  executive_summary: "Deterministic summary.",
  pdf_renderer_engine: "pymupdf_story",
  pdf_size_bytes: 51200,
  pdf_sha256: "deadbeef",
  pdf_page_count: 2,
  csv_size_bytes: 1024,
  csv_sha256: "cafebabe",
  json_size_bytes: 2048,
  json_sha256: "01234567",
  pdf_available: true,
  csv_available: true,
  json_available: true,
  source_summary: { documents_count: 1, commitments_count: 1, evidence_count: 0 },
  error: null,
  error_code: null,
  started_at: "2026-12-30T10:00:00Z",
  completed_at: "2026-12-30T10:00:01Z",
  created_at: "2026-12-30T10:00:00Z",
  updated_at: "2026-12-30T10:00:01Z",
};

describe("Phase 10 Accessibility and Safety UX", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    cleanup();
  });

  it("provides skip link, main landmark, mobile aria-expanded, and Escape close in DashboardShell", () => {
    render(
      <DashboardShell>
        <h1>Workspace Body</h1>
      </DashboardShell>,
    );

    const skipLink = screen.getByRole("link", {
      name: "Skip to main content",
    });
    expect(skipLink).toHaveAttribute("href", "#main-content");
    expect(screen.getByRole("main")).toHaveAttribute("id", "main-content");
    expect(
      screen.getByRole("navigation", { name: "Workspace navigation" }),
    ).toBeInTheDocument();

    const menuButton = screen.getByRole("button", {
      name: "Open navigation menu",
    });
    expect(menuButton).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(menuButton);
    expect(menuButton).toHaveAttribute("aria-expanded", "true");

    fireEvent.keyDown(window, { key: "Escape" });
    expect(menuButton).toHaveAttribute("aria-expanded", "false");
  });

  it("renders map status legend and supports keyboard selection of SVG markers", () => {
    render(<GeospatialMapViewer data={sampleMapData} />);

    expect(
      screen.getByRole("list", { name: "Map marker status legend" }),
    ).toBeVisible();
    expect(screen.getByText("Potential discrepancy")).toBeVisible();

    const betaMarker = screen.getByRole("button", {
      name: /Beta Outfall Point \(12\.1000, 78\.9000\)/i,
    });
    fireEvent.keyDown(betaMarker, { key: "Enter" });
    expect(betaMarker).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("outside advisory buffer")).toBeVisible();
  });

  it("requires inline confirmation before deleting a report", async () => {
    vi.mocked(api.fetchProjects).mockResolvedValue([]);
    vi.mocked(api.fetchReports).mockResolvedValue([sampleReport]);
    vi.mocked(api.deleteReport).mockResolvedValue(undefined);

    render(<ReportsWorkspace />);

    await waitFor(() => {
      expect(
        screen.getByText("Accountability Dossier — Salem"),
      ).toBeVisible();
    });

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(api.deleteReport).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(api.deleteReport).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm" }));

    await waitFor(() => {
      expect(api.deleteReport).toHaveBeenCalledWith("rep-10");
    });
  });

  it("uses an accessible inline confirmation dialog instead of window.confirm on project delete", async () => {
    const confirmSpy = vi.spyOn(window, "confirm");
    vi.mocked(api.fetchProject).mockResolvedValue({
      id: "proj-1",
      name: "Salem Green Plant",
      project_type: "Energy",
      proponent: "TerraGrid",
      location: "Salem",
      state: "Tamil Nadu",
      district: "Salem",
      latitude: null,
      longitude: null,
      description: "Test project",
      status: "active",
      created_by_id: null,
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
    });
    vi.mocked(api.fetchProjectDocuments).mockResolvedValue([]);
    vi.mocked(api.fetchProjectCommitments).mockResolvedValue([]);
    vi.mocked(api.fetchProjectEvidence).mockResolvedValue([]);
    vi.mocked(api.fetchProjectSites).mockResolvedValue([]);
    vi.mocked(api.fetchProjectMembers).mockResolvedValue([]);
    vi.mocked(api.fetchAccountabilityRuns).mockResolvedValue([]);
    vi.mocked(api.fetchProjectMatches).mockResolvedValue([]);
    vi.mocked(api.fetchProjectFindings).mockResolvedValue([]);
    vi.mocked(api.fetchProjectAmendments).mockResolvedValue([]);
    vi.mocked(api.fetchProjectAccountabilityDashboard).mockResolvedValue({
      project_id: "proj-1",
      approved_commitments: 0,
      pending_commitments: 0,
      evidence_total: 0,
      evidence_verified: 0,
      evidence_unverified: 0,
      commitments_awaiting_evidence: 0,
      matched_commitments: 0,
      pending_human_reviews: 0,
      potential_discrepancies: 0,
      confirmed_discrepancies: 0,
      missed_reporting_periods_total: 0,
      amendments_pending: 0,
      reassessment_needed: false,
      reassessment_reason: null,
      latest_analysis_run: null,
      indicator_breakdown: {},
      matrix: [],
      timeline: [],
    });

    render(<ProjectDetailPage />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Salem Green Plant" }),
      ).toBeVisible();
    });

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(confirmSpy).not.toHaveBeenCalled();
    expect(screen.getByRole("alertdialog")).toBeVisible();

    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(api.deleteProject).not.toHaveBeenCalled();
    confirmSpy.mockRestore();
  });
});
