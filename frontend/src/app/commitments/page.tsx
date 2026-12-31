"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { DashboardShell } from "@/components/dashboard-shell";
import { ProjectCommitmentsWorkspace } from "@/components/project-commitments-workspace";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { fetchProjects } from "@/lib/api";
import type { Project } from "@/types/project";

export default function CommitmentsHubPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchProjects()
      .then((items) => {
        if (!active) return;
        setProjects(items);
        setSelectedProjectId((current) => current || items[0]?.id || "");
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error ? cause.message : "Unable to load projects.",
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
            <Badge tone="teal">Commitment verification · Human review</Badge>
            <h1 className="mt-4 text-3xl font-semibold tracking-tight text-[#12372a]">
              Environmental commitments
            </h1>
            <p className="mt-2 text-sm text-[#517166]">
              Select a project to extract commitments with local Qwen3, inspect
              source excerpts, and record human review decisions.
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
              Create a project and upload extracted documents to begin
              commitment review.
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
                  aria-label="Select project for commitments"
                  value={selectedProjectId}
                  onChange={(event) => setSelectedProjectId(event.target.value)}
                  className="mt-2 min-h-11 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
                >
                  {projects.map((project) => (
                    <option key={project.id} value={project.id}>
                      {project.name} · {project.location}
                    </option>
                  ))}
                </select>
              </label>
            </Card>

            {selectedProjectId && (
              <ProjectCommitmentsWorkspace projectId={selectedProjectId} />
            )}
          </>
        )}
      </div>
    </DashboardShell>
  );
}
