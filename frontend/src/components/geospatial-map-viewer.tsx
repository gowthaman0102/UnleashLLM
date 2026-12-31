"use client";

import "maplibre-gl/dist/maplibre-gl.css";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { reviewGeospatialSite } from "@/lib/api";
import type {
  GeoJSONFeature,
  GeospatialMapResponse,
  SiteVerificationStatus,
} from "@/types/geospatial";

const INDICATOR_COLORS: Record<string, string> = {
  evidence_verified: "#0f766e",
  evidence_submitted_unreviewed: "#2b6cb0",
  no_evidence_submitted: "#517166",
  potential_discrepancy_identified: "#b45309",
  discrepancy_confirmed: "#b4432a",
};

const INDICATOR_LEGEND: { key: string; label: string; color: string }[] = [
  { key: "evidence_verified", label: "Evidence verified", color: "#0f766e" },
  {
    key: "evidence_submitted_unreviewed",
    label: "Submitted, awaiting review",
    color: "#2b6cb0",
  },
  {
    key: "no_evidence_submitted",
    label: "No evidence submitted",
    color: "#517166",
  },
  {
    key: "potential_discrepancy_identified",
    label: "Potential discrepancy",
    color: "#b45309",
  },
  {
    key: "discrepancy_confirmed",
    label: "Confirmed discrepancy",
    color: "#b4432a",
  },
];

function canUseWebGL(): boolean {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return false;
  }
  if (
    typeof navigator !== "undefined" &&
    /jsdom/i.test(navigator.userAgent || "")
  ) {
    return false;
  }
  try {
    const canvas = document.createElement("canvas");
    return Boolean(
      canvas.getContext("webgl2") ||
        canvas.getContext("webgl") ||
        canvas.getContext("experimental-webgl"),
    );
  } catch {
    return false;
  }
}

function buildInlineMapStyle(showOsmTiles: boolean) {
  const sources: Record<string, object> = showOsmTiles
    ? {
        "osm-raster": {
          type: "raster",
          tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
          tileSize: 256,
          attribution: "© OpenStreetMap contributors",
        },
      }
    : {};

  const layers: object[] = [
    {
      id: "background",
      type: "background",
      paint: {
        "background-color": "#edf4f1",
      },
    },
  ];
  if (showOsmTiles) {
    layers.push({
      id: "osm-layer",
      type: "raster",
      source: "osm-raster",
      paint: { "raster-opacity": 0.72 },
    });
  }
  return {
    version: 8 as const,
    sources,
    layers,
  };
}

type GeospatialMapViewerProps = {
  data: GeospatialMapResponse;
  onSiteReviewed?: () => void;
};

