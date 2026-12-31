"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { DashboardShell } from "@/components/dashboard-shell";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { fetchProject, updateProject } from "@/lib/api";
import type { Project, ProjectStatus, ProjectUpdate } from "@/types/project";

function EditProjectContent() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [form, setForm] = useState<ProjectUpdate>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchProject(params.id)
      .then((project: Project) =>
        setForm({
          name: project.name,
          project_type: project.project_type,
          proponent: project.proponent,
          location: project.location,
          state: project.state,
          district: project.district,
          latitude: project.latitude === null ? null : Number(project.latitude),
          longitude: project.longitude === null ? null : Number(project.longitude),
          description: project.description,
          status: project.status,
        }),
      )
      .catch((cause) =>
        setError(cause instanceof Error ? cause.message : "Unable to load project."),
      )
      .finally(() => setLoading(false));
  }, [params.id]);

  function setField<K extends keyof ProjectUpdate>(
    key: K,
    value: ProjectUpdate[K],
  ) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if ((form.latitude === null) !== (form.longitude === null)) {
      setError("Provide both latitude and longitude together, or leave both empty.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await updateProject(params.id, form);
      router.push(`/projects/${params.id}`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to update project.");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return <DashboardShell><p>Loading project…</p></DashboardShell>;
  }

  return (
    <DashboardShell>
      <div className="mx-auto max-w-3xl">
        <h1 className="text-3xl font-semibold text-[#12372a]">Edit project</h1>
        <Card className="mt-8">
          <form onSubmit={submit} className="grid gap-5 sm:grid-cols-2">
            {[
              ["name", "Project name"],
              ["project_type", "Project type"],
              ["proponent", "Proponent"],
              ["location", "Location"],
              ["state", "State"],
              ["district", "District"],
            ].map(([key, label]) => (
              <label key={key} className="text-sm font-medium text-[#12372a]">
                {label}
                <input
                  required={["name", "project_type", "proponent", "location"].includes(key)}
                  value={String(form[key as keyof ProjectUpdate] ?? "")}
                  onChange={(event) =>
                    setField(key as keyof ProjectUpdate, event.target.value as never)
                  }
                  className="mt-2 min-h-11 w-full rounded-lg border border-[#b8cbc5] px-3"
                />
              </label>
            ))}
            <label className="text-sm font-medium text-[#12372a]">
              Latitude
              <input type="number" min="-90" max="90" step="0.000001" value={form.latitude ?? ""}
                onChange={(event) => setField("latitude", event.target.value === "" ? null : Number(event.target.value))}
                className="mt-2 min-h-11 w-full rounded-lg border border-[#b8cbc5] px-3" />
            </label>
            <label className="text-sm font-medium text-[#12372a]">
              Longitude
              <input type="number" min="-180" max="180" step="0.000001" value={form.longitude ?? ""}
                onChange={(event) => setField("longitude", event.target.value === "" ? null : Number(event.target.value))}
                className="mt-2 min-h-11 w-full rounded-lg border border-[#b8cbc5] px-3" />
            </label>
            <label className="text-sm font-medium text-[#12372a] sm:col-span-2">
              Status
              <select value={form.status ?? "active"}
                onChange={(event) => setField("status", event.target.value as ProjectStatus)}
                className="mt-2 min-h-11 w-full rounded-lg border border-[#b8cbc5] px-3">
                <option value="active">Active</option>
                <option value="on_hold">On hold</option>
                <option value="completed">Completed</option>
                <option value="cancelled">Cancelled</option>
              </select>
            </label>
            <label className="text-sm font-medium text-[#12372a] sm:col-span-2">
              Description
              <textarea value={form.description ?? ""} onChange={(event) => setField("description", event.target.value)}
                rows={5} className="mt-2 w-full rounded-lg border border-[#b8cbc5] px-3 py-2" />
            </label>
            {error && <p className="text-sm text-[#9a3f28] sm:col-span-2">{error}</p>}
            <div className="flex flex-wrap gap-3 sm:col-span-2">
              <Button type="submit" disabled={saving}>{saving ? "Saving…" : "Save project"}</Button>
              <Link
                href={`/projects/${params.id}`}
                className="inline-flex min-h-11 items-center justify-center rounded-lg border border-[#b8cbc5] bg-white px-5 text-sm font-semibold text-[#12372a] hover:bg-[#edf4f1]"
              >
                Cancel
              </Link>
            </div>
          </form>
        </Card>
      </div>
    </DashboardShell>
  );
}

export default function EditProjectPage() {
  return (
    <Suspense fallback={<DashboardShell><p>Loading project…</p></DashboardShell>}>
      <EditProjectContent />
    </Suspense>
  );
}
