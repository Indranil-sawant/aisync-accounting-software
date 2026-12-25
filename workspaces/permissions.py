"""Centralized Role-Based Access Control (RBAC) permission layer."""
from functools import wraps
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from workspaces.models import WorkspaceMembership

# Explicit granular permissions
ALL_PERMISSIONS = {
    'workspace.manage',
    'workspace.settings',
    'members.view',
    'members.invite',
    'members.remove',
    'members.assign_roles',
    'audit.view',
    'clients.view',
    'clients.manage',
    'projects.view',
    'projects.manage',
    'services.view',
    'services.manage',
    'invoices.view',
    'invoices.create',
    'invoices.edit',
    'invoices.delete',
    'quotations.view',
    'quotations.create',
    'quotations.edit',
    'quotations.convert',
    'payments.view',
    'payments.create',
    'payments.manage_proofs',
    'expenses.view',
    'expenses.manage',
    'reports.view',
}

VIEWER_PERMISSIONS = {
    'clients.view',
    'projects.view',
    'services.view',
    'invoices.view',
    'quotations.view',
    'payments.view',
    'expenses.view',
    'reports.view',
}

MEMBER_PERMISSIONS = VIEWER_PERMISSIONS | {
    'clients.manage',
    'projects.manage',
    'services.manage',
    'invoices.create',
    'invoices.edit',
    'quotations.create',
    'quotations.edit',
    'quotations.convert',
    'payments.create',
    'payments.manage_proofs',
    'expenses.manage',
}

ADMIN_PERMISSIONS = MEMBER_PERMISSIONS | {
    'invoices.delete',
    'members.view',
    'members.invite',
    'members.remove',
    'members.assign_roles',
    'audit.view',
}

MASTER_ADMIN_PERMISSIONS = set(ALL_PERMISSIONS)

ROLE_PERMISSIONS = {
    WorkspaceMembership.ROLE_MASTER_ADMIN: MASTER_ADMIN_PERMISSIONS,
    WorkspaceMembership.ROLE_ADMIN: ADMIN_PERMISSIONS,
    WorkspaceMembership.ROLE_MEMBER: MEMBER_PERMISSIONS,
    WorkspaceMembership.ROLE_VIEWER: VIEWER_PERMISSIONS,
}


def get_permissions_for_role(role: str) -> set:
    return set(ROLE_PERMISSIONS.get(role, set()))


def has_workspace_permission(request, permission: str) -> bool:
    """Check whether the current request has the given permission in request.workspace."""
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return False
    if not getattr(request, 'workspace', None):
        return False
    perms = getattr(request, 'workspace_perms', set())
    return permission in perms


def workspace_permission_required(permission: str):
    """Decorator enforcing active workspace + centralized permission (deny by default)."""
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            kwargs.pop('workspace_slug', None)
            if not getattr(request, 'workspace', None):
                return redirect('workspaces:select')
            if not has_workspace_permission(request, permission):
                raise PermissionDenied(f'Missing required permission: {permission}')
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


def can_assign_role(actor_membership: WorkspaceMembership, target_role: str) -> bool:
    """Prevent privilege escalation when inviting or assigning roles."""
    if target_role not in dict(WorkspaceMembership.ASSIGNABLE_ROLES):
        return False
    if actor_membership.role == WorkspaceMembership.ROLE_MASTER_ADMIN:
        return True
    if actor_membership.role == WorkspaceMembership.ROLE_ADMIN:
        # Workspace Admins cannot create or modify Master Admins
        return target_role in {
            WorkspaceMembership.ROLE_ADMIN,
            WorkspaceMembership.ROLE_MEMBER,
            WorkspaceMembership.ROLE_VIEWER,
        }
    return False
