"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { DashboardShell } from "@/components/dashboard-shell";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { fetchProjects } from "@/lib/api";
import type { Project, ProjectStatus } from "@/types/project";

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<ProjectStatus | "">("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchProjects(search || undefined, status || undefined)
      .then((items) => {
        if (active) {
          setProjects(items);
          setError(null);
        }
      })
      .catch((cause: unknown) => {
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
  }, [search, status]);

  return (
    <DashboardShell>
      <div className="mx-auto max-w-6xl">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <Badge tone="teal">Project management</Badge>
            <h1 className="mt-4 text-3xl font-semibold tracking-tight text-[#12372a]">
              Projects
            </h1>
            <p className="mt-2 text-sm text-[#517166]">
              Create and manage environmental projects.
            </p>
          </div>
          <Link
            href="/projects/new"
            className="inline-flex min-h-11 items-center justify-center rounded-lg bg-[#12372a] px-5 text-sm font-semibold text-white"
          >
            Create project
          </Link>
        </div>

        <div className="mt-8 grid gap-3 sm:grid-cols-[1fr_220px]">
          <input
            type="search"
            aria-label="Search projects"
            value={search}
            onChange={(event) => {
              setLoading(true);
              setSearch(event.target.value);
            }}
            placeholder="Search name, proponent, location..."
            className="min-h-11 rounded-lg border border-[#b8cbc5] bg-white px-4 text-sm"
          />
          <select
            aria-label="Filter projects by status"
            value={status}
            onChange={(event) => {
              setLoading(true);
              setStatus(event.target.value as ProjectStatus | "");
            }}
            className="min-h-11 rounded-lg border border-[#b8cbc5] bg-white px-4 text-sm"
          >
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="on_hold">On hold</option>
            <option value="completed">Completed</option>
            <option value="cancelled">Cancelled</option>
          </select>
        </div>

        {loading && (
          <p className="mt-8 text-sm text-[#517166]">Loading projects…</p>
        )}
        {error && (
          <div className="mt-8 rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-4 text-sm text-[#7a3926]">
            {error}
          </div>
        )}
        {!loading && !error && projects.length === 0 && (
          <Card className="mt-8 text-center">
            <h2 className="text-lg font-semibold text-[#12372a]">
              No projects found
            </h2>
            <p className="mt-2 text-sm text-[#517166]">
              Create a project or adjust the search/filter.
            </p>
          </Card>
        )}
        {!loading && !error && projects.length > 0 && (
          <div className="mt-8 grid gap-5 md:grid-cols-2">
            {projects.map((project) => (
              <Link key={project.id} href={`/projects/${project.id}`}>
                <Card>
                  <div className="flex items-start justify-between gap-4">
                    <div>
                      <h2 className="text-lg font-semibold text-[#12372a]">
                        {project.name}
                      </h2>
                      <p className="mt-2 text-sm text-[#517166]">
                        {project.project_type} · {project.location}
                      </p>
                      <p className="mt-1 text-sm text-[#517166]">
                        {project.proponent}
                      </p>
                    </div>
                    <Badge tone="green">{project.status.replace("_", " ")}</Badge>
                  </div>
                </Card>
              </Link>
            ))}
          </div>
        )}
      </div>
    </DashboardShell>
  );
}
