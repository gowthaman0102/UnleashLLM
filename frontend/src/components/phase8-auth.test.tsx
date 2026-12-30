import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const pushMock = vi.fn();
let mockSearchParams = new URLSearchParams();
let mockPathname = "/dashboard";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
  usePathname: () => mockPathname,
  useSearchParams: () => mockSearchParams,
}));

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    fetchCurrentUser: vi.fn(),
    loginAccount: vi.fn(),
    registerAccount: vi.fn(),
    logoutAccount: vi.fn(),
    fetchAdminUsers: vi.fn(),
    fetchAdminRoles: vi.fn(),
    fetchAdminPermissions: vi.fn(),
    fetchAdminSessions: vi.fn(),
    fetchAdminAuditEvents: vi.fn(),
    updateAdminUserRoles: vi.fn(),
    fetchProjectMembers: vi.fn(),
    assignProjectMember: vi.fn(),
  };
});

import AdminPage from "@/app/admin/page";
import LoginPage from "@/app/login/page";
import RegisterPage from "@/app/register/page";
import { AuthProvider } from "@/components/auth-provider";
import { DashboardShell } from "@/components/dashboard-shell";
import { ProjectMembersPanel } from "@/components/project-members-panel";
import * as api from "@/lib/api";
import type { UserPublic } from "@/types/auth";

const STAKEHOLDER_USER: UserPublic = {
  id: "user-stakeholder-1",
  email: "stakeholder@terratrace.test",
  full_name: "Priya Stakeholder",
  role: "stakeholder",
  roles: ["stakeholder"],
  permissions: ["projects:read", "reports:read"],
  is_active: true,
  last_login_at: null,
  password_changed_at: null,
  locked_until: null,
  failed_login_attempts: 0,
  created_at: "2026-12-30T10:00:00Z",
};

const ADMIN_USER: UserPublic = {
  ...STAKEHOLDER_USER,
  id: "user-admin-1",
  email: "admin@terratrace.test",
  full_name: "Arjun Admin",
  role: "administrator",
  roles: ["administrator"],
  permissions: ["users:read", "users:manage", "roles:read", "roles:manage", "audit:read"],
};

