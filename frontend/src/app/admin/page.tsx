"use client";

import { useCallback, useEffect, useState } from "react";

import { DashboardShell } from "@/components/dashboard-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  fetchAdminAuditEvents,
  fetchAdminPermissions,
  fetchAdminRoles,
  fetchAdminSessions,
  fetchAdminUsers,
  issueAdminUserPasswordReset,
  revokeAdminSession,
  updateAdminUserRoles,
  updateAdminUserStatus,
} from "@/lib/api";
import type {
  AdminPasswordResetIssue,
  AppRoleName,
  AuthAuditEvent,
  PermissionDefinition,
  RoleDefinition,
  UserPublic,
  UserSessionInfo,
} from "@/types/auth";

const ALL_ROLES: AppRoleName[] = [
  "administrator",
  "project_owner",
  "reviewer",
  "stakeholder",
];

export default function AdminPage() {
  const [users, setUsers] = useState<UserPublic[]>([]);
  const [roles, setRoles] = useState<RoleDefinition[]>([]);
  const [permissions, setPermissions] = useState<PermissionDefinition[]>([]);
  const [sessions, setSessions] = useState<UserSessionInfo[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuthAuditEvent[]>([]);

  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [issuedReset, setIssuedReset] =
    useState<AdminPasswordResetIssue | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [u, r, p, s, a] = await Promise.all([
        fetchAdminUsers({
          search: search.trim() || undefined,
          role: roleFilter || undefined,
        }),
        fetchAdminRoles(),
        fetchAdminPermissions(),
        fetchAdminSessions(true),
        fetchAdminAuditEvents(),
      ]);
      setUsers(u);
      setRoles(r);
      setPermissions(p);
      setSessions(s);
      setAuditEvents(a);
      setError(null);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to load administration data.",
      );
    } finally {
      setLoading(false);
    }
  }, [search, roleFilter]);

  useEffect(() => {
    let active = true;
    Promise.all([
      fetchAdminUsers({
        search: search.trim() || undefined,
        role: roleFilter || undefined,
      }),
      fetchAdminRoles(),
      fetchAdminPermissions(),
      fetchAdminSessions(true),
      fetchAdminAuditEvents(),
    ])
      .then(([u, r, p, s, a]) => {
        if (!active) return;
        setUsers(u);
        setRoles(r);
        setPermissions(p);
        setSessions(s);
        setAuditEvents(a);
        setError(null);
      })
      .catch((cause) => {
        if (!active) return;
        setError(
          cause instanceof Error
            ? cause.message
            : "Unable to load administration data.",
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [search, roleFilter]);

  async function handleRoleChange(userId: string, selectedRole: AppRoleName) {
    setError(null);
    setNotice(null);
    try {
      const updated = await updateAdminUserRoles(userId, [selectedRole]);
      setUsers((prev) => prev.map((u) => (u.id === userId ? updated : u)));
      setNotice(`Updated primary role for ${updated.email} to ${selectedRole}.`);
      const events = await fetchAdminAuditEvents();
      setAuditEvents(events);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Unable to update roles.",
      );
    }
  }

  async function handleToggleActive(target: UserPublic) {
    setError(null);
    setNotice(null);
    try {
      const updated = await updateAdminUserStatus(
        target.id,
        !target.is_active,
        target.is_active
          ? "Deactivated via admin console"
          : "Activated via admin console",
      );
      setUsers((prev) => prev.map((u) => (u.id === target.id ? updated : u)));
      setNotice(
        `${updated.email} is now ${updated.is_active ? "active" : "deactivated"}.`,
      );
      await loadAll();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to change account status.",
      );
    }
  }

  async function handleIssueReset(userId: string) {
    setError(null);
    setIssuedReset(null);
    try {
      const res = await issueAdminUserPasswordReset(userId);
      setIssuedReset(res);
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Unable to issue recovery token.",
      );
    }
  }

  async function handleRevokeSession(sessionId: string) {
    setError(null);
    try {
      await revokeAdminSession(sessionId);
      setNotice(`Revoked session ${sessionId.slice(0, 8)}.`);
      await loadAll();
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Unable to revoke session.",
      );
    }
  }

  return (
    <DashboardShell requiredPermission="users:read">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <Badge tone="teal">Platform administration</Badge>
            <h1 className="mt-3 text-3xl font-semibold tracking-tight text-[#12372a]">
              User, Role & Session Governance
            </h1>
            <p className="mt-1 text-sm text-[#517166]">
              Manage platform accounts, assign RBAC roles, inspect granular
              permissions, revoke active sessions, and review security audit
              trails.
            </p>
          </div>
          <Button type="button" onClick={() => void loadAll()}>
            Refresh console
          </Button>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-lg border border-[#e7c5b8] bg-[#fff4ef] p-4 text-sm text-[#7a3926]"
          >
            {error}
          </div>
        )}
        {notice && (
          <div className="rounded-lg border border-[#b8e0d2] bg-[#edf8f4] p-4 text-sm text-[#12372a]">
            {notice}
          </div>
        )}
        {issuedReset && (
          <Card className="space-y-2 border-[#0f766e] bg-[#edf8f4]">
            <p className="text-xs font-semibold text-[#12372a]">
              Single-use password recovery token issued for {issuedReset.email}
            </p>
            <p className="break-all font-mono text-xs text-[#17342b]">
              {issuedReset.reset_token}
            </p>
            <p className="text-[11px] text-[#517166]">
              Deliver out-of-band to user for{" "}
              <a
                href="/reset-password"
                className="font-semibold text-[#0f766e] hover:underline"
              >
                /reset-password
              </a>
              . Expires at{" "}
              {new Date(issuedReset.expires_at).toLocaleString()}.
            </p>
          </Card>
        )}

        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-semibold text-[#12372a]">
              User accounts ({users.length})
            </h2>
            <div className="flex flex-wrap gap-2">
              <input
                type="search"
                aria-label="Search users by email or name"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search email or name..."
                className="min-h-10 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              />
              <select
                value={roleFilter}
                onChange={(e) => setRoleFilter(e.target.value)}
                aria-label="Filter users by role"
                className="min-h-10 rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
              >
                <option value="">All roles</option>
                {ALL_ROLES.map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {loading ? (
            <p className="text-sm text-[#517166]">Loading users…</p>
          ) : users.length === 0 ? (
            <p className="text-sm text-[#517166]">No matching users found.</p>
          ) : (
            <div className="divide-y divide-[#e4ece9] rounded-lg border border-[#d8e3df] bg-white">
              {users.map((u) => (
                <div
                  key={u.id}
                  className="flex flex-wrap items-center justify-between gap-3 p-4 text-sm"
                >
                  <div>
                    <p className="font-semibold text-[#12372a]">
                      {u.full_name}{" "}
                      <span className="font-normal text-[#517166]">
                        ({u.email})
                      </span>
                    </p>
                    <p className="mt-1 text-xs text-[#517166]">
                      Status:{" "}
                      <span className="font-semibold">
                        {u.is_active ? "Active" : "Deactivated"}
                      </span>{" "}
                      · Roles: {u.roles.join(", ")} · Last login:{" "}
                      {u.last_login_at
                        ? new Date(u.last_login_at).toLocaleString()
                        : "Never"}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      aria-label={`Assign role for ${u.email}`}
                      value={u.role}
                      onChange={(e) =>
                        void handleRoleChange(u.id, e.target.value as AppRoleName)
                      }
                      className="min-h-9 rounded border border-[#b8cbc5] bg-white px-2 text-xs"
                    >
                      {ALL_ROLES.map((r) => (
                        <option key={r} value={r}>
                          {r}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={() => void handleToggleActive(u)}
                      className="rounded border border-[#b8cbc5] px-3 py-1.5 text-xs font-semibold text-[#12372a] hover:bg-[#edf4f1]"
                    >
                      {u.is_active ? "Deactivate" : "Activate"}
                    </button>
                    {u.is_active && (
                      <button
                        type="button"
                        onClick={() => void handleIssueReset(u.id)}
                        className="rounded border border-[#b8cbc5] px-3 py-1.5 text-xs font-semibold text-[#0f766e] hover:bg-[#edf4f1]"
                      >
                        Reset token
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>

        <div className="grid gap-5 lg:grid-cols-2">
          <Card className="space-y-3">
            <h2 className="text-lg font-semibold text-[#12372a]">
              Active sessions ({sessions.length})
            </h2>
            {sessions.length === 0 ? (
              <p className="text-xs text-[#517166]">No active sessions.</p>
            ) : (
              <div className="max-h-72 space-y-2 overflow-y-auto">
                {sessions.map((s) => (
                  <div
                    key={s.id}
                    className="flex items-center justify-between gap-2 rounded border border-[#d8e3df] bg-white p-3 text-xs"
                  >
                    <div>
                      <p className="font-mono font-semibold text-[#12372a]">
                        Session {s.id.slice(0, 8)} · User {s.user_id.slice(0, 8)}
                      </p>
                      <p className="text-[#517166]">
                        Expires {new Date(s.expires_at).toLocaleString()}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleRevokeSession(s.id)}
                      className="rounded border border-[#d69a89] px-2.5 py-1 font-semibold text-[#9a3f28]"
                    >
                      Revoke
                    </button>
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card className="space-y-3">
            <h2 className="text-lg font-semibold text-[#12372a]">
              RBAC Roles & Permissions ({permissions.length})
            </h2>
            <div className="max-h-72 space-y-2 overflow-y-auto">
              {roles.map((r) => (
                <div
                  key={r.id}
                  className="rounded border border-[#d8e3df] bg-white p-3 text-xs"
                >
                  <p className="font-semibold text-[#12372a]">
                    {r.display_name} ({r.name}) — {r.permissions.length}{" "}
                    permissions
                  </p>
                  <p className="mt-1 text-[#517166]">{r.description}</p>
                </div>
              ))}
            </div>
          </Card>
        </div>

        <Card className="space-y-3">
          <h2 className="text-lg font-semibold text-[#12372a]">
            Authentication & Authorization Audit Log ({auditEvents.length})
          </h2>
          {auditEvents.length === 0 ? (
            <p className="text-xs text-[#517166]">
              No authentication audit events recorded yet.
            </p>
          ) : (
            <div className="max-h-80 divide-y divide-[#e4ece9] overflow-y-auto rounded-lg border border-[#d8e3df] bg-white">
              {auditEvents.map((ev) => (
                <div key={ev.id} className="p-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono font-semibold text-[#12372a]">
                      {ev.event_type}
                    </span>
                    <Badge
                      tone={ev.outcome === "success" ? "green" : "neutral"}
                    >
                      {ev.outcome}
                    </Badge>
                  </div>
                  <p className="mt-1 text-[#517166]">
                    Target: {ev.target_email ?? ev.user_id ?? "system"} · At{" "}
                    {new Date(ev.created_at).toLocaleString()}
                  </p>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </DashboardShell>
  );
}
