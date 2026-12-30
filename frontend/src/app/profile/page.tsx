"use client";

import { useCallback, useEffect, useState } from "react";

import { useAuth } from "@/components/auth-provider";
import { DashboardShell } from "@/components/dashboard-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  changeOwnPassword,
  fetchOwnSessions,
  revokeOwnSession,
  updateCurrentProfile,
} from "@/lib/api";
import type { UserSessionInfo } from "@/types/auth";

export default function ProfilePage() {
  const { user, setAuthenticatedUser } = useAuth();
  const [nameDraft, setNameDraft] = useState<string | null>(null);
  const fullName = nameDraft ?? user?.full_name ?? "";
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileMessage, setProfileMessage] = useState<string | null>(null);
  const [profileError, setProfileError] = useState<string | null>(null);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pwSaving, setPwSaving] = useState(false);
  const [pwMessage, setPwMessage] = useState<string | null>(null);
  const [pwError, setPwError] = useState<string | null>(null);

  const [sessions, setSessions] = useState<UserSessionInfo[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [sessionsError, setSessionsError] = useState<string | null>(null);

  const loadSessions = useCallback(async () => {
    if (!user) return;
    setSessionsLoading(true);
    try {
      const items = await fetchOwnSessions();
      setSessions(items);
      setSessionsError(null);
    } catch (cause) {
      setSessionsError(
        cause instanceof Error ? cause.message : "Unable to load sessions.",
      );
    } finally {
      setSessionsLoading(false);
    }
  }, [user]);

  useEffect(() => {
    if (!user) return;
    let active = true;
    fetchOwnSessions()
      .then((items) => {
        if (active) {
          setSessions(items);
          setSessionsError(null);
        }
      })
      .catch((cause) => {
        if (active) {
          setSessionsError(
            cause instanceof Error ? cause.message : "Unable to load sessions.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, [user]);

  async function handleProfileSave(event: React.FormEvent) {
    event.preventDefault();
    setProfileError(null);
    setProfileMessage(null);
    if (fullName.trim().length < 2) {
      setProfileError("Full name must contain at least 2 characters.");
      return;
    }
    setProfileSaving(true);
    try {
      const updated = await updateCurrentProfile({ full_name: fullName.trim() });
      setAuthenticatedUser(updated);
      setProfileMessage("Profile updated.");
    } catch (cause) {
      setProfileError(
        cause instanceof Error ? cause.message : "Unable to update profile.",
      );
    } finally {
      setProfileSaving(false);
    }
  }

  async function handleChangePassword(event: React.FormEvent) {
    event.preventDefault();
    setPwError(null);
    setPwMessage(null);
    if (newPassword !== confirmPassword) {
      setPwError("New passwords do not match.");
      return;
    }
    setPwSaving(true);
    try {
      const res = await changeOwnPassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setAuthenticatedUser(res.user);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setPwMessage("Password rotated and previous sessions revoked.");
      await loadSessions();
    } catch (cause) {
      setPwError(
        cause instanceof Error ? cause.message : "Unable to change password.",
      );
    } finally {
      setPwSaving(false);
    }
  }

  async function handleRevokeSession(sessionId: string) {
    try {
      await revokeOwnSession(sessionId);
      await loadSessions();
    } catch (cause) {
      setSessionsError(
        cause instanceof Error ? cause.message : "Unable to revoke session.",
      );
    }
  }

  return (
    <DashboardShell>
      <div className="mx-auto max-w-5xl space-y-6">
        <div>
          <Badge tone="teal">Account & security</Badge>
          <h1 className="mt-3 text-3xl font-semibold tracking-tight text-[#12372a]">
            Profile, Roles & Session Security
          </h1>
          <p className="mt-1 text-sm text-[#517166]">
            Manage display identity, rotate password credentials, inspect RBAC
            permissions, and revoke active refresh sessions.
          </p>
        </div>

        <div className="grid gap-5 md:grid-cols-2">
          <Card className="space-y-4">
            <h2 className="text-lg font-semibold text-[#12372a]">
              Profile identity
            </h2>
            <p className="text-xs text-[#517166]">
              Email: <span className="font-semibold">{user?.email ?? "—"}</span>{" "}
              · Status:{" "}
              <span className="font-semibold">
                {user?.is_active ? "Active" : "Inactive"}
              </span>
            </p>
            <form onSubmit={handleProfileSave} className="space-y-3">
              <div>
                <label
                  htmlFor="profile-name"
                  className="block text-xs font-semibold uppercase tracking-wide text-[#517166]"
                >
                  Full name
                </label>
                <input
                  id="profile-name"
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setNameDraft(e.target.value)}
                  className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
                />
              </div>
              {profileError && (
                <p className="text-xs text-[#9a3f28]">{profileError}</p>
              )}
              {profileMessage && (
                <p className="text-xs text-[#0f766e]">{profileMessage}</p>
              )}
              <Button type="submit" disabled={profileSaving}>
                {profileSaving ? "Saving…" : "Save profile"}
              </Button>
            </form>
          </Card>

          <Card className="space-y-4">
            <h2 className="text-lg font-semibold text-[#12372a]">
              Change password
            </h2>
            <form onSubmit={handleChangePassword} className="space-y-3">
              <div>
                <label
                  htmlFor="cp-current"
                  className="block text-xs font-semibold uppercase tracking-wide text-[#517166]"
                >
                  Current password
                </label>
                <input
                  id="cp-current"
                  type="password"
                  required
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
                />
              </div>
              <div>
                <label
                  htmlFor="cp-new"
                  className="block text-xs font-semibold uppercase tracking-wide text-[#517166]"
                >
                  New password
                </label>
                <input
                  id="cp-new"
                  type="password"
                  required
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
                />
              </div>
              <div>
                <label
                  htmlFor="cp-confirm"
                  className="block text-xs font-semibold uppercase tracking-wide text-[#517166]"
                >
                  Confirm new password
                </label>
                <input
                  id="cp-confirm"
                  type="password"
                  required
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="mt-1 min-h-10 w-full rounded-lg border border-[#b8cbc5] bg-white px-3 text-sm"
                />
              </div>
              {pwError && <p className="text-xs text-[#9a3f28]">{pwError}</p>}
              {pwMessage && (
                <p className="text-xs text-[#0f766e]">{pwMessage}</p>
              )}
              <Button type="submit" disabled={pwSaving}>
                {pwSaving ? "Updating…" : "Rotate password"}
              </Button>
            </form>
          </Card>
        </div>

        <Card className="space-y-3">
          <h2 className="text-lg font-semibold text-[#12372a]">
            Assigned roles & effective permissions
          </h2>
          <div className="flex flex-wrap gap-2">
            {(user?.roles ?? []).map((r) => (
              <Badge key={r} tone="green">
                Role: {r}
              </Badge>
            ))}
          </div>
          <div className="flex flex-wrap gap-1.5 pt-2">
            {(user?.permissions ?? []).map((perm) => (
              <span
                key={perm}
                className="rounded border border-[#d8e3df] bg-white px-2 py-0.5 font-mono text-[11px] text-[#517166]"
              >
                {perm}
              </span>
            ))}
          </div>
        </Card>

        <Card className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold text-[#12372a]">
              Tracked sessions
            </h2>
            <button
              type="button"
              onClick={() => void loadSessions()}
              className="rounded border border-[#b8cbc5] px-3 py-1 text-xs font-semibold text-[#12372a]"
            >
              Refresh
            </button>
          </div>
          {sessionsError && (
            <p className="text-xs text-[#9a3f28]">{sessionsError}</p>
          )}
          {sessionsLoading ? (
            <p className="text-xs text-[#517166]">Loading sessions…</p>
          ) : sessions.length === 0 ? (
            <p className="text-xs text-[#517166]">No tracked sessions found.</p>
          ) : (
            <div className="divide-y divide-[#e4ece9] rounded-lg border border-[#d8e3df] bg-white">
              {sessions.map((s) => (
                <div
                  key={s.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs"
                >
                  <div>
                    <p className="font-semibold text-[#12372a]">
                      {s.is_current ? "Current session" : "Session"} ·{" "}
                      <span className="font-mono">{s.id.slice(0, 8)}</span>{" "}
                      {s.is_active ? (
                        <Badge tone="green">active</Badge>
                      ) : (
                        <Badge tone="neutral">
                          {s.revocation_reason ?? "revoked"}
                        </Badge>
                      )}
                    </p>
                    <p className="mt-1 text-[#517166]">
                      Created: {new Date(s.created_at).toLocaleString()} ·
                      Expires: {new Date(s.expires_at).toLocaleString()}
                    </p>
                    {s.user_agent && (
                      <p className="mt-0.5 text-[#517166]">
                        Client: {s.user_agent}
                      </p>
                    )}
                  </div>
                  {s.is_active && (
                    <button
                      type="button"
                      onClick={() => void handleRevokeSession(s.id)}
                      className="rounded border border-[#d69a89] px-3 py-1 font-semibold text-[#9a3f28] hover:bg-[#fff4ef]"
                    >
                      Revoke
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </DashboardShell>
  );
}
