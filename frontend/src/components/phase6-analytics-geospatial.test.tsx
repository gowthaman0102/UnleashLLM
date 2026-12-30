import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AnalyticsPage from "@/app/analytics/page";
import GeospatialPage from "@/app/geospatial/page";
import { ProjectGeospatialPanel } from "@/components/project-geospatial-panel";
import type { PortfolioAnalyticsResponse } from "@/types/analytics";
import type { GeospatialMapResponse } from "@/types/geospatial";

const mockPush = vi.fn();
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ push: mockPush }),
}));

const sampleAnalytics: PortfolioAnalyticsResponse = {
  generated_at: "2026-12-30T17:00:00Z",
  filters: {
    project_id: null,
    status: null,
    state: null,
    category: null,
    date_from: null,
    date_to: null,
    granularity: "month",
  },
  facets: {
    available_states: ["Tamil Nadu"],
    available_categories: ["afforestation_and_greenbelt", "water_conservation"],
    available_statuses: ["active"],
    projects: [
      {
        id: "proj-1",
        name: "Salem Green Plant",
        state: "Tamil Nadu",
        status: "active",
      },
    ],
  },
  summary: {
    projects_count: 1,
    filtered_projects_count: 1,
    mapped_projects_count: 1,
    unmapped_projects_count: 0,
    documents_total: 2,
    approved_commitments: 3,
    pending_commitments: 1,
    evidence_total: 2,
    evidence_verified: 1,
    evidence_unverified: 1,
    commitments_awaiting_evidence: 1,
    pending_human_reviews: 2,
    potential_discrepancies: 1,
    confirmed_discrepancies: 0,
    missed_reporting_periods_total: 0,
    geospatial_sites_total: 1,
    geospatial_sites_verified: 1,
    evidence_coverage_pct: 66.7,
  },
  indicator_breakdown: {
    no_evidence_submitted: 1,
    evidence_submitted_unreviewed: 1,
    evidence_verified: 0,
    potential_discrepancy_identified: 1,
    discrepancy_confirmed: 0,
  },
  category_breakdown: [
    {
      category: "afforestation_and_greenbelt",
      commitments_count: 2,
      awaiting_evidence_count: 0,
      evidence_verified_count: 1,
      potential_discrepancies_count: 1,
      confirmed_discrepancies_count: 0,
      coverage_pct: 100,
    },
  ],
  evidence_tier_breakdown: [
    {
      tier: "evidence_submitted",
      total: 2,
      approved: 1,
      pending_review: 1,
      rejected_or_correction: 0,
    },
  ],
  finding_classification_breakdown: [
    {
      finding_type: "quantity_shortfall",
      total: 1,
      potential_discrepancy: 1,
      confirmed_discrepancy: 0,
      dismissed: 0,
      no_discrepancy: 0,
    },
  ],
  reporting_trends: [
    {
      period: "2026-12",
      documents_uploaded: 2,
      evidence_reported: 2,
      findings_flagged: 1,
      human_reviews_completed: 1,
    },
  ],
  project_comparisons: [
    {
      project_id: "proj-1",
      project_name: "Salem Green Plant",
      project_type: "Industrial",
      state: "Tamil Nadu",
      status: "active",
      has_coordinates: true,
      geospatial_sites_count: 1,
      approved_commitments: 3,
      evidence_verified: 1,
      awaiting_evidence: 1,
      pending_human_reviews: 2,
      potential_discrepancies: 1,
      confirmed_discrepancies: 0,
      evidence_coverage_pct: 66.7,
      dominant_indicator: "potential_discrepancy_identified",
      attention_level: "elevated",
    },
  ],
  disclaimer:
    "Analytics metrics aggregate persisted records deterministically and never declare legal non-compliance.",
};

