"use client";

import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { fetchLlmHealth, fetchProjectCommitmentSummary } from "@/lib/api";
import type {
  LLMHealthResponse,
  ProjectCommitmentSummary,
} from "@/types/commitment";

type Props = {
  projectId: string;
  refreshToken?: number;
};

export function CommitmentOverviewCard({
  projectId,
  refreshToken = 0,
}: Props) {
  const [summary, setSummary] = useState<ProjectCommitmentSummary | null>(null);
  const [llmHealth, setLlmHealth] = useState<LLMHealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchProjectCommitmentSummary(projectId)
      .then((data) => {
        if (active) {
          setSummary(data);
          setError(null);
        }
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Unable to load commitment overview.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    fetchLlmHealth()
      .then((data) => {
        if (active) setLlmHealth(data);
      })
      .catch(() => {
        if (active) setLlmHealth(null);
      });

    return () => {
      active = false;
    };
  }, [projectId, refreshToken]);

  return (
    <Card>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-[#12372a]">
            Environmental commitment overview
          </h2>
          <p className="mt-1 text-sm text-[#517166]">
            AI-extracted candidates require human verification before they are
            marked approved.
          </p>
        </div>
        {llmHealth && (
          <Badge tone={llmHealth.status === "healthy" ? "teal" : "neutral"}>
            Ollama · {llmHealth.llm.model} ·{" "}
            {llmHealth.llm.model_available ? "ready" : llmHealth.llm.status}
          </Badge>
        )}
      </div>

      {loading && (
        <p className="mt-4 text-sm text-[#517166]">
          Loading commitment metrics…
        </p>
      )}
      {error && (
        <p className="mt-4 rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-3 text-sm text-[#7a3926]">
          {error}
        </p>
      )}
      {!loading && !error && summary && (
        <>
          <div className="mt-5 grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {[
              {
                label: "Total candidates",
                value: summary.total_candidates,
                tone: "text-[#12372a]",
              },
              {
                label: "Pending review",
                value: summary.pending_review,
                tone: "text-[#92400e]",
              },
              {
                label: "Approved",
                value: summary.approved,
                tone: "text-[#0f766e]",
              },
              {
                label: "Needs correction",
                value: summary.needs_correction,
                tone: "text-[#92400e]",
              },
              {
                label: "Rejected",
                value: summary.rejected,
                tone: "text-[#9a3f28]",
              },
              {
                label: "Failed AI jobs",
                value: summary.failed_extraction_jobs,
                tone: "text-[#9a3f28]",
              },
            ].map((metric) => (
              <div
                key={metric.label}
                className="rounded-lg border border-[#d8e3df] bg-[#f7faf8] p-3"
              >
                <p className="text-xs font-medium text-[#517166]">
                  {metric.label}
                </p>
                <p className={`mt-1 text-2xl font-semibold ${metric.tone}`}>
                  {metric.value}
                </p>
              </div>
            ))}
          </div>

          {Object.keys(summary.categories).length > 0 && (
            <div className="mt-4 flex flex-wrap gap-2">
              {Object.entries(summary.categories).map(([category, count]) => (
                <Badge key={category} tone="neutral">
                  {category.replaceAll("_", " ")}: {count}
                </Badge>
              ))}
            </div>
          )}
        </>
      )}
    </Card>
  );
}
