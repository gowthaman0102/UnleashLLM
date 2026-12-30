"use client";

import { useState } from "react";

import { EvidenceExtractionPanel } from "@/components/evidence-extraction-panel";
import { EvidenceReviewPanel } from "@/components/evidence-review-panel";

type Props = {
  projectId: string;
  documentsRefreshToken?: number;
  onEvidenceChanged?: () => void;
};

export function ProjectEvidenceWorkspace({
  projectId,
  documentsRefreshToken = 0,
  onEvidenceChanged,
}: Props) {
  const [evidenceRefreshToken, setEvidenceRefreshToken] = useState(0);

  function bumpEvidence() {
    setEvidenceRefreshToken((count) => count + 1);
    onEvidenceChanged?.();
  }

  return (
    <div className="space-y-5">
      <EvidenceExtractionPanel
        projectId={projectId}
        refreshToken={documentsRefreshToken}
        onExtractionCompleted={bumpEvidence}
      />
      <EvidenceReviewPanel
        projectId={projectId}
        refreshToken={evidenceRefreshToken}
        onReviewUpdated={bumpEvidence}
      />
    </div>
  );
}
