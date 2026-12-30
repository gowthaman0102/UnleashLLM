import { afterEach, describe, expect, it, vi } from "vitest";

import {
  createGeospatialSite,
  deleteGeospatialSite,
  fetchGeospatialMap,
  fetchPortfolioAnalytics,
  fetchProjectAnalytics,
  fetchProjectSites,
  reviewGeospatialSite,
  updateEvidenceCoordinates,
} from "@/lib/api";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Phase 6 analytics and geospatial API client", () => {
  it("requests filtered portfolio analytics overview", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ summary: { projects_count: 2 } }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await fetchPortfolioAnalytics({
      state: "Tamil Nadu",
      granularity: "quarter",
      category: "water_conservation",
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/analytics/overview?state=Tamil+Nadu&granularity=quarter&category=water_conservation",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
  });

  it("requests project-scoped analytics", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ summary: { projects_count: 1 } }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await fetchProjectAnalytics("proj-123", { granularity: "month" });
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/analytics/projects/proj-123?granularity=month",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
  });

  it("requests geospatial map with proximity parameters", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ geojson: { type: "FeatureCollection", features: [] } }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await fetchGeospatialMap({
      project_id: "proj-1",
      near_lat: 11.6643,
      near_lon: 78.146,
      radius_km: 25,
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/geospatial/map?project_id=proj-1&near_lat=11.6643&near_lon=78.146&radius_km=25",
      expect.objectContaining({ headers: { Accept: "application/json" } }),
    );
  });

  it("lists, creates, reviews, and deletes geospatial sites and updates evidence coordinates", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, json: async () => [] })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ id: "site-1" }) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ id: "site-1", verification_status: "verified" }) })
      .mockResolvedValueOnce({ ok: true, status: 204 })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ id: "ev-1", latitude: "11.670000" }) });
    vi.stubGlobal("fetch", fetchMock);

    await fetchProjectSites("proj-1");
    await createGeospatialSite("proj-1", {
      name: "ETP Station 1",
      site_type: "monitoring_station",
      latitude: 11.67,
      longitude: 78.15,
    });
    await reviewGeospatialSite("site-1", { decision: "verified" });
    await deleteGeospatialSite("site-1");
    await updateEvidenceCoordinates("ev-1", {
      latitude: 11.67,
      longitude: 78.15,
      spatial_precision: "exact_gps",
    });

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      "http://localhost:8000/api/v1/projects/proj-1/sites",
      expect.anything(),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      "http://localhost:8000/api/v1/projects/proj-1/sites",
      expect.objectContaining({ method: "POST" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      3,
      "http://localhost:8000/api/v1/geospatial/sites/site-1/review",
      expect.objectContaining({ method: "POST" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      4,
      "http://localhost:8000/api/v1/geospatial/sites/site-1",
      expect.objectContaining({ method: "DELETE" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      5,
      "http://localhost:8000/api/v1/evidence/ev-1/coordinates",
      expect.objectContaining({ method: "PATCH" }),
    );
  });
});
