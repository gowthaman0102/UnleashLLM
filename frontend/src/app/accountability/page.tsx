"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { DashboardShell } from "@/components/dashboard-shell";
import { ProjectAccountabilityWorkspace } from "@/components/project-accountability-workspace";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { fetchGlobalAccountabilitySummary, fetchProjects } from "@/lib/api";
import type { GlobalAccountabilitySummary } from "@/types/accountability";
import type { Project } from "@/types/project";

export default function AccountabilityHubPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [globalSummary, setGlobalSummary] =
    useState<GlobalAccountabilitySummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([fetchProjects(), fetchGlobalAccountabilitySummary()])
      .then(([projList, summary]) => {
        if (!active) return;
        setProjects(projList);
        setGlobalSummary(summary);
        setSelectedProjectId((curr) => curr || projList[0]?.id || "");
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Unable to load accountability hub.",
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

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <Badge tone="teal">Phase 5 · Evidence & accountability</Badge>
            <h1 className="mt-4 text-3xl font-semibold tracking-tight text-[#12372a]">
              Environmental accountability hub
            </h1>
            <p className="mt-2 text-sm text-[#517166]">
              Compare approved commitments against submitted evidence, track
              potential vs confirmed promise drift, review amendments, and audit
              timeline history.
            </p>
          </div>
          {selectedProjectId && (
            <Link
              href={`/projects/${selectedProjectId}`}
              className="inline-flex min-h-11 items-center justify-center rounded-lg border border-[#b8cbc5] bg-white px-4 text-sm font-semibold text-[#12372a]"
            >
              Open project workspace
            </Link>
          )}
        </div>

        {globalSummary && (
          <Card>
            <p className="text-xs font-semibold uppercase tracking-wide text-[#517166]">
              Platform-wide accountability summary ({globalSummary.projects_count}{" "}
              projects)
            </p>
            <div className="mt-3 grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
              <div className="rounded-lg bg-[#f7faf8] p-3">
                <p className="text-xs text-[#517166]">Approved promises</p>
                <p className="text-xl font-semibold text-[#12372a]">
                  {globalSummary.approved_commitments}
                </p>
              </div>
              <div className="rounded-lg bg-[#f7faf8] p-3">
                <p className="text-xs text-[#517166]">Verified evidence</p>
                <p className="text-xl font-semibold text-[#12372a]">
                  {globalSummary.evidence_verified} / {globalSummary.evidence_total}
                </p>
              </div>
              <div className="rounded-lg bg-[#f7faf8] p-3">
                <p className="text-xs text-[#517166]">Awaiting evidence</p>
                <p className="text-xl font-semibold text-[#12372a]">
                  {globalSummary.commitments_awaiting_evidence}
                </p>
              </div>
              <div className="rounded-lg bg-[#f7faf8] p-3">
                <p className="text-xs text-[#517166]">Pending reviews</p>
                <p className="text-xl font-semibold text-[#12372a]">
                  {globalSummary.pending_human_reviews}
                </p>
              </div>
              <div className="rounded-lg bg-[#f7faf8] p-3">
                <p className="text-xs text-[#517166]">Potential drift</p>
                <p className="text-xl font-semibold text-[#12372a]">
                  {globalSummary.potential_discrepancies}
                </p>
              </div>
              <div className="rounded-lg bg-[#f7faf8] p-3">
                <p className="text-xs text-[#517166]">Confirmed drift</p>
                <p className="text-xl font-semibold text-[#12372a]">
                  {globalSummary.confirmed_discrepancies}
                </p>
              </div>
            </div>
          </Card>
        )}

        {loading && (
          <p className="text-sm text-[#517166]">Loading projects…</p>
        )}
        {error && (
          <div className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-4 text-sm text-[#7a3926]">
            {error}
          </div>
        )}

        {!loading && !error && projects.length === 0 && (
          <Card className="text-center">
            <h2 className="text-lg font-semibold text-[#12372a]">
              No projects available
            </h2>
            <p className="mt-2 text-sm text-[#517166]">
              Create a project to start commitment and evidence accountability
              tracking.
            </p>
            <Link
              href="/projects/new"
              className="mt-4 inline-flex min-h-11 items-center justify-center rounded-lg bg-[#12372a] px-5 text-sm font-semibold text-white"
            >
              Create project
            </Link>
          </Card>
        )}

        {!loading && !error && projects.length > 0 && (
          <>
            <Card>
              <label className="block text-sm font-medium text-[#12372a]">
                Active project
                <select
                  aria-label="Select project for accountability"
                  value={selectedProjectId}
                  onChange={(e) => setSelectedProjectId(e.target.value)}
                  className="mt-2 min-h-11 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
                >
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.project_type})
                    </option>
                  ))}
                </select>
              </label>
            </Card>

            {selectedProjectId && (
              <ProjectAccountabilityWorkspace projectId={selectedProjectId} />
            )}
          </>
        )}
      </div>
    </DashboardShell>
  );
}
