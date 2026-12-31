"use client";

import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  assignProjectMember,
  fetchProjectMembers,
  removeProjectMember,
} from "@/lib/api";
import type { ProjectMember, ProjectMemberRoleName } from "@/types/auth";

export function ProjectMembersPanel({ projectId }: { projectId: string }) {
  const { hasPermission, hasRole, user } = useAuth();
  const canManage =
    hasRole("administrator") || hasPermission("projects:members_manage");
  const [members, setMembers] = useState<ProjectMember[]>([]);
  const [email, setEmail] = useState("");
  const [projectRole, setProjectRole] =
    useState<ProjectMemberRoleName>("stakeholder");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadMembers = useCallback(async () => {
    if (!canManage) return;
    setLoading(true);
    try {
      const items = await fetchProjectMembers(projectId);
      setMembers(items);
      setError(null);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Unable to load project team.",
      );
    } finally {
      setLoading(false);
    }
  }, [projectId, canManage]);

  useEffect(() => {
    if (!canManage) return;
    let active = true;
    fetchProjectMembers(projectId)
      .then((items) => {
        if (active) {
          setMembers(items);
          setError(null);
        }
      })
      .catch((cause) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Unable to load project team.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId, canManage]);

  if (!canManage) {
    return (
      <Card>
        <h2 className="text-lg font-semibold text-[#12372a]">
          Project access & role scope
        </h2>
        <p className="mt-2 text-sm text-[#517166]">
          Signed in as <span className="font-semibold">{user?.email ?? "active session"}</span>{" "}
          with role <span className="font-semibold">{user?.role.replace("_", " ") ?? "assigned"}</span>.
          Project membership assignments are managed by Project Owners or
          Administrators.
        </p>
      </Card>
    );
  }

  async function handleAssign(event: React.FormEvent) {
    event.preventDefault();
    if (!email.trim()) {
      setError("Enter a registered user email address.");
      return;
    }
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      await assignProjectMember(projectId, {
        email: email.trim().toLowerCase(),
        project_role: projectRole,
      });
      setEmail("");
      setNotice("Project membership updated.");
      await loadMembers();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to assign project member.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function handleRemove(memberUserId: string) {
    setError(null);
    setNotice(null);
    try {
      await removeProjectMember(projectId, memberUserId);
      setMembers((prev) => prev.filter((m) => m.user_id !== memberUserId));
      setNotice("Project membership removed.");
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to remove project member.",
      );
    }
  }

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Badge tone="teal">Project-scoped RBAC</Badge>
          <h2 className="mt-2 text-lg font-semibold text-[#12372a]">
            Project access & team memberships
          </h2>
          <p className="text-xs text-[#517166]">
            Grant explicit access to authorized reviewers or stakeholders.
            Assigning reviewer access requires the target account to hold the
            global Reviewer role.
          </p>
        </div>
      </div>

      <form
        onSubmit={handleAssign}
        className="grid gap-3 sm:grid-cols-[1fr_200px_auto]"
      >
        <input
          type="email"
          aria-label="Registered user email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="Registered user email (e.g. reviewer@org.in)"
          className="min-h-10 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          required
        />
        <select
          value={projectRole}
          onChange={(e) =>
            setProjectRole(e.target.value as ProjectMemberRoleName)
          }
          className="min-h-10 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
          aria-label="Project role"
        >
          <option value="stakeholder">Stakeholder (read-only)</option>
          <option value="reviewer">Reviewer (verification)</option>
          <option value="project_owner">Project Owner</option>
        </select>
        <Button type="submit" disabled={saving}>
          {saving ? "Saving…" : "Assign access"}
        </Button>
      </form>

      {error && (
        <div className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-3 text-xs text-[#7a3926]">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-lg border border-[#b8e0d2] bg-[#edf8f4] p-3 text-xs text-[#12372a]">
          {notice}
        </div>
      )}

      {loading ? (
        <p className="text-xs text-[#517166]">Loading project members…</p>
      ) : members.length === 0 ? (
        <p className="text-xs text-[#517166]">No explicit members assigned.</p>
      ) : (
        <div className="divide-y divide-[#e4ece9] rounded-lg border border-[#d8e3df] bg-white">
          {members.map((member) => (
            <div
              key={member.id}
              className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm"
            >
              <div>
                <p className="font-semibold text-[#12372a]">
                  {member.user_full_name}{" "}
                  <span className="font-normal text-[#517166]">
                    ({member.user_email})
                  </span>
                </p>
                <p className="text-xs text-[#517166]">
                  Project role:{" "}
                  <span className="font-medium">{member.project_role}</span> ·
                  Global role: {member.user_global_role}
                </p>
              </div>
              <button
                type="button"
                onClick={() => void handleRemove(member.user_id)}
                className="rounded-md border border-[#d69a89] px-3 py-1 text-xs font-semibold text-[#9a3f28] hover:bg-[#fff4ef]"
              >
                Revoke
              </button>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
