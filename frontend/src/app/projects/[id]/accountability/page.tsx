"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { DashboardShell } from "@/components/dashboard-shell";
import { ProjectAccountabilityWorkspace } from "@/components/project-accountability-workspace";
import { Badge } from "@/components/ui/badge";
import { fetchProject } from "@/lib/api";
import type { Project } from "@/types/project";

function ProjectAccountabilityContent() {
  const params = useParams<{ id: string }>();
  const [project, setProject] = useState<Project | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchProject(params.id)
      .then(setProject)
      .catch((cause) =>
        setError(
          cause instanceof Error ? cause.message : "Unable to load project.",
        ),
      )
      .finally(() => setLoading(false));
  }, [params.id]);

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <Badge tone="teal">Phase 5 · Accountability & drift</Badge>
            <h1 className="mt-3 text-3xl font-semibold tracking-tight text-[#12372a]">
              {project ? project.name : "Project accountability"}
            </h1>
            {project && (
              <p className="mt-1 text-sm text-[#517166]">
                {project.project_type} · {project.proponent ?? "Proponent n/a"}{" "}
                · {project.location ?? "Location n/a"}
              </p>
            )}
          </div>
          <Link
            href={`/projects/${params.id}`}
            className="inline-flex min-h-11 items-center justify-center rounded-lg border border-[#b8cbc5] bg-white px-4 text-sm font-semibold text-[#12372a]"
          >
            Back to project documents & commitments
          </Link>
        </div>

        {loading && (
          <p className="text-sm text-[#517166]">Loading project workspace…</p>
        )}
        {error && (
          <div className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-4 text-sm text-[#7a3926]">
            {error}
          </div>
        )}

        {!loading && !error && project && (
          <ProjectAccountabilityWorkspace projectId={project.id} />
        )}
      </div>
    </DashboardShell>
  );
}

export default function ProjectAccountabilityPage() {
  return (
    <Suspense
      fallback={
        <DashboardShell>
          <p className="text-sm text-[#517166]">Loading accountability view…</p>
        </DashboardShell>
      }
    >
      <ProjectAccountabilityContent />
    </Suspense>
  );
}
