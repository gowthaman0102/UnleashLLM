"use client";

import { useCallback, useState } from "react";

import { CommitmentEvidenceMatchPanel } from "@/components/commitment-evidence-match-panel";
import { DriftFindingsPanel } from "@/components/drift-findings-panel";
import { ProjectAccountabilityDashboard } from "@/components/project-accountability-dashboard";
import type { ProjectAccountabilityDashboard as DashboardData } from "@/types/accountability";

type Props = {
  projectId: string;
  externalRefreshToken?: number;
};

export function ProjectAccountabilityWorkspace({
  projectId,
  externalRefreshToken = 0,
}: Props) {
  const [refreshToken, setRefreshToken] = useState(0);
  const [reassessmentNeeded, setReassessmentNeeded] = useState(false);
  const [reassessmentReason, setReassessmentReason] = useState<string | null>(
    null,
  );

  const combinedToken = refreshToken + externalRefreshToken;

  const bump = useCallback(() => {
    setRefreshToken((c) => c + 1);
  }, []);

  const handleDashboardLoaded = useCallback((dash: DashboardData) => {
    setReassessmentNeeded(dash.reassessment_needed);
    setReassessmentReason(dash.reassessment_reason);
  }, []);

  return (
    <div className="space-y-5">
      <ProjectAccountabilityDashboard
        projectId={projectId}
        refreshToken={combinedToken}
        onDataLoaded={handleDashboardLoaded}
      />
      <CommitmentEvidenceMatchPanel
        projectId={projectId}
        refreshToken={combinedToken}
        reassessmentNeeded={reassessmentNeeded}
        reassessmentReason={reassessmentReason}
        onUpdated={bump}
      />
      <DriftFindingsPanel
        projectId={projectId}
        refreshToken={combinedToken}
        onUpdated={bump}
      />
    </div>
  );
}
