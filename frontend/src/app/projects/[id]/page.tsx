"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { DashboardShell } from "@/components/dashboard-shell";
import { DocumentUploadPanel } from "@/components/document-upload-panel";
import { ProjectAccountabilityWorkspace } from "@/components/project-accountability-workspace";
import { ProjectCommitmentsWorkspace } from "@/components/project-commitments-workspace";
import { ProjectEvidenceWorkspace } from "@/components/project-evidence-workspace";
import { ProjectGeospatialPanel } from "@/components/project-geospatial-panel";
import { ProjectMembersPanel } from "@/components/project-members-panel";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { deleteProject, fetchProject } from "@/lib/api";
import type { Project } from "@/types/project";

function ProjectDetailContent() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [project, setProject] = useState<Project | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [docsRefreshToken, setDocsRefreshToken] = useState(0);

  useEffect(() => {
    fetchProject(params.id)
      .then(setProject)
      .catch((cause) =>
        setError(cause instanceof Error ? cause.message : "Unable to load project."),
      )
      .finally(() => setLoading(false));
  }, [params.id]);

  useEffect(() => {
    if (!confirmDeleteOpen) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setConfirmDeleteOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [confirmDeleteOpen]);

  async function confirmRemove() {
    setDeleting(true);
    setError(null);
    try {
      await deleteProject(params.id);
      router.push("/projects");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to delete project.");
      setConfirmDeleteOpen(false);
    } finally {
      setDeleting(false);
    }
  }

  return (
    <DashboardShell>
      <div className="mx-auto max-w-5xl">
        {loading && <p className="text-sm text-[#517166]">Loading project…</p>}
        {error && (
          <div className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-4 text-sm text-[#7a3926]">
            {error}
          </div>
        )}
        {!loading && project && (
          <>
            <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <Badge tone="green">{project.status.replace("_", " ")}</Badge>
                <h1 className="mt-4 text-3xl font-semibold text-[#12372a]">
                  {project.name}
                </h1>
                <p className="mt-2 text-sm text-[#517166]">
                  {project.project_type} · {project.location}
                </p>
              </div>
              <div className="flex flex-wrap gap-3">
                <Link
                  href={`/reports?project_id=${project.id}`}
                  className="rounded-lg border border-[#0f766e] bg-[#edf4f1] px-4 py-2 text-sm font-semibold text-[#12372a]"
                >
                  Stakeholder reports
                </Link>
                <Link
                  href={`/projects/${project.id}/edit`}
                  className="rounded-lg border border-[#b8cbc5] px-4 py-2 text-sm font-semibold text-[#12372a]"
                >
                  Edit
                </Link>
                <button
                  type="button"
                  onClick={() => setConfirmDeleteOpen(true)}
                  className="rounded-lg border border-[#d69a89] px-4 py-2 text-sm font-semibold text-[#9a3f28] hover:bg-[#fff4ef]"
                >
                  Delete
                </button>
              </div>
            </div>
            {confirmDeleteOpen && (
              <div
                role="alertdialog"
                aria-modal="false"
                aria-labelledby="delete-project-title"
                className="mt-4 rounded-xl border border-[#d69a89] bg-[#fff4ef] p-4"
              >
                <p
                  id="delete-project-title"
                  className="text-sm font-semibold text-[#7a3926]"
                >
                  Delete “{project.name}”?
                </p>
                <p className="mt-1 text-xs text-[#7a3926]">
                  This permanently removes the project and its associated
                  commitments, evidence, findings, geospatial sites, and report
                  artifacts.
                </p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={deleting}
                    onClick={() => void confirmRemove()}
                    className="rounded-lg bg-[#9a3f28] px-4 py-2 text-xs font-semibold text-white hover:bg-[#7a3926] disabled:opacity-60"
                  >
                    {deleting ? "Deleting…" : "Confirm delete"}
                  </button>
                  <button
                    type="button"
                    disabled={deleting}
                    onClick={() => setConfirmDeleteOpen(false)}
                    className="rounded-lg border border-[#b8cbc5] bg-white px-4 py-2 text-xs font-semibold text-[#12372a] hover:bg-[#edf4f1]"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}
            <div className="mt-8 grid gap-5 md:grid-cols-2">
              <Card>
                <h2 className="text-lg font-semibold text-[#12372a]">Project details</h2>
                <dl className="mt-4 grid gap-3 text-sm">
                  <div><dt className="text-[#517166]">Proponent</dt><dd>{project.proponent}</dd></div>
                  <div><dt className="text-[#517166]">State</dt><dd>{project.state ?? "Not set"}</dd></div>
                  <div><dt className="text-[#517166]">District</dt><dd>{project.district ?? "Not set"}</dd></div>
                  <div><dt className="text-[#517166]">Coordinates</dt><dd>{project.latitude ?? "—"}, {project.longitude ?? "—"}</dd></div>
                </dl>
              </Card>
              <Card>
                <h2 className="text-lg font-semibold text-[#12372a]">Description</h2>
                <p className="mt-4 text-sm leading-6 text-[#517166]">
                  {project.description || "No description provided."}
                </p>
              </Card>
            </div>
            <div className="mt-5">
              <DocumentUploadPanel
                projectId={project.id}
                onDocumentsChanged={() =>
                  setDocsRefreshToken((count) => count + 1)
                }
              />
            </div>
            <div className="mt-5">
              <ProjectCommitmentsWorkspace
                projectId={project.id}
                documentsRefreshToken={docsRefreshToken}
              />
            </div>
            <div className="mt-5">
              <ProjectEvidenceWorkspace
                projectId={project.id}
                documentsRefreshToken={docsRefreshToken}
                onEvidenceChanged={() =>
                  setDocsRefreshToken((count) => count + 1)
                }
              />
            </div>
            <div className="mt-5">
              <ProjectAccountabilityWorkspace
                projectId={project.id}
                externalRefreshToken={docsRefreshToken}
              />
            </div>
            <div className="mt-5">
              <ProjectGeospatialPanel
                projectId={project.id}
                projectLatitude={project.latitude}
                projectLongitude={project.longitude}
              />
            </div>
            <div className="mt-5">
              <ProjectMembersPanel projectId={project.id} />
            </div>
          </>
        )}
      </div>
    </DashboardShell>
  );
}

export default function ProjectDetailPage() {
  return (
    <Suspense fallback={<DashboardShell><p>Loading project…</p></DashboardShell>}>
      <ProjectDetailContent />
    </Suspense>
  );
}
