import re
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.utils import timezone
from accounts.models import get_user_profile
from workspaces.models import SupportAccessRequest, Workspace, WorkspaceMembership
from workspaces.permissions import ALL_PERMISSIONS, VIEWER_PERMISSIONS, get_permissions_for_role

WORKSPACE_PREFIX_RE = re.compile(r'^/w/([^/]+)/')
EXEMPT_PATH_PREFIXES = (
    '/accounts/',
    '/workspaces/',
    '/platform/',
    '/admin/',
    '/static/',
    '/media/',
)


class WorkspaceMiddleware:
    """Resolve and validate the active tenant workspace and permissions on every request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.workspace = None
        request.membership = None
        request.workspace_perms = set()
        request.user_workspaces = []
        request.support_access = None
        request.is_platform_super_master = False

        if not request.user.is_authenticated:
            return self.get_response(request)

        profile = get_user_profile(request.user)
        request.is_platform_super_master = profile.is_platform_super_master

        active_memberships = list(
            WorkspaceMembership.objects.select_related('workspace')
            .filter(user=request.user, status=WorkspaceMembership.STATUS_ACTIVE)
            .order_by('workspace__name')
        )
        request.user_workspaces = [m.workspace for m in active_memberships if m.workspace.status == Workspace.STATUS_ACTIVE]
        membership_by_ws_id = {str(m.workspace_id): m for m in active_memberships}
        membership_by_slug = {m.workspace.slug: m for m in active_memberships}

        path = request.path_info
        if any(path.startswith(p) for p in EXEMPT_PATH_PREFIXES):
            # Still attach last active workspace for navbar switcher context if available
            self._attach_from_session(request, profile, membership_by_ws_id, active_memberships)
            return self.get_response(request)

        # 1. Explicit /w/<workspace_slug>/... route
        match = WORKSPACE_PREFIX_RE.match(path)
        if match:
            slug = match.group(1)
            membership = membership_by_slug.get(slug)
            if membership:
                ws = membership.workspace
                if ws.status != Workspace.STATUS_ACTIVE:
                    return render(request, 'workspaces/suspended.html', {'workspace': ws}, status=403)
                self._activate(request, profile, ws, membership=membership)
                return self.get_response(request)

            # Check Platform Super Master audited support access
            if profile.is_platform_super_master:
                ws = Workspace.objects.filter(slug=slug).first()
                if ws:
                    support = SupportAccessRequest.objects.filter(
                        super_master=request.user,
                        workspace=ws,
                        status=SupportAccessRequest.STATUS_ACTIVE,
                        expires_at__gt=timezone.now(),
                    ).first()
                    if support:
                        request.workspace = ws
                        request.support_access = support
                        request.workspace_perms = (
                            set(ALL_PERMISSIONS) if support.scope == SupportAccessRequest.SCOPE_FULL else set(VIEWER_PERMISSIONS)
                        )
                        return self.get_response(request)

            raise PermissionDenied('You do not have active access to this workspace.')

        # 2. Legacy / root routes (e.g. /, /invoices/, /clients/) -> resolve from session/profile/single membership
        ws, membership = self._attach_from_session(request, profile, membership_by_ws_id, active_memberships)
        if ws and ws.status != Workspace.STATUS_ACTIVE:
            return render(request, 'workspaces/suspended.html', {'workspace': ws}, status=403)

        return self.get_response(request)

    def _activate(self, request, profile, ws, membership):
        request.workspace = ws
        request.membership = membership
        request.workspace_perms = get_permissions_for_role(membership.role)
        ws_id_str = str(ws.id)
        if request.session.get('active_workspace_id') != ws_id_str:
            request.session['active_workspace_id'] = ws_id_str
        if profile.last_workspace_id != ws.id:
            profile.last_workspace = ws
            profile.save(update_fields=['last_workspace', 'updated_at'])

    def _attach_from_session(self, request, profile, membership_by_ws_id, active_memberships):
        session_ws_id = request.session.get('active_workspace_id')
        if session_ws_id and str(session_ws_id) in membership_by_ws_id:
            m = membership_by_ws_id[str(session_ws_id)]
            self._activate(request, profile, m.workspace, m)
            return m.workspace, m

        if profile.last_workspace_id and str(profile.last_workspace_id) in membership_by_ws_id:
            m = membership_by_ws_id[str(profile.last_workspace_id)]
            self._activate(request, profile, m.workspace, m)
            return m.workspace, m

        if len(active_memberships) == 1:
            m = active_memberships[0]
            self._activate(request, profile, m.workspace, m)
            return m.workspace, m

        return None, None
