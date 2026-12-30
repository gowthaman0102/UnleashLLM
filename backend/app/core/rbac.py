"""Canonical Role-Based Access Control (RBAC) roles, permissions, and matrix."""

from __future__ import annotations

ROLE_ADMINISTRATOR = "administrator"
ROLE_PROJECT_OWNER = "project_owner"
ROLE_REVIEWER = "reviewer"
ROLE_STAKEHOLDER = "stakeholder"

ROLE_PRIORITY: tuple[str, ...] = (
    ROLE_ADMINISTRATOR,
    ROLE_REVIEWER,
    ROLE_PROJECT_OWNER,
    ROLE_STAKEHOLDER,
)

PROJECT_MEMBER_ROLES: tuple[str, ...] = (
    ROLE_PROJECT_OWNER,
    ROLE_REVIEWER,
    ROLE_STAKEHOLDER,
)

ROLE_DEFINITIONS: dict[str, dict[str, str]] = {
    ROLE_ADMINISTRATOR: {
        "display_name": "Administrator",
        "description": (
            "Full platform administration, user/role/session management, and cross-project accountability oversight."
        ),
    },
    ROLE_PROJECT_OWNER: {
        "display_name": "Project Owner",
        "description": (
            "Create and manage authorized projects, documents, commitments, evidence submissions, and project reports."
        ),
    },
    ROLE_REVIEWER: {
        "display_name": "Reviewer",
        "description": (
            "Verify extracted commitments, evidence records, matches, drift findings, amendments, and geospatial sites on assigned projects."
        ),
    },
    ROLE_STAKEHOLDER: {
        "display_name": "Stakeholder",
        "description": (
            "Read-only visibility into authorized projects, permitted commitments, approved evidence, and completed reports."
        ),
    },
}

PERMISSION_DEFINITIONS: dict[str, tuple[str, str, str]] = {
    "projects:create": ("projects", "create", "Create new environmental projects"),
    "projects:read": ("projects", "read", "View authorized project metadata"),
    "projects:update": (
        "projects",
        "update",
        "Edit authorized project metadata and status",
    ),
    "projects:delete": ("projects", "delete", "Delete authorized projects"),
    "projects:members_manage": (
        "projects",
        "members_manage",
        "Manage project team memberships and project-scoped roles",
    ),
    "documents:read": (
        "documents",
        "read",
        "View document metadata and extracted pages",
    ),
    "documents:write": ("documents", "write", "Upload and edit document metadata"),
    "documents:delete": ("documents", "delete", "Delete unlocked documents"),
    "documents:extract": ("documents", "extract", "Trigger document text extraction"),
    "documents:download": ("documents", "download", "Download stored document files"),
    "commitments:read": (
        "commitments",
        "read",
        "View commitments and extraction provenance",
    ),
    "commitments:write": (
        "commitments",
        "write",
        "Edit commitment fields before finalization",
    ),
    "commitments:extract": (
        "commitments",
        "extract",
        "Trigger AI commitment extraction",
    ),
    "commitments:review": (
        "commitments",
        "review",
        "Approve, reject, or flag commitments",
    ),
    "evidence:read": ("evidence", "read", "View evidence items and assessments"),
    "evidence:write": (
        "evidence",
        "write",
        "Edit evidence attributes, assessments, and coordinates",
    ),
    "evidence:extract": ("evidence", "extract", "Trigger AI evidence extraction"),
    "evidence:review": ("evidence", "review", "Verify, reject, or flag evidence items"),
    "accountability:read": (
        "accountability",
        "read",
        "View accountability dashboards, matches, findings, and amendments",
    ),
    "accountability:write": (
        "accountability",
        "write",
        "Create manual evidence matches and propose commitment amendments",
    ),
    "accountability:run": (
        "accountability",
        "run",
        "Trigger matching and promise-drift analysis",
    ),
    "accountability:review": (
        "accountability",
        "review",
        "Verify or dismiss matches, findings, and formal amendments",
    ),
    "analytics:read": ("analytics", "read", "View portfolio and project analytics"),
    "geospatial:read": (
        "geospatial",
        "read",
        "View geospatial maps and monitoring sites",
    ),
    "geospatial:write": (
        "geospatial",
        "write",
        "Create, update, or delete project geospatial sites",
    ),
    "geospatial:review": (
        "geospatial",
        "review",
        "Record human spatial verification or dispute decisions",
    ),
    "reports:read": (
        "reports",
        "read",
        "View report history and immutable report snapshots",
    ),
    "reports:create": ("reports", "create", "Generate and regenerate project reports"),
    "reports:delete": (
        "reports",
        "delete",
        "Delete finished or failed project reports",
    ),
    "reports:download": (
        "reports",
        "download",
        "Download generated PDF, CSV, and JSON reports",
    ),
    "reports:portfolio": (
        "reports",
        "portfolio",
        "Generate cross-project portfolio accountability reports",
    ),
    "users:read": ("users", "read", "List and inspect user accounts"),
    "users:manage": (
        "users",
        "manage",
        "Activate, deactivate, unlock, or assist users",
    ),
    "roles:read": ("roles", "read", "List roles and permission definitions"),
    "roles:manage": ("roles", "manage", "Assign and revoke global user roles"),
    "sessions:manage": (
        "sessions",
        "manage",
        "Inspect and revoke active user sessions",
    ),
    "audit:read": ("audit", "read", "View security and authentication audit logs"),
}

ALL_PERMISSION_CODES: tuple[str, ...] = tuple(PERMISSION_DEFINITIONS.keys())

ROLE_PERMISSION_MAP: dict[str, frozenset[str]] = {
    ROLE_ADMINISTRATOR: frozenset(ALL_PERMISSION_CODES),
    ROLE_PROJECT_OWNER: frozenset(
        {
            "projects:create",
            "projects:read",
            "projects:update",
            "projects:delete",
            "projects:members_manage",
            "documents:read",
            "documents:write",
            "documents:delete",
            "documents:extract",
            "documents:download",
            "commitments:read",
            "commitments:write",
            "commitments:extract",
            "evidence:read",
            "evidence:write",
            "evidence:extract",
            "accountability:read",
            "accountability:write",
            "accountability:run",
            "analytics:read",
            "geospatial:read",
            "geospatial:write",
            "reports:read",
            "reports:create",
            "reports:delete",
            "reports:download",
        }
    ),
    ROLE_REVIEWER: frozenset(
        {
            "projects:read",
            "documents:read",
            "documents:download",
            "commitments:read",
            "commitments:review",
            "evidence:read",
            "evidence:review",
            "accountability:read",
            "accountability:review",
            "analytics:read",
            "geospatial:read",
            "geospatial:review",
            "reports:read",
            "reports:download",
        }
    ),
    ROLE_STAKEHOLDER: frozenset(
        {
            "projects:read",
            "documents:read",
            "documents:download",
            "commitments:read",
            "evidence:read",
            "accountability:read",
            "analytics:read",
            "geospatial:read",
            "reports:read",
            "reports:download",
        }
    ),
}


def highest_priority_role(role_names: set[str] | list[str] | tuple[str, ...]) -> str:
    """Return the highest-privilege role name for summary display."""
    present = set(role_names)
    for role_name in ROLE_PRIORITY:
        if role_name in present:
            return role_name
    return ROLE_STAKEHOLDER


def permissions_for_roles(
    role_names: set[str] | list[str] | tuple[str, ...],
) -> set[str]:
    """Compute union of permission codes granted by the provided role names."""
    perms: set[str] = set()
    for role_name in role_names:
        perms.update(ROLE_PERMISSION_MAP.get(role_name, frozenset()))
    return perms
