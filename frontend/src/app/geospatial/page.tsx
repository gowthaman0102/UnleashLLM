"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import { DashboardShell } from "@/components/dashboard-shell";
import { GeospatialMapViewer } from "@/components/geospatial-map-viewer";
import { ProjectGeospatialPanel } from "@/components/project-geospatial-panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { fetchGeospatialMap, fetchPortfolioAnalytics } from "@/lib/api";
import type { ProjectFilterOption } from "@/types/analytics";
import type { GeospatialMapFilters, GeospatialMapResponse } from "@/types/geospatial";

function GeospatialContent() {
  const searchParams = useSearchParams();
  const initialProjectId = searchParams.get("project_id") ?? "";

  const [projectId, setProjectId] = useState<string>(initialProjectId);
  const [stateFilter, setStateFilter] = useState<string>("");
  const [indicatorStatus, setIndicatorStatus] = useState<string>("");
  const [siteType, setSiteType] = useState<string>("");
  const [nearLat, setNearLat] = useState<string>("");
  const [nearLon, setNearLon] = useState<string>("");
  const [radiusKm, setRadiusKm] = useState<string>("50");

  const [projects, setProjects] = useState<ProjectFilterOption[]>([]);
  const [states, setStates] = useState<string[]>([]);
  const [mapData, setMapData] = useState<GeospatialMapResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadNonce, setReloadNonce] = useState<number>(0);

  useEffect(() => {
    let active = true;
    fetchPortfolioAnalytics()
      .then((res) => {
        if (!active) return;
        setProjects(res.facets.projects);
        setStates(res.facets.available_states);
      })
      .catch(() => {
        // filter options fall back gracefully if unavailable
      });
    return () => {
      active = false;
    };
  }, []);

  const loadMap = useCallback((filters: GeospatialMapFilters) => {
    let active = true;
    fetchGeospatialMap(filters)
      .then((res) => {
        if (active) {
          setMapData(res);
          setError(null);
        }
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Unable to load geospatial map data.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const hasLat = nearLat.trim() !== "";
    const hasLon = nearLon.trim() !== "";
    if (hasLat !== hasLon) {
      return;
    }
    return loadMap({
      project_id: projectId || undefined,
      state: stateFilter || undefined,
      indicator_status: indicatorStatus || undefined,
      site_type: siteType || undefined,
      near_lat: hasLat ? Number(nearLat) : undefined,
      near_lon: hasLon ? Number(nearLon) : undefined,
      radius_km: hasLat && hasLon ? Number(radiusKm || "50") : undefined,
    });
  }, [
    projectId,
    stateFilter,
    indicatorStatus,
    siteType,
    nearLat,
    nearLon,
    radiusKm,
    reloadNonce,
    loadMap,
  ]);

  const activeProjectFeature = mapData?.geojson.features.find(
    (f) =>
      f.properties.feature_kind === "project_anchor" &&
      f.properties.project_id === projectId,
  );

  function resetSpatialFilters() {
    setLoading(true);
    setProjectId("");
    setStateFilter("");
    setIndicatorStatus("");
    setSiteType("");
    setNearLat("");
    setNearLon("");
    setRadiusKm("50");
  }

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <Badge tone="teal">Phase 6 · Geospatial intelligence</Badge>
            <h1 className="mt-4 text-3xl font-semibold tracking-tight text-[#12372a]">
              Geospatial monitoring map
            </h1>
            <p className="mt-2 text-sm text-[#517166]">
              Explore WGS84 project locations, monitoring stations, coordinate
              buffer alerts, regional rollups, and site verification provenance.
            </p>
          </div>
          <Link
            href={projectId ? `/analytics?project_id=${projectId}` : "/analytics"}
            className="inline-flex min-h-11 items-center justify-center rounded-lg border border-[#b8cbc5] bg-white px-4 text-sm font-semibold text-[#12372a] hover:bg-[#edf4f1]"
          >
            View analytics breakdown
          </Link>
        </div>

        <Card className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold uppercase tracking-[0.12em] text-[#517166]">
              Spatial filters & proximity search
            </h2>
            <Button
              type="button"
              variant="secondary"
              className="min-h-9 px-3 text-xs"
              onClick={resetSpatialFilters}
            >
              Reset filters
            </Button>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="text-xs font-medium text-[#12372a]">
              Project
              <select
                aria-label="Filter geospatial map by project"
                value={projectId}
                onChange={(e) => {
                  setLoading(true);
                  setProjectId(e.target.value);
                }}
                className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              >
                <option value="">All projects</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="text-xs font-medium text-[#12372a]">
              State / region
              <select
                aria-label="Filter geospatial map by state"
                value={stateFilter}
                onChange={(e) => {
                  setLoading(true);
                  setStateFilter(e.target.value);
                }}
                className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              >
                <option value="">All states</option>
                {states.map((st) => (
                  <option key={st} value={st}>
                    {st}
                  </option>
                ))}
              </select>
            </label>

            <label className="text-xs font-medium text-[#12372a]">
              Accountability indicator
              <select
                aria-label="Filter geospatial map by indicator status"
                value={indicatorStatus}
                onChange={(e) => {
                  setLoading(true);
                  setIndicatorStatus(e.target.value);
                }}
                className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              >
                <option value="">All indicators</option>
                <option value="evidence_verified">Evidence verified</option>
                <option value="evidence_submitted_unreviewed">
                  Submitted, awaiting review
                </option>
                <option value="no_evidence_submitted">
                  No evidence submitted
                </option>
                <option value="potential_discrepancy_identified">
                  Potential discrepancy
                </option>
                <option value="discrepancy_confirmed">
                  Confirmed discrepancy
                </option>
              </select>
            </label>

            <label className="text-xs font-medium text-[#12372a]">
              Site type
              <select
                aria-label="Filter geospatial map by site type"
                value={siteType}
                onChange={(e) => {
                  setLoading(true);
                  setSiteType(e.target.value);
                }}
                className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              >
                <option value="">All site types</option>
                <option value="monitoring_station">Monitoring station</option>
                <option value="project_boundary">Project boundary</option>
                <option value="plantation_plot">Plantation plot</option>
                <option value="discharge_point">Discharge point</option>
                <option value="waste_facility">Waste facility</option>
                <option value="community_receptor">Community receptor</option>
                <option value="reference_site">Reference site</option>
              </select>
            </label>

            <label className="text-xs font-medium text-[#12372a]">
              Proximity center latitude
              <input
                type="number"
                step="0.000001"
                min="-90"
                max="90"
                value={nearLat}
                onChange={(e) => {
                  setNearLat(e.target.value);
                  if (e.target.value !== "" && nearLon !== "") setLoading(true);
                }}
                placeholder="11.6643"
                className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              />
            </label>

            <label className="text-xs font-medium text-[#12372a]">
              Proximity center longitude
              <input
                type="number"
                step="0.000001"
                min="-180"
                max="180"
                value={nearLon}
                onChange={(e) => {
                  setNearLon(e.target.value);
                  if (e.target.value !== "" && nearLat !== "") setLoading(true);
                }}
                placeholder="78.1460"
                className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              />
            </label>

            <label className="text-xs font-medium text-[#12372a]">
              Radius (km)
              <input
                type="number"
                min="1"
                max="20000"
                step="1"
                value={radiusKm}
                onChange={(e) => {
                  setRadiusKm(e.target.value);
                  if (nearLat !== "" && nearLon !== "") setLoading(true);
                }}
                className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              />
            </label>
          </div>
        </Card>

        {loading && (
          <p className="text-sm text-[#517166]">
            Loading geospatial GeoJSON layers…
          </p>
        )}

        {error && (
          <div className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-4 text-sm text-[#7a3926]">
            {error}
          </div>
        )}

        {!loading && !error && mapData && (
          <>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card className="p-4">
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[#517166]">
                  Mapped projects
                </p>
                <p className="mt-2 text-2xl font-semibold text-[#12372a]">
                  {mapData.summary.mapped_projects}
                  <span className="ml-2 text-xs font-normal text-[#517166]">
                    / {mapData.summary.filtered_projects} scoped
                  </span>
                </p>
                <p className="mt-1 text-xs text-[#517166]">
                  {mapData.summary.unmapped_projects} awaiting coordinates
                </p>
              </Card>

              <Card className="p-4">
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[#517166]">
                  Monitoring sites
                </p>
                <p className="mt-2 text-2xl font-semibold text-[#0f766e]">
                  {mapData.summary.geospatial_sites_total}
                </p>
                <p className="mt-1 text-xs text-[#517166]">
                  {mapData.summary.verified_sites} verified ·{" "}
                  {mapData.summary.disputed_sites} disputed
                </p>
              </Card>

              <Card className="p-4">
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[#517166]">
                  Geo-tagged evidence
                </p>
                <p className="mt-2 text-2xl font-semibold text-[#12372a]">
                  {mapData.summary.geo_tagged_evidence_total}
                </p>
                <p className="mt-1 text-xs text-[#517166]">
                  Across {mapData.summary.states_represented} named states
                </p>
              </Card>

              <Card className="p-4">
                <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[#517166]">
                  Buffer advisories
                </p>
                <p className="mt-2 text-2xl font-semibold text-[#9a5005]">
                  {mapData.summary.outside_buffer_alerts}
                </p>
                <p className="mt-1 text-xs text-[#517166]">
                  Points outside centroid buffer threshold
                </p>
              </Card>
            </div>

            <GeospatialMapViewer
              data={mapData}
              onSiteReviewed={() => setReloadNonce((n) => n + 1)}
            />

            {projectId && (
              <ProjectGeospatialPanel
                projectId={projectId}
                projectLatitude={
                  activeProjectFeature
                    ? activeProjectFeature.geometry.coordinates[1].toFixed(6)
                    : null
                }
                projectLongitude={
                  activeProjectFeature
                    ? activeProjectFeature.geometry.coordinates[0].toFixed(6)
                    : null
                }
                onChanged={() => setReloadNonce((n) => n + 1)}
              />
            )}

            <div className="grid gap-6 lg:grid-cols-2">
              <Card className="space-y-3">
                <h2 className="text-lg font-semibold text-[#12372a]">
                  Spatial review advisories
                </h2>
                {mapData.spatial_alerts.length === 0 ? (
                  <p className="text-sm text-[#517166]">
                    No spatial coordinate gaps or distance advisories detected.
                  </p>
                ) : (
                  <ul className="space-y-2 text-sm">
                    {mapData.spatial_alerts.slice(0, 12).map((alert) => (
                      <li
                        key={`${alert.alert_type}-${alert.entity_id}`}
                        className="rounded-lg border border-[#e2ece8] bg-[#f9fbfa] p-3"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[#12372a]">
                            {alert.entity_name}
                          </span>
                          <Badge
                            tone={
                              alert.severity === "advisory" ? "neutral" : "teal"
                            }
                          >
                            {alert.alert_type.replaceAll("_", " ")}
                          </Badge>
                        </div>
                        <p className="mt-1 text-xs text-[#517166]">
                          {alert.message}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>

              <Card className="space-y-3">
                <h2 className="text-lg font-semibold text-[#12372a]">
                  Projects lacking coordinates ({mapData.unmapped_projects_list.length})
                </h2>
                {mapData.unmapped_projects_list.length === 0 ? (
                  <p className="text-sm text-[#517166]">
                    All projects in the active selection have WGS84 centroid
                    coordinates.
                  </p>
                ) : (
                  <ul className="space-y-2 text-sm">
                    {mapData.unmapped_projects_list.map((proj) => (
                      <li
                        key={proj.id}
                        className="flex items-center justify-between gap-3 rounded-lg border border-[#e2ece8] bg-[#f9fbfa] p-3"
                      >
                        <div>
                          <p className="font-semibold text-[#12372a]">
                            {proj.name}
                          </p>
                          <p className="text-xs text-[#517166]">
                            {proj.location}
                            {proj.state ? ` · ${proj.state}` : ""}
                          </p>
                        </div>
                        <Link
                          href={`/projects/${proj.id}/edit`}
                          className="shrink-0 text-xs font-semibold text-[#0f766e] hover:underline"
                        >
                          Add coordinates →
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>

            {mapData.regional_breakdown.length > 0 && (
              <Card className="space-y-3 overflow-x-auto">
                <h2 className="text-lg font-semibold text-[#12372a]">
                  Regional spatial accountability summary
                </h2>
                <table className="w-full min-w-[600px] text-left text-sm">
                  <thead>
                    <tr className="border-b border-[#d8e3df] text-xs uppercase text-[#517166]">
                      <th className="py-2 pr-4">State</th>
                      <th className="py-2 pr-4">Projects</th>
                      <th className="py-2 pr-4">Mapped</th>
                      <th className="py-2 pr-4">Sites</th>
                      <th className="py-2 pr-4">Verified evidence</th>
                      <th className="py-2">Confirmed discrepancies</th>
                    </tr>
                  </thead>
                  <tbody>
                    {mapData.regional_breakdown.map((reg) => (
                      <tr
                        key={reg.state}
                        className="border-b border-[#edf4f1]"
                      >
                        <td className="py-2.5 pr-4 font-semibold text-[#12372a]">
                          {reg.state}
                        </td>
                        <td className="py-2.5 pr-4">{reg.projects_count}</td>
                        <td className="py-2.5 pr-4">
                          {reg.mapped_projects_count}
                        </td>
                        <td className="py-2.5 pr-4">
                          {reg.geospatial_sites_count}
                        </td>
                        <td className="py-2.5 pr-4 text-[#0f766e]">
                          {reg.evidence_verified}
                        </td>
                        <td className="py-2.5 text-[#9a3f28]">
                          {reg.confirmed_discrepancies}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Card>
            )}

            <div className="rounded-xl border border-[#d8e3df] bg-[#f7faf8] p-4 text-xs text-[#517166]">
              {mapData.disclaimer}
            </div>
          </>
        )}
      </div>
    </DashboardShell>
  );
}

export default function GeospatialPage() {
  return (
    <Suspense
      fallback={
        <DashboardShell>
          <p className="text-sm text-[#517166]">Loading geospatial map…</p>
        </DashboardShell>
      }
    >
      <GeospatialContent />
    </Suspense>
  );
}
