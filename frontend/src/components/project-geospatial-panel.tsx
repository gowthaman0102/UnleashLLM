"use client";

import { useCallback, useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  createGeospatialSite,
  deleteGeospatialSite,
  fetchProjectSites,
  reviewGeospatialSite,
} from "@/lib/api";
import type {
  CoordinateSource,
  GeospatialSite,
  GeospatialSiteType,
  PrecisionLabel,
  SiteVerificationStatus,
} from "@/types/geospatial";

type ProjectGeospatialPanelProps = {
  projectId: string;
  projectLatitude: string | null;
  projectLongitude: string | null;
  onChanged?: () => void;
};

export function ProjectGeospatialPanel({
  projectId,
  projectLatitude,
  projectLongitude,
  onChanged,
}: ProjectGeospatialPanelProps) {
  const [sites, setSites] = useState<GeospatialSite[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [siteType, setSiteType] =
    useState<GeospatialSiteType>("monitoring_station");
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [bufferRadiusKm, setBufferRadiusKm] = useState("10");
  const [coordinateSource, setCoordinateSource] =
    useState<CoordinateSource>("manual_entry");
  const [precisionLabel, setPrecisionLabel] =
    useState<PrecisionLabel>("exact_gps");
  const [sourceReference, setSourceReference] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [confirmDeleteSiteId, setConfirmDeleteSiteId] = useState<string | null>(null);

  const loadSites = useCallback(() => {
    fetchProjectSites(projectId)
      .then((rows) => {
        setSites(rows);
        setError(null);
      })
      .catch((cause) => {
        setError(
          cause instanceof Error
            ? cause.message
            : "Unable to load geospatial sites.",
        );
      })
      .finally(() => setLoading(false));
  }, [projectId]);

  useEffect(() => {
    loadSites();
  }, [loadSites]);

  async function handleCreateSite(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);

    const latNum = Number(latitude);
    const lonNum = Number(longitude);
    const bufNum = bufferRadiusKm.trim() === "" ? null : Number(bufferRadiusKm);

    if (!name.trim()) {
      setFormError("Site name is required.");
      return;
    }
    if (!Number.isFinite(latNum) || latNum < -90 || latNum > 90) {
      setFormError("Latitude must be a number between -90 and 90.");
      return;
    }
    if (!Number.isFinite(lonNum) || lonNum < -180 || lonNum > 180) {
      setFormError("Longitude must be a number between -180 and 180.");
      return;
    }
    if (bufNum !== null && (!Number.isFinite(bufNum) || bufNum < 0 || bufNum > 500)) {
      setFormError("Buffer radius must be between 0 and 500 km.");
      return;
    }

    setSubmitting(true);
    try {
      await createGeospatialSite(projectId, {
        name: name.trim(),
        site_type: siteType,
        latitude: latNum,
        longitude: lonNum,
        buffer_radius_km: bufNum,
        coordinate_source: coordinateSource,
        precision_label: precisionLabel,
        source_reference: sourceReference.trim() || null,
      });
      setName("");
      setLatitude("");
      setLongitude("");
      setSourceReference("");
      loadSites();
      onChanged?.();
    } catch (cause) {
      setFormError(
        cause instanceof Error
          ? cause.message
          : "Unable to create geospatial site.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleReview(siteId: string, decision: SiteVerificationStatus) {
    try {
      await reviewGeospatialSite(siteId, { decision });
      loadSites();
      onChanged?.();
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Unable to update verification.",
      );
    }
  }

  async function handleDelete(siteId: string) {
    try {
      await deleteGeospatialSite(siteId);
      setConfirmDeleteSiteId(null);
      loadSites();
      onChanged?.();
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Unable to delete site.",
      );
      setConfirmDeleteSiteId(null);
    }
  }

  return (
    <Card className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Badge tone="teal">Geospatial monitoring</Badge>
          <h2 className="mt-3 text-xl font-semibold text-[#12372a]">
            Monitored locations and coordinate verification
          </h2>
          <p className="mt-1 text-sm text-[#517166]">
            {projectLatitude && projectLongitude
              ? `Project centroid: ${projectLatitude}, ${projectLongitude} (WGS84)`
              : "Project centroid coordinates are not recorded yet; add site points or edit project coordinates."}
          </p>
        </div>
      </div>

      <form
        onSubmit={handleCreateSite}
        className="grid gap-4 rounded-xl border border-[#d8e3df] bg-[#f7faf8] p-4 sm:grid-cols-2 lg:grid-cols-4"
      >
        <label className="text-xs font-medium text-[#12372a] sm:col-span-2">
          Site or monitoring point name
          <input
            required
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="e.g., ETP Outfall Station 1"
            className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          />
        </label>

        <label className="text-xs font-medium text-[#12372a]">
          Site type
          <select
            value={siteType}
            onChange={(event) =>
              setSiteType(event.target.value as GeospatialSiteType)
            }
            className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          >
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
          Buffer radius (km)
          <input
            type="number"
            min="0"
            max="500"
            step="0.1"
            value={bufferRadiusKm}
            onChange={(event) => setBufferRadiusKm(event.target.value)}
            className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          />
        </label>

        <label className="text-xs font-medium text-[#12372a]">
          Latitude (-90 to 90)
          <input
            required
            type="number"
            step="0.000001"
            min="-90"
            max="90"
            value={latitude}
            onChange={(event) => setLatitude(event.target.value)}
            placeholder="11.664300"
            className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          />
        </label>

        <label className="text-xs font-medium text-[#12372a]">
          Longitude (-180 to 180)
          <input
            required
            type="number"
            step="0.000001"
            min="-180"
            max="180"
            value={longitude}
            onChange={(event) => setLongitude(event.target.value)}
            placeholder="78.146000"
            className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          />
        </label>

        <label className="text-xs font-medium text-[#12372a]">
          Coordinate source
          <select
            value={coordinateSource}
            onChange={(event) =>
              setCoordinateSource(event.target.value as CoordinateSource)
            }
            className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          >
            <option value="manual_entry">Manual entry</option>
            <option value="document_extracted">Document extracted</option>
            <option value="field_gps">Field GPS</option>
            <option value="project_centroid">Project centroid</option>
          </select>
        </label>

        <label className="text-xs font-medium text-[#12372a]">
          Precision
          <select
            value={precisionLabel}
            onChange={(event) =>
              setPrecisionLabel(event.target.value as PrecisionLabel)
            }
            className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          >
            <option value="exact_gps">Exact GPS</option>
            <option value="approximate">Approximate</option>
            <option value="district_centroid">District centroid</option>
          </select>
        </label>

        <label className="text-xs font-medium text-[#12372a] sm:col-span-2 lg:col-span-3">
          Source reference (optional)
          <input
            value={sourceReference}
            onChange={(event) => setSourceReference(event.target.value)}
            placeholder="e.g., EC Annex II Table 4"
            className="mt-1.5 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          />
        </label>

        <div className="flex items-end">
          <Button type="submit" disabled={submitting} className="min-h-10 w-full">
            {submitting ? "Adding…" : "Add monitoring site"}
          </Button>
        </div>

        {formError && (
          <p className="text-xs text-[#9a3f28] sm:col-span-2 lg:col-span-4">
            {formError}
          </p>
        )}
      </form>

      {loading && (
        <p className="text-sm text-[#517166]">Loading monitoring sites…</p>
      )}
      {error && (
        <div className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-3 text-sm text-[#7a3926]">
          {error}
        </div>
      )}

      {!loading && !error && sites.length === 0 && (
        <p className="text-sm text-[#517166]">
          No project-specific monitoring sites added yet.
        </p>
      )}

      {!loading && sites.length > 0 && (
        <div className="space-y-3">
          {sites.map((site) => (
            <div
              key={site.id}
              className="flex flex-col gap-3 rounded-xl border border-[#d8e3df] bg-white p-4 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="space-y-1 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-[#12372a]">
                    {site.name}
                  </span>
                  <Badge tone="neutral">
                    {site.site_type.replaceAll("_", " ")}
                  </Badge>
                  <Badge
                    tone={
                      site.verification_status === "verified"
                        ? "teal"
                        : "neutral"
                    }
                  >
                    {site.verification_status.replaceAll("_", " ")}
                  </Badge>
                  {site.spatial_alignment_status ===
                    "outside_advisory_buffer" && (
                    <span className="rounded-full bg-[#fff4e5] px-2.5 py-0.5 text-xs font-semibold text-[#9a5005]">
                      Outside advisory buffer
                    </span>
                  )}
                </div>
                <p className="font-mono text-xs text-[#517166]">
                  {site.latitude}, {site.longitude} · source:{" "}
                  {site.coordinate_source.replaceAll("_", " ")} · precision:{" "}
                  {site.precision_label.replaceAll("_", " ")}
                  {site.distance_from_project_km !== null
                    ? ` · ${site.distance_from_project_km} km from centroid`
                    : ""}
                </p>
                {site.source_reference && (
                  <p className="text-xs text-[#517166]">
                    Reference: {site.source_reference}
                  </p>
                )}
              </div>

              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  className="min-h-9 px-3 text-xs"
                  onClick={() => handleReview(site.id, "verified")}
                >
                  Verify
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  className="min-h-9 px-3 text-xs"
                  onClick={() => handleReview(site.id, "disputed")}
                >
                  Dispute
                </Button>
                {confirmDeleteSiteId === site.id ? (
                  <span
                    role="group"
                    aria-label={`Confirm removal of ${site.name}`}
                    className="inline-flex items-center gap-1.5"
                  >
                    <button
                      type="button"
                      onClick={() => void handleDelete(site.id)}
                      className="min-h-9 rounded-lg bg-[#9a3f28] px-3 text-xs font-semibold text-white hover:bg-[#7a3926]"
                    >
                      Confirm
                    </button>
                    <Button
                      type="button"
                      variant="secondary"
                      className="min-h-9 px-3 text-xs"
                      onClick={() => setConfirmDeleteSiteId(null)}
                    >
                      Cancel
                    </Button>
                  </span>
                ) : (
                  <Button
                    type="button"
                    variant="secondary"
                    className="min-h-9 px-3 text-xs text-[#9a3f28]"
                    onClick={() => setConfirmDeleteSiteId(site.id)}
                  >
                    Remove
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