describe("Phase 8 Authentication, RBAC, and Admin UI", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockSearchParams = new URLSearchParams();
    mockPathname = "/dashboard";
  });

  afterEach(() => {
    cleanup();
  });

  it("blocks unauthenticated workspaces inside AuthProvider and displays session-expired notices", async () => {
    vi.mocked(api.fetchCurrentUser).mockRejectedValueOnce(new Error("Unauthorized"));
    render(
      <AuthProvider>
        <DashboardShell>
          <div>Sensitive dashboard panel</div>
        </DashboardShell>
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Sign in to access TerraTrace AI" }),
      ).toBeVisible();
    });
    expect(screen.queryByText("Sensitive dashboard panel")).toBeNull();
  });

  it("displays 403 Access Denied when a non-administrator accesses protected admin route", async () => {
    mockPathname = "/admin";
    vi.mocked(api.fetchCurrentUser).mockResolvedValueOnce(STAKEHOLDER_USER);
    render(
      <AuthProvider>
        <DashboardShell requiredPermission="users:read">
          <div>Admin secret panel</div>
        </DashboardShell>
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Insufficient permissions" }),
      ).toBeVisible();
    });
    expect(screen.queryByText("Admin secret panel")).toBeNull();
  });

  it("handles login form submission and redirects authorized user", async () => {
    vi.mocked(api.fetchCurrentUser).mockRejectedValue(new Error("No session"));
    vi.mocked(api.loginAccount).mockResolvedValueOnce({
      user: STAKEHOLDER_USER,
      token_type: "cookie",
      expires_in: 1800,
      session_id: "sess-1",
      csrf_token: "csrf-1",
    });

    mockSearchParams = new URLSearchParams("reason=session_expired");
    render(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>,
    );

    expect(
      screen.getByText(/Your previous session expired or was revoked/i),
    ).toBeVisible();

    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "STAKEHOLDER@TERRATRACE.TEST" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "TerraTrace!2026#Secure" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(api.loginAccount).toHaveBeenCalledWith({
        email: "stakeholder@terratrace.test",
        password: "TerraTrace!2026#Secure",
      });
      expect(pushMock).toHaveBeenCalledWith("/dashboard");
    });
  });

  it("validates password policy on registration page before calling backend", async () => {
    vi.mocked(api.fetchCurrentUser).mockRejectedValue(new Error("No session"));
    render(
      <AuthProvider>
        <RegisterPage />
      </AuthProvider>,
    );

    fireEvent.change(screen.getByLabelText("Full name"), {
      target: { value: "Kiran Reviewer" },
    });
    fireEvent.change(screen.getByLabelText("Email address"), {
      target: { value: "kiran@terratrace.test" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "weakpw" },
    });
    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "weakpw" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(screen.getByRole("alert")).toHaveTextContent("10 characters");
    expect(api.registerAccount).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "TerraTrace!2026#Valid" },
    });
    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "TerraTrace!2026#Valid" },
    });
    vi.mocked(api.registerAccount).mockResolvedValueOnce(STAKEHOLDER_USER);
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    await waitFor(() => {
      expect(api.registerAccount).toHaveBeenCalledTimes(1);
      expect(pushMock).toHaveBeenCalledWith("/login?registered=success");
    });
  });

  it("renders Admin governance console for authorized administrators and updates roles", async () => {
    mockPathname = "/admin";
    vi.mocked(api.fetchCurrentUser).mockResolvedValue(ADMIN_USER);
    vi.mocked(api.fetchAdminUsers).mockResolvedValue([STAKEHOLDER_USER, ADMIN_USER]);
    vi.mocked(api.fetchAdminRoles).mockResolvedValue([
      {
        id: "r1",
        name: "administrator",
        display_name: "Administrator",
        description: "Full admin",
        is_system: true,
        permissions: ["users:read", "users:manage"],
      },
    ]);
    vi.mocked(api.fetchAdminPermissions).mockResolvedValue([
      {
        id: "p1",
        code: "users:read",
        resource: "users",
        action: "read",
        description: "List users",
      },
    ]);
    vi.mocked(api.fetchAdminSessions).mockResolvedValue([]);
    vi.mocked(api.fetchAdminAuditEvents).mockResolvedValue([
      {
        id: "ev1",
        user_id: STAKEHOLDER_USER.id,
        actor_id: ADMIN_USER.id,
        event_type: "auth.roles_updated",
        outcome: "success",
        target_email: STAKEHOLDER_USER.email,
        user_agent: "Vitest",
        details: {},
        created_at: "2026-12-30T10:05:00Z",
      },
    ]);
    vi.mocked(api.updateAdminUserRoles).mockResolvedValueOnce({
      ...STAKEHOLDER_USER,
      role: "reviewer",
      roles: ["reviewer"],
    });

    render(
      <AuthProvider>
        <AdminPage />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "User, Role & Session Governance" }),
      ).toBeVisible();
    });

    const roleSelect = screen.getByLabelText(
      `Assign role for ${STAKEHOLDER_USER.email}`,
    );
    fireEvent.change(roleSelect, { target: { value: "reviewer" } });

    await waitFor(() => {
      expect(api.updateAdminUserRoles).toHaveBeenCalledWith(STAKEHOLDER_USER.id, [
        "reviewer",
      ]);
    });
    expect(screen.getByText("auth.roles_updated")).toBeVisible();
  });

  it("allows administrators to manage project members cleanly via ProjectMembersPanel", async () => {
    vi.mocked(api.fetchCurrentUser).mockResolvedValue(ADMIN_USER);
    vi.mocked(api.fetchProjectMembers).mockResolvedValue([]);
    vi.mocked(api.assignProjectMember).mockResolvedValueOnce({
      id: "m1",
      project_id: "proj-1",
      user_id: "u2",
      user_email: "rev@terratrace.test",
      user_full_name: "Reviewer User",
      user_global_role: "reviewer",
      project_role: "reviewer",
      granted_by_id: ADMIN_USER.id,
      created_at: "2026-12-30T11:00:00Z",
    });

    render(
      <AuthProvider>
        <ProjectMembersPanel projectId="proj-1" />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(
        screen.getByRole("heading", {
          name: "Project access & team memberships",
        }),
      ).toBeVisible();
    });

    fireEvent.change(
      screen.getByPlaceholderText(/Registered user email/i),
      { target: { value: "rev@terratrace.test" } },
    );
    fireEvent.change(screen.getByLabelText("Project role"), {
      target: { value: "reviewer" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Assign access" }));

    await waitFor(() => {
      expect(api.assignProjectMember).toHaveBeenCalledWith("proj-1", {
        email: "rev@terratrace.test",
        project_role: "reviewer",
      });
    });
  });
});