export function GeospatialMapViewer({
  data,
  onSiteReviewed,
}: GeospatialMapViewerProps) {
  const features = data.geojson.features;
  const [selectedId, setSelectedId] = useState<string | null>(
    features[0]?.id ?? null,
  );
  const [zoomFactor, setZoomFactor] = useState<number>(1);
  const [showOsmTiles, setShowOsmTiles] = useState<boolean>(false);
  const [webglActive, setWebglActive] = useState<boolean>(false);
  const [reviewLoading, setReviewLoading] = useState<boolean>(false);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const mapContainerRef = useRef<HTMLDivElement | null>(null);

  const selectedFeature: GeoJSONFeature | null = useMemo(() => {
    if (features.length === 0) return null;
    return features.find((item) => item.id === selectedId) ?? features[0];
  }, [features, selectedId]);

  useEffect(() => {
    if (!canUseWebGL() || !mapContainerRef.current || features.length === 0) {
      return;
    }

    let cancelled = false;
    let mapInstance: { remove: () => void } | null = null;

    void import("maplibre-gl")
      .then((mod) => {
        if (cancelled || !mapContainerRef.current) return;
        const maplibregl =
          ("default" in mod
            ? (mod as unknown as { default: typeof mod }).default
            : null) ?? mod;
        const bbox = data.geojson.bbox;
        const center: [number, number] = bbox
          ? [(bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2]
          : features[0].geometry.coordinates;

        const map = new maplibregl.Map({
          container: mapContainerRef.current,
          style: buildInlineMapStyle(showOsmTiles) as never,
          center,
          zoom: bbox && bbox[0] === bbox[2] && bbox[1] === bbox[3] ? 10 : 5,
        });
        map.addControl(new maplibregl.NavigationControl(), "top-right");

        map.on("load", () => {
          if (cancelled) return;
          map.addSource("terratrace-features", {
            type: "geojson",
            data: data.geojson as never,
          });
          map.addLayer({
            id: "terratrace-markers",
            type: "circle",
            source: "terratrace-features",
            paint: {
              "circle-radius": [
                "case",
                ["==", ["get", "feature_kind"], "project_anchor"],
                10,
                ["==", ["get", "feature_kind"], "geospatial_site"],
                7,
                5,
              ],
              "circle-color": [
                "match",
                ["get", "indicator_status"],
                "evidence_verified",
                "#0f766e",
                "evidence_submitted_unreviewed",
                "#2b6cb0",
                "potential_discrepancy_identified",
                "#b45309",
                "discrepancy_confirmed",
                "#b4432a",
                "#517166",
              ],
              "circle-stroke-width": 2,
              "circle-stroke-color": "#ffffff",
            },
          });

          if (bbox && (bbox[0] !== bbox[2] || bbox[1] !== bbox[3])) {
            map.fitBounds(
              [
                [bbox[0], bbox[1]],
                [bbox[2], bbox[3]],
              ],
              { padding: 48, maxZoom: 12, duration: 0 },
            );
          }

          map.on("click", "terratrace-markers", (ev: unknown) => {
            const eventObj = ev as { features?: Array<{ id?: string | number }> };
            const clickedId = eventObj.features?.[0]?.id;
            if (clickedId !== undefined) {
              setSelectedId(String(clickedId));
            }
          });
          setWebglActive(true);
        });

        mapInstance = map;
      })
      .catch(() => {
        if (!cancelled) {
          setWebglActive(false);
        }
      });

    return () => {
      cancelled = true;
      if (mapInstance) {
        mapInstance.remove();
      }
      setWebglActive(false);
    };
  }, [data, features, showOsmTiles]);

  // Normalized SVG coordinates for accessible offline / non-WebGL spatial viewport
  const svgPoints = useMemo(() => {
    if (features.length === 0) return [];
    const lons = features.map((f) => f.geometry.coordinates[0]);
    const lats = features.map((f) => f.geometry.coordinates[1]);
    const minLon = Math.min(...lons);
    const maxLon = Math.max(...lons);
    const minLat = Math.min(...lats);
    const maxLat = Math.max(...lats);
    const midLon = (minLon + maxLon) / 2;
    const midLat = (minLat + maxLat) / 2;
    const spanLon = Math.max(maxLon - minLon, 0.25) / zoomFactor;
    const spanLat = Math.max(maxLat - minLat, 0.25) / zoomFactor;

    return features.map((f) => {
      const [lon, lat] = f.geometry.coordinates;
      const nx = 320 + ((lon - midLon) / spanLon) * 440;
      const ny = 180 - ((lat - midLat) / spanLat) * 240;
      return {
        feature: f,
        cx: Math.max(24, Math.min(616, nx)),
        cy: Math.max(24, Math.min(336, ny)),
      };
    });
  }, [features, zoomFactor]);

  async function handleSiteDecision(
    siteId: string,
    decision: SiteVerificationStatus,
  ) {
    setReviewLoading(true);
    setReviewError(null);
    try {
      await reviewGeospatialSite(siteId, { decision });
      onSiteReviewed?.();
    } catch (cause) {
      setReviewError(
        cause instanceof Error
          ? cause.message
          : "Unable to record location review.",
      );
    } finally {
      setReviewLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <div
        role="status"
        className="rounded-xl border border-[#d8cbb5] bg-[#fffaf0] px-4 py-3 text-xs text-[#6f4c12]"
      >
        <strong className="font-semibold">
          Satellite verification status ({data.satellite_integration.status}):{" "}
        </strong>
        {data.satellite_integration.message}
      </div>

      <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
        <Card className="p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-3">
            <div>
              <h2 className="text-base font-semibold text-[#12372a]">
                Spatial Accountability Map
              </h2>
              <p className="text-xs text-[#517166]">
                {features.length} mapped GeoJSON features ·{" "}
                {webglActive
                  ? "MapLibre WebGL active"
                  : "Interactive coordinate viewport"}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <label className="flex items-center gap-1.5 text-xs text-[#517166]">
                <input
                  type="checkbox"
                  checked={showOsmTiles}
                  onChange={(event) => setShowOsmTiles(event.target.checked)}
                />
                OSM raster overlay
              </label>
              <Button
                type="button"
                variant="secondary"
                className="min-h-8 px-2.5 text-xs"
                onClick={() => setZoomFactor((z) => Math.min(4, z * 1.4))}
              >
                Zoom in
              </Button>
              <Button
                type="button"
                variant="secondary"
                className="min-h-8 px-2.5 text-xs"
                onClick={() => setZoomFactor((z) => Math.max(0.5, z / 1.4))}
              >
                Zoom out
              </Button>
              <Button
                type="button"
                variant="secondary"
                className="min-h-8 px-2.5 text-xs"
                onClick={() => setZoomFactor(1)}
              >
                Reset extent
              </Button>
            </div>
          </div>

          {features.length === 0 ? (
            <div className="flex h-80 items-center justify-center rounded-lg border border-dashed border-[#cbdad5] bg-[#f7faf8] p-6 text-center text-sm text-[#517166]">
              No mapped coordinates match the current spatial filters.
            </div>
          ) : (
            <div className="relative h-88 overflow-hidden rounded-lg border border-[#d8e3df] bg-[#edf4f1]">
              <div
                ref={mapContainerRef}
                className={`absolute inset-0 ${webglActive ? "block" : "hidden"}`}
              />
              {!webglActive && (
                <svg
                  viewBox="0 0 640 360"
                  className="h-full w-full"
                  role="img"
                  aria-label="Geospatial feature distribution canvas"
                >
                  {[90, 180, 270].map((y) => (
                    <line
                      key={`h-${y}`}
                      x1={0}
                      y1={y}
                      x2={640}
                      y2={y}
                      stroke="#d5e3de"
                      strokeDasharray="4 4"
                    />
                  ))}
                  {[160, 320, 480].map((x) => (
                    <line
                      key={`v-${x}`}
                      x1={x}
                      y1={0}
                      x2={x}
                      y2={360}
                      stroke="#d5e3de"
                      strokeDasharray="4 4"
                    />
                  ))}
                  {svgPoints.map(({ feature, cx, cy }) => {
                    const kind = String(feature.properties.feature_kind ?? "");
                    const ind = String(
                      feature.properties.indicator_status ?? "",
                    );
                    const color = INDICATOR_COLORS[ind] ?? "#517166";
                    const isSelected = selectedFeature?.id === feature.id;
                    const radius =
                      kind === "project_anchor"
                        ? 10
                        : kind === "geospatial_site"
                          ? 7
                          : 5;
                    const featureLabel = `${String(feature.properties.name ?? feature.id)} (${feature.geometry.coordinates[1].toFixed(4)}, ${feature.geometry.coordinates[0].toFixed(4)})`;
                    return (
                      <g key={feature.id}>
                        {kind === "geospatial_site" &&
                          feature.properties.spatial_alignment_status ===
                            "outside_advisory_buffer" && (
                            <circle
                              cx={cx}
                              cy={cy}
                              r={15}
                              fill="none"
                              stroke="#b45309"
                              strokeDasharray="3 2"
                              strokeWidth={1.5}
                            />
                          )}
                        <circle
                          cx={cx}
                          cy={cy}
                          r={isSelected ? radius + 3 : radius}
                          fill={color}
                          stroke={isSelected ? "#12372a" : "#ffffff"}
                          strokeWidth={isSelected ? 3 : 2}
                          tabIndex={0}
                          role="button"
                          aria-label={featureLabel}
                          aria-pressed={isSelected}
                          className="cursor-pointer focus:outline-none"
                          onClick={() => setSelectedId(feature.id)}
                          onKeyDown={(event) => {
                            if (event.key === "Enter" || event.key === " ") {
                              event.preventDefault();
                              setSelectedId(feature.id);
                            }
                          }}
                        >
                          <title>{featureLabel}</title>
                        </circle>
                      </g>
                    );
                  })}
                </svg>
              )}
              {data.geojson.bbox && (
                <div className="pointer-events-none absolute bottom-2 left-2 rounded bg-white/90 px-2 py-1 text-[11px] text-[#517166]">
                  BBox: [{data.geojson.bbox.map((v) => v.toFixed(3)).join(", ")}]
                </div>
              )}
            </div>
          )}

          <ul
            aria-label="Map marker status legend"
            className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-[#517166]"
          >
            {INDICATOR_LEGEND.map((item) => (
              <li key={item.key} className="flex items-center gap-1.5">
                <span
                  aria-hidden="true"
                  className="inline-block h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: item.color }}
                />
                {item.label}
              </li>
            ))}
          </ul>

          {features.length > 0 && (
            <div className="mt-3 flex max-h-28 flex-wrap gap-2 overflow-y-auto">
              {features.map((f) => {
                const active = selectedFeature?.id === f.id;
                return (
                  <button
                    key={f.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setSelectedId(f.id)}
                    className={`rounded-md border px-2.5 py-1 text-xs font-medium ${
                      active
                        ? "border-[#12372a] bg-[#12372a] text-white"
                        : "border-[#cbdad5] bg-[#f7faf8] text-[#12372a]"
                    }`}
                  >
                    {String(f.properties.name ?? f.id)}
                  </button>
                );
              })}
            </div>
          )}
        </Card>

        <Card className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-[#12372a]">
              Selected spatial feature
            </h2>
            {selectedFeature && (
              <Badge tone="teal">
                {String(selectedFeature.properties.feature_kind ?? "feature").replaceAll("_", " ")}
              </Badge>
            )}
          </div>

          {!selectedFeature ? (
            <p className="text-sm text-[#517166]">
              Select any project anchor, monitoring site, or geo-tagged evidence
              marker to inspect coordinates, provenance, and buffer distance.
            </p>
          ) : (
            <div className="space-y-3 text-sm">
              <div>
                <p className="font-semibold text-[#12372a]">
                  {String(selectedFeature.properties.name ?? "")}
                </p>
                {typeof selectedFeature.properties.project_name === "string" && (
                  <p className="text-xs text-[#517166]">
                    Project: {selectedFeature.properties.project_name}
                  </p>
                )}
              </div>

              <dl className="grid grid-cols-2 gap-2 rounded-lg border border-[#e2ece8] bg-[#f9fbfa] p-3 text-xs">
                <div>
                  <dt className="text-[#517166]">Latitude</dt>
                  <dd className="font-mono font-semibold text-[#12372a]">
                    {selectedFeature.geometry.coordinates[1].toFixed(6)}
                  </dd>
                </div>
                <div>
                  <dt className="text-[#517166]">Longitude</dt>
                  <dd className="font-mono font-semibold text-[#12372a]">
                    {selectedFeature.geometry.coordinates[0].toFixed(6)}
                  </dd>
                </div>
                {selectedFeature.properties.distance_from_project_km !== null &&
                  selectedFeature.properties.distance_from_project_km !==
                    undefined && (
                    <div>
                      <dt className="text-[#517166]">Distance from centroid</dt>
                      <dd className="font-semibold text-[#12372a]">
                        {String(
                          selectedFeature.properties.distance_from_project_km,
                        )}{" "}
                        km
                      </dd>
                    </div>
                  )}
                {typeof selectedFeature.properties.spatial_alignment_status ===
                  "string" && (
                  <div>
                    <dt className="text-[#517166]">Spatial buffer status</dt>
                    <dd className="font-semibold text-[#12372a]">
                      {selectedFeature.properties.spatial_alignment_status.replaceAll(
                        "_",
                        " ",
                      )}
                    </dd>
                  </div>
                )}
                {typeof selectedFeature.properties.source_document_filename ===
                  "string" && (
                  <div className="col-span-2">
                    <dt className="text-[#517166]">Source provenance</dt>
                    <dd className="font-medium text-[#12372a]">
                      {selectedFeature.properties.source_document_filename}
                      {selectedFeature.properties.source_page
                        ? ` · p.${String(selectedFeature.properties.source_page)}`
                        : ""}
                      {selectedFeature.properties.source_reference
                        ? ` · ${String(selectedFeature.properties.source_reference)}`
                        : ""}
                    </dd>
                  </div>
                )}
              </dl>

              {selectedFeature.properties.feature_kind === "geospatial_site" &&
                typeof selectedFeature.properties.site_id === "string" && (
                  <div className="space-y-2 border-t border-[#e2ece8] pt-3">
                    <p className="text-xs font-medium text-[#517166]">
                      Verification status:{" "}
                      <strong className="text-[#12372a]">
                        {String(selectedFeature.properties.verification_status)}
                      </strong>
                    </p>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        disabled={reviewLoading}
                        className="min-h-9 px-3 text-xs"
                        onClick={() =>
                          handleSiteDecision(
                            String(selectedFeature.properties.site_id),
                            "verified",
                          )
                        }
                      >
                        Verify location
                      </Button>
                      <Button
                        type="button"
                        variant="secondary"
                        disabled={reviewLoading}
                        className="min-h-9 px-3 text-xs"
                        onClick={() =>
                          handleSiteDecision(
                            String(selectedFeature.properties.site_id),
                            "disputed",
                          )
                        }
                      >
                        Dispute location
                      </Button>
                    </div>
                    {reviewError && (
                      <p className="text-xs text-[#9a3f28]">{reviewError}</p>
                    )}
                  </div>
                )}

              {typeof selectedFeature.properties.project_id === "string" && (
                <div className="flex flex-wrap gap-2 pt-1 text-xs">
                  <Link
                    href={`/projects/${selectedFeature.properties.project_id}`}
                    className="font-semibold text-[#0f766e] hover:underline"
                  >
                    Open project workspace →
                  </Link>
                  <Link
                    href={`/projects/${selectedFeature.properties.project_id}/accountability`}
                    className="font-semibold text-[#12372a] hover:underline"
                  >
                    Accountability view →
                  </Link>
                </div>
              )}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
