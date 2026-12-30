export type AppRoleName =
  | "administrator"
  | "project_owner"
  | "reviewer"
  | "stakeholder";

export type ProjectMemberRoleName =
  | "project_owner"
  | "reviewer"
  | "stakeholder";

export type UserPublic = {
  id: string;
  email: string;
  full_name: string;
  role: AppRoleName | string;
  roles: string[];
  permissions: string[];
  is_active: boolean;
  last_login_at: string | null;
  password_changed_at: string | null;
  locked_until: string | null;
  failed_login_attempts: number;
  created_at: string;
};

export type AuthSessionResponse = {
  user: UserPublic;
  token_type: "cookie";
  expires_in: number;
  session_id: string;
  csrf_token: string;
};

export type RegisterPayload = {
  email: string;
  full_name: string;
  password: string;
};

export type LoginPayload = {
  email: string;
  password: string;
};

export type ProfileUpdatePayload = {
  full_name: string;
};

export type ChangePasswordPayload = {
  current_password: string;
  new_password: string;
};

export type ForgotPasswordPayload = {
  email: string;
};

export type ForgotPasswordResponse = {
  message: string;
  expires_in_minutes: number;
};

export type ResetPasswordPayload = {
  token: string;
  new_password: string;
};

export type UserSessionInfo = {
  id: string;
  user_id: string;
  token_family_id: string;
  user_agent: string | null;
  created_at: string;
  last_used_at: string | null;
  expires_at: string;
  revoked_at: string | null;
  revocation_reason: string | null;
  is_current: boolean;
  is_active: boolean;
};

export type PermissionDefinition = {
  id: string;
  code: string;
  resource: string;
  action: string;
  description: string;
};

export type RoleDefinition = {
  id: string;
  name: string;
  display_name: string;
  description: string;
  is_system: boolean;
  permissions: string[];
};

export type ProjectMember = {
  id: string;
  project_id: string;
  user_id: string;
  user_email: string;
  user_full_name: string;
  user_global_role: string;
  project_role: ProjectMemberRoleName;
  granted_by_id: string | null;
  created_at: string;
};

export type ProjectMemberCreatePayload = {
  user_id?: string;
  email?: string;
  project_role: ProjectMemberRoleName;
};

export type AuthAuditEvent = {
  id: string;
  user_id: string | null;
  actor_id: string | null;
  event_type: string;
  outcome: string;
  target_email: string | null;
  user_agent: string | null;
  details: Record<string, unknown>;
  created_at: string;
};

export type AdminPasswordResetIssue = {
  user_id: string;
  email: string;
  reset_token: string;
  expires_at: string;
};