const sampleGeoMap: GeospatialMapResponse = {
  generated_at: "2026-12-30T17:00:00Z",
  summary: {
    total_projects: 2,
    filtered_projects: 2,
    mapped_projects: 1,
    unmapped_projects: 1,
    geospatial_sites_total: 1,
    verified_sites: 0,
    disputed_sites: 0,
    geo_tagged_evidence_total: 1,
    outside_buffer_alerts: 1,
    states_represented: 1,
  },
  geojson: {
    type: "FeatureCollection",
    bbox: [78.146, 11.6643, 78.9, 12.1],
    features: [
      {
        type: "Feature",
        id: "project-proj-1",
        geometry: { type: "Point", coordinates: [78.146, 11.6643] },
        properties: {
          feature_kind: "project_anchor",
          project_id: "proj-1",
          name: "Salem Green Plant",
          indicator_status: "potential_discrepancy_identified",
        },
      },
      {
        type: "Feature",
        id: "site-site-1",
        geometry: { type: "Point", coordinates: [78.9, 12.1] },
        properties: {
          feature_kind: "geospatial_site",
          site_id: "site-1",
          project_id: "proj-1",
          project_name: "Salem Green Plant",
          name: "Outfall Gauge 1",
          verification_status: "pending_verification",
          distance_from_project_km: 95.4,
          spatial_alignment_status: "outside_advisory_buffer",
          indicator_status: "potential_discrepancy_identified",
          source_document_filename: "monitoring_q4.pdf",
          source_page: 2,
        },
      },
    ],
  },
  regional_breakdown: [
    {
      state: "Tamil Nadu",
      projects_count: 2,
      mapped_projects_count: 1,
      unmapped_projects_count: 1,
      geospatial_sites_count: 1,
      approved_commitments: 3,
      evidence_verified: 1,
      potential_discrepancies: 1,
      confirmed_discrepancies: 0,
    },
  ],
  unmapped_projects_list: [
    {
      id: "proj-2",
      name: "Unmapped Quarry",
      location: "Vellore",
      state: "Tamil Nadu",
      district: "Vellore",
      status: "active",
    },
  ],
  spatial_alerts: [
    {
      alert_type: "outside_buffer",
      severity: "advisory",
      project_id: "proj-1",
      project_name: "Salem Green Plant",
      entity_type: "geospatial_site",
      entity_id: "site-1",
      entity_name: "Outfall Gauge 1",
      distance_km: 95.4,
      threshold_km: 25,
      message: "Site is 95.4 km from centroid; verify coordinate provenance.",
    },
  ],
  satellite_integration: {
    available: false,
    status: "unavailable",
    provider: null,
    message: "Satellite imagery and NDVI remote sensing are unavailable in this release.",
  },
  disclaimer:
    "Proximity alerts are advisory indicators requiring human review.",
};

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    fetchPortfolioAnalytics: vi.fn(),
    fetchGeospatialMap: vi.fn(),
    fetchProjectSites: vi.fn(),
    createGeospatialSite: vi.fn(),
    reviewGeospatialSite: vi.fn(),
    deleteGeospatialSite: vi.fn(),
  };
});

import {
  createGeospatialSite,
  fetchGeospatialMap,
  fetchPortfolioAnalytics,
  fetchProjectSites,
  reviewGeospatialSite,
} from "@/lib/api";

beforeEach(() => {
  vi.clearAllMocks();
});

