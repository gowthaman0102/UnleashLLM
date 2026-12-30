export type PeriodGranularity = "month" | "quarter";

export type AttentionLevel = "low" | "moderate" | "elevated" | "critical_review";

export type AnalyticsFilters = {
  project_id?: string;
  status?: string;
  state?: string;
  category?: string;
  date_from?: string;
  date_to?: string;
  granularity?: PeriodGranularity;
};

export type ProjectFilterOption = {
  id: string;
  name: string;
  state: string | null;
  status: string;
};

export type AnalyticsFacets = {
  available_states: string[];
  available_categories: string[];
  available_statuses: string[];
  projects: ProjectFilterOption[];
};

export type PortfolioAnalyticsSummary = {
  projects_count: number;
  filtered_projects_count: number;
  mapped_projects_count: number;
  unmapped_projects_count: number;
  documents_total: number;
  approved_commitments: number;
  pending_commitments: number;
  evidence_total: number;
  evidence_verified: number;
  evidence_unverified: number;
  commitments_awaiting_evidence: number;
  pending_human_reviews: number;
  potential_discrepancies: number;
  confirmed_discrepancies: number;
  missed_reporting_periods_total: number;
  geospatial_sites_total: number;
  geospatial_sites_verified: number;
  evidence_coverage_pct: number;
};

export type CategoryAnalyticsRow = {
  category: string;
  commitments_count: number;
  awaiting_evidence_count: number;
  evidence_verified_count: number;
  potential_discrepancies_count: number;
  confirmed_discrepancies_count: number;
  coverage_pct: number;
};

export type EvidenceTierAnalyticsRow = {
  tier: string;
  total: number;
  approved: number;
  pending_review: number;
  rejected_or_correction: number;
};

export type FindingClassificationRow = {
  finding_type: string;
  total: number;
  potential_discrepancy: number;
  confirmed_discrepancy: number;
  dismissed: number;
  no_discrepancy: number;
};

export type ReportingTrendPoint = {
  period: string;
  documents_uploaded: number;
  evidence_reported: number;
  findings_flagged: number;
  human_reviews_completed: number;
};

export type ProjectAnalyticsComparisonRow = {
  project_id: string;
  project_name: string;
  project_type: string;
  state: string | null;
  status: string;
  has_coordinates: boolean;
  geospatial_sites_count: number;
  approved_commitments: number;
  evidence_verified: number;
  awaiting_evidence: number;
  pending_human_reviews: number;
  potential_discrepancies: number;
  confirmed_discrepancies: number;
  evidence_coverage_pct: number;
  dominant_indicator: string;
  attention_level: AttentionLevel;
};

export type PortfolioAnalyticsResponse = {
  generated_at: string;
  filters: {
    project_id: string | null;
    status: string | null;
    state: string | null;
    category: string | null;
    date_from: string | null;
    date_to: string | null;
    granularity: PeriodGranularity;
  };
  facets: AnalyticsFacets;
  summary: PortfolioAnalyticsSummary;
  indicator_breakdown: Record<string, number>;
  category_breakdown: CategoryAnalyticsRow[];
  evidence_tier_breakdown: EvidenceTierAnalyticsRow[];
  finding_classification_breakdown: FindingClassificationRow[];
  reporting_trends: ReportingTrendPoint[];
  project_comparisons: ProjectAnalyticsComparisonRow[];
  disclaimer: string;
};
