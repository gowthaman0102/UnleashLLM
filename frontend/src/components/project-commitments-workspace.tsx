"use client";

import { useState } from "react";

import { CommitmentExtractionPanel } from "@/components/commitment-extraction-panel";
import { CommitmentOverviewCard } from "@/components/commitment-overview-card";
import { CommitmentReviewPanel } from "@/components/commitment-review-panel";

type Props = {
  projectId: string;
  documentsRefreshToken?: number;
};

export function ProjectCommitmentsWorkspace({
  projectId,
  documentsRefreshToken = 0,
}: Props) {
  const [commitmentRefreshToken, setCommitmentRefreshToken] = useState(0);

  function bumpCommitments() {
    setCommitmentRefreshToken((count) => count + 1);
  }

  return (
    <div className="space-y-5">
      <CommitmentOverviewCard
        projectId={projectId}
        refreshToken={commitmentRefreshToken}
      />
      <CommitmentExtractionPanel
        projectId={projectId}
        refreshToken={documentsRefreshToken}
        onExtractionCompleted={bumpCommitments}
      />
      <CommitmentReviewPanel
        projectId={projectId}
        refreshToken={commitmentRefreshToken}
        onReviewUpdated={bumpCommitments}
      />
    </div>
  );
}