describe("Phase 6 Analytics and Geospatial UI", () => {
  it("renders analytics metrics, charts, and handles filter changes", async () => {
    vi.mocked(fetchPortfolioAnalytics).mockResolvedValue(sampleAnalytics);

    render(<AnalyticsPage />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Portfolio accountability analytics" }),
      ).toBeVisible();
      expect(screen.getByText("66.7%")).toBeVisible();
    });

    expect(screen.getByTestId("category-breakdown-chart")).toBeVisible();
    expect(screen.getByTestId("reporting-trends-chart")).toBeVisible();
    expect(screen.getByTestId("evidence-tier-funnel")).toBeVisible();
    expect(
      screen.getByRole("link", { name: "Salem Green Plant" }),
    ).toBeVisible();

    fireEvent.change(
      screen.getByLabelText("Analytics period granularity"),
      { target: { value: "quarter" } },
    );

    await waitFor(() => {
      expect(fetchPortfolioAnalytics).toHaveBeenLastCalledWith(
        expect.objectContaining({ granularity: "quarter" }),
      );
    });
  });

  it("renders analytics API error state clearly", async () => {
    vi.mocked(fetchPortfolioAnalytics).mockRejectedValue(
      new Error("Backend analytics unavailable"),
    );

    render(<AnalyticsPage />);

    await waitFor(() => {
      expect(
        screen.getByText("Backend analytics unavailable"),
      ).toBeVisible();
    });
  });

  it("renders analytics empty state when no projects exist", async () => {
    vi.mocked(fetchPortfolioAnalytics).mockResolvedValue({
      ...sampleAnalytics,
      facets: {
        available_states: [],
        available_categories: [],
        available_statuses: [],
        projects: [],
      },
      summary: {
        ...sampleAnalytics.summary,
        projects_count: 0,
        filtered_projects_count: 0,
        mapped_projects_count: 0,
      },
      category_breakdown: [],
      reporting_trends: [],
      project_comparisons: [],
    });

    render(<AnalyticsPage />);

    await waitFor(() => {
      expect(screen.getByText("No projects available yet")).toBeVisible();
    });
  });

  it("renders geospatial map, satellite disclosure, alerts, and supports human verification", async () => {
    vi.mocked(fetchPortfolioAnalytics).mockResolvedValue(sampleAnalytics);
    vi.mocked(fetchGeospatialMap).mockResolvedValue(sampleGeoMap);
    vi.mocked(reviewGeospatialSite).mockResolvedValue({
      id: "site-1",
      project_id: "proj-1",
      commitment_id: null,
      evidence_id: null,
      source_document_id: null,
      source_document_filename: null,
      name: "Outfall Gauge 1",
      site_type: "monitoring_station",
      latitude: "12.100000",
      longitude: "78.900000",
      buffer_radius_km: "25.000",
      coordinate_source: "manual_entry",
      precision_label: "exact_gps",
      source_page: 2,
      source_reference: null,
      verification_status: "verified",
      reviewed_at: "2026-12-30T17:10:00Z",
      reviewer_notes: null,
      notes: null,
      distance_from_project_km: 95.4,
      spatial_alignment_status: "outside_advisory_buffer",
      created_at: "2026-12-30T17:00:00Z",
      updated_at: "2026-12-30T17:10:00Z",
    });

    render(<GeospatialPage />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Geospatial monitoring map" }),
      ).toBeVisible();
    });

    expect(
      screen.getByText(/Satellite imagery and NDVI remote sensing are unavailable/i),
    ).toBeVisible();
    expect(screen.getByText("Unmapped Quarry")).toBeVisible();

    fireEvent.click(screen.getByRole("button", { name: "Outfall Gauge 1" }));
    expect(screen.getByText(/monitoring_q4\.pdf/)).toBeVisible();

    fireEvent.click(screen.getByRole("button", { name: "Verify location" }));
    await waitFor(() => {
      expect(reviewGeospatialSite).toHaveBeenCalledWith("site-1", {
        decision: "verified",
      });
    });
  });

  it("validates coordinates client-side and submits new geospatial sites", async () => {
    vi.mocked(fetchProjectSites).mockResolvedValue([]);
    vi.mocked(createGeospatialSite).mockResolvedValue({
      id: "site-new",
      project_id: "proj-1",
      commitment_id: null,
      evidence_id: null,
      source_document_id: null,
      source_document_filename: null,
      name: "Greenbelt Block A",
      site_type: "plantation_plot",
      latitude: "11.670000",
      longitude: "78.150000",
      buffer_radius_km: "10.000",
      coordinate_source: "manual_entry",
      precision_label: "exact_gps",
      source_page: null,
      source_reference: null,
      verification_status: "pending_verification",
      reviewed_at: null,
      reviewer_notes: null,
      notes: null,
      distance_from_project_km: 0.7,
      spatial_alignment_status: "within_buffer",
      created_at: "2026-12-30T17:00:00Z",
      updated_at: "2026-12-30T17:00:00Z",
    });

    render(
      <ProjectGeospatialPanel
        projectId="proj-1"
        projectLatitude="11.664300"
        projectLongitude="78.146000"
      />,
    );

    await waitFor(() => {
      expect(
        screen.getByText("No project-specific monitoring sites added yet."),
      ).toBeVisible();
    });

    const form = screen
      .getByRole("button", { name: "Add monitoring site" })
      .closest("form")!;

    fireEvent.change(
      screen.getByLabelText("Site or monitoring point name"),
      { target: { value: "Greenbelt Block A" } },
    );
    fireEvent.change(screen.getByLabelText("Latitude (-90 to 90)"), {
      target: { value: "95" },
    });
    fireEvent.change(screen.getByLabelText("Longitude (-180 to 180)"), {
      target: { value: "78.15" },
    });
    fireEvent.submit(form);

    expect(
      screen.getByText("Latitude must be a number between -90 and 90."),
    ).toBeVisible();
    expect(createGeospatialSite).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText("Latitude (-90 to 90)"), {
      target: { value: "11.67" },
    });
    fireEvent.submit(form);

    await waitFor(() => {
      expect(createGeospatialSite).toHaveBeenCalledWith(
        "proj-1",
        expect.objectContaining({
          name: "Greenbelt Block A",
          latitude: 11.67,
          longitude: 78.15,
        }),
      );
    });
  });
});
