export type GeospatialSiteType =
  | "project_boundary"
  | "monitoring_station"
  | "plantation_plot"
  | "discharge_point"
  | "waste_facility"
  | "community_receptor"
  | "reference_site";

export type CoordinateSource =
  | "manual_entry"
  | "document_extracted"
  | "project_centroid"
  | "field_gps";

export type PrecisionLabel = "exact_gps" | "approximate" | "district_centroid";

export type SiteVerificationStatus =
  | "pending_verification"
  | "verified"
  | "disputed";

export type GeospatialSiteCreate = {
  name: string;
  site_type: GeospatialSiteType;
  latitude: number;
  longitude: number;
  buffer_radius_km?: number | null;
  coordinate_source?: CoordinateSource;
  precision_label?: PrecisionLabel;
  commitment_id?: string | null;
  evidence_id?: string | null;
  source_document_id?: string | null;
  source_page?: number | null;
  source_reference?: string | null;
  notes?: string | null;
};

export type GeospatialSiteUpdate = Partial<GeospatialSiteCreate>;

export type GeospatialSiteReviewRequest = {
  decision: SiteVerificationStatus;
  reviewer_notes?: string | null;
};

export type EvidenceCoordinatesUpdate = {
  latitude: number | null;
  longitude: number | null;
  spatial_precision?: PrecisionLabel | null;
};

export type GeospatialSite = {
  id: string;
  project_id: string;
  commitment_id: string | null;
  evidence_id: string | null;
  source_document_id: string | null;
  source_document_filename: string | null;
  name: string;
  site_type: GeospatialSiteType | string;
  latitude: string;
  longitude: string;
  buffer_radius_km: string | null;
  coordinate_source: string;
  precision_label: string;
  source_page: number | null;
  source_reference: string | null;
  verification_status: SiteVerificationStatus | string;
  reviewed_at: string | null;
  reviewer_notes: string | null;
  notes: string | null;
  distance_from_project_km: number | null;
  spatial_alignment_status: string;
  created_at: string;
  updated_at: string;
};

export type SatelliteIntegrationStatus = {
  available: boolean;
  status: "unavailable" | string;
  provider: string | null;
  message: string;
};

export type RegionalSpatialSummary = {
  state: string;
  projects_count: number;
  mapped_projects_count: number;
  unmapped_projects_count: number;
  geospatial_sites_count: number;
  approved_commitments: number;
  evidence_verified: number;
  potential_discrepancies: number;
  confirmed_discrepancies: number;
};

export type SpatialReviewAlert = {
  alert_type: string;
  severity: "info" | "advisory" | string;
  project_id: string;
  project_name: string;
  entity_type: string;
  entity_id: string;
  entity_name: string;
  distance_km: number | null;
  threshold_km: number | null;
  message: string;
};

export type UnmappedProjectSummary = {
  id: string;
  name: string;
  location: string;
  state: string | null;
  district: string | null;
  status: string;
};

export type GeoJSONFeature = {
  type: "Feature";
  id: string;
  geometry: {
    type: "Point";
    coordinates: [number, number];
  };
  properties: Record<string, unknown>;
};

export type GeoJSONFeatureCollection = {
  type: "FeatureCollection";
  bbox: [number, number, number, number] | null;
  features: GeoJSONFeature[];
};

export type GeospatialMapSummary = {
  total_projects: number;
  filtered_projects: number;
  mapped_projects: number;
  unmapped_projects: number;
  geospatial_sites_total: number;
  verified_sites: number;
  disputed_sites: number;
  geo_tagged_evidence_total: number;
  outside_buffer_alerts: number;
  states_represented: number;
};

export type GeospatialMapResponse = {
  generated_at: string;
  summary: GeospatialMapSummary;
  geojson: GeoJSONFeatureCollection;
  regional_breakdown: RegionalSpatialSummary[];
  unmapped_projects_list: UnmappedProjectSummary[];
  spatial_alerts: SpatialReviewAlert[];
  satellite_integration: SatelliteIntegrationStatus;
  disclaimer: string;
};

export type GeospatialMapFilters = {
  project_id?: string;
  state?: string;
  status?: string;
  indicator_status?: string;
  site_type?: string;
  bbox?: string;
  near_lat?: number;
  near_lon?: number;
  radius_km?: number;
};
