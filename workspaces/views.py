from datetime import timedelta
from functools import wraps
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from accounts.models import get_user_profile
from accounts.security import has_recent_reauth, normalize_email, track_user_session
from core.models import ActivityLog, BusinessProfile
from workspaces.models import SupportAccessRequest, Workspace, WorkspaceInvitation, WorkspaceMembership
from workspaces.permissions import can_assign_role, workspace_permission_required

User = get_user_model()


def platform_super_master_required(view_func):
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        profile = get_user_profile(request.user)
        if not profile.is_platform_super_master:
            raise PermissionDenied('Platform Super Master access required.')
        return view_func(request, *args, **kwargs)
    return _wrapped


@login_required
def post_login_redirect(request):
    profile = get_user_profile(request.user)
    memberships = list(
        WorkspaceMembership.objects.select_related('workspace')
        .filter(
            user=request.user,
            status=WorkspaceMembership.STATUS_ACTIVE,
            workspace__status=Workspace.STATUS_ACTIVE,
        )
        .order_by('workspace__name')
    )
    if len(memberships) == 1:
        ws = memberships[0].workspace
        request.session['active_workspace_id'] = str(ws.id)
        return redirect('ws:workspace_dashboard', workspace_slug=ws.slug)
    if len(memberships) > 1:
        return redirect('workspaces:select')
    if profile.is_platform_super_master:
        return redirect('platform:dashboard')
    return redirect('workspaces:select')


@login_required
def workspace_select(request):
    memberships = WorkspaceMembership.objects.select_related('workspace').filter(
        user=request.user,
        status=WorkspaceMembership.STATUS_ACTIVE,
    ).order_by('workspace__name')
    return render(request, 'workspaces/select.html', {'memberships': memberships})


@login_required
@require_POST
def workspace_switch(request):
    ws_id = request.POST.get('workspace_id', '').strip()
    membership = get_object_or_404(
        WorkspaceMembership.objects.select_related('workspace'),
        user=request.user,
        workspace_id=ws_id,
        status=WorkspaceMembership.STATUS_ACTIVE,
    )
    ws = membership.workspace
    if ws.status != Workspace.STATUS_ACTIVE:
        return render(request, 'workspaces/suspended.html', {'workspace': ws}, status=403)
    request.session['active_workspace_id'] = str(ws.id)
    profile = get_user_profile(request.user)
    profile.last_workspace = ws
    profile.save(update_fields=['last_workspace', 'updated_at'])
    return redirect('ws:workspace_dashboard', workspace_slug=ws.slug)


@login_required
def workspace_create(request):
    has_existing = WorkspaceMembership.objects.filter(user=request.user).exists()
    if has_existing and not has_recent_reauth(request.user):
        return redirect(f"{reverse('accounts:reauth')}?next={reverse('workspaces:create')}")

    if request.method == 'POST':
        name = (request.POST.get('name') or '').strip()
        contact_email = normalize_email(request.POST.get('contact_email') or request.user.email)
        if not name:
            messages.error(request, 'Workspace name is required.')
        elif not contact_email:
            messages.error(request, 'Contact email is required.')
        else:
            with transaction.atomic():
                ws = Workspace.objects.create(
                    name=name,
                    slug=Workspace.generate_unique_slug(name),
                    contact_email=contact_email,
                    status=Workspace.STATUS_ACTIVE,
                    created_by=request.user,
                )
                WorkspaceMembership.objects.create(
                    user=request.user,
                    workspace=ws,
                    role=WorkspaceMembership.ROLE_MASTER_ADMIN,
                    status=WorkspaceMembership.STATUS_ACTIVE,
                    joined_at=timezone.now(),
                )
                BusinessProfile.objects.create(
                    workspace=ws,
                    business_name=name,
                    email=contact_email,
                )
                ActivityLog.log(request.user, 'created', 'Workspace', ws.pk, f'Created workspace "{ws.name}".', workspace=ws)
            request.session['active_workspace_id'] = str(ws.id)
            messages.success(request, f'Workspace "{ws.name}" created.')
            return redirect('ws:workspace_dashboard', workspace_slug=ws.slug)

    return render(request, 'workspaces/create.html')


# --- Workspace Member & Invitation Management ---

@login_required
@workspace_permission_required('members.view')
def member_list(request, workspace_slug=None):
    ws = request.workspace
    members = WorkspaceMembership.objects.filter(workspace=ws).exclude(
        status=WorkspaceMembership.STATUS_REMOVED
    ).select_related('user').order_by('role', 'user__email')
    invitations = WorkspaceInvitation.objects.filter(workspace=ws, status=WorkspaceInvitation.STATUS_PENDING)
    assignable_roles = [
        (r, label) for r, label in WorkspaceMembership.ASSIGNABLE_ROLES
        if request.membership and can_assign_role(request.membership, r)
    ]
    return render(
        request,
        'workspaces/members.html',
        {
            'members': members,
            'invitations': invitations,
            'assignable_roles': assignable_roles,
        },
    )


def _send_invitation_email(request, invite: WorkspaceInvitation, raw_token: str):
    accept_url = request.build_absolute_uri(reverse('workspaces:accept_invitation', args=[raw_token]))
    send_mail(
        subject=f'Invitation to join {invite.workspace.name} on AIsync Invoices',
        message=(
            f'You have been invited to join "{invite.workspace.name}" as {invite.get_role_display()}.\n\n'
            f'Accept your invitation here:\n{accept_url}\n\n'
            f'This invitation expires in 72 hours.'
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[invite.email],
        fail_silently=False,
    )


@login_required
@workspace_permission_required('members.invite')
@require_POST
def member_invite(request, workspace_slug=None):
    ws = request.workspace
    email = normalize_email(request.POST.get('email'))
    role = request.POST.get('role', WorkspaceMembership.ROLE_MEMBER)

    if not email:
        messages.error(request, 'Email address is required.')
        return redirect('ws:members', workspace_slug=ws.slug)

    if not request.membership or not can_assign_role(request.membership, role):
        raise PermissionDenied('You cannot assign this role.')

    active_count = WorkspaceMembership.objects.filter(workspace=ws, status=WorkspaceMembership.STATUS_ACTIVE).count()
    if active_count >= ws.max_members:
        messages.error(request, f'Workspace member limit ({ws.max_members}) reached for current plan.')
        return redirect('ws:members', workspace_slug=ws.slug)

    existing_member = WorkspaceMembership.objects.filter(
        workspace=ws,
        user__email__iexact=email,
        status__in=[WorkspaceMembership.STATUS_ACTIVE, WorkspaceMembership.STATUS_SUSPENDED],
    ).first()
    if existing_member:
        messages.warning(request, 'This user is already a member of this workspace.')
        return redirect('ws:members', workspace_slug=ws.slug)

    invite, raw_token = WorkspaceInvitation.create_invitation(
        workspace=ws,
        email=email,
        role=role,
        invited_by=request.user,
    )
    _send_invitation_email(request, invite, raw_token)
    ActivityLog.log(request.user, 'invited', 'WorkspaceInvitation', invite.pk, f'Invited {email} as {role}.', workspace=ws)
    messages.success(request, f'Invitation sent to {email}.')
    return redirect('ws:members', workspace_slug=ws.slug)


def invitation_accept(request, token):
    invite = WorkspaceInvitation.get_valid_by_token(token)
    if not invite:
        return render(request, 'workspaces/invitation_invalid.html', status=400)

    existing_user = User.objects.filter(email__iexact=invite.email).first()

    if existing_user:
        if not request.user.is_authenticated:
            messages.info(request, f'Please sign in as {invite.email} to accept this invitation.')
            return redirect(f"{reverse('accounts:login')}?next={request.path}")
        if normalize_email(request.user.email) != invite.email:
            raise PermissionDenied('This invitation was issued for a different email address.')

        if request.method == 'POST':
            with transaction.atomic():
                membership, created = WorkspaceMembership.objects.get_or_create(
                    user=request.user,
                    workspace=invite.workspace,
                    defaults={
                        'role': invite.role,
                        'status': WorkspaceMembership.STATUS_ACTIVE,
                        'invited_at': invite.created_at,
                        'joined_at': timezone.now(),
                    },
                )
                if not created and membership.status == WorkspaceMembership.STATUS_REMOVED:
                    membership.role = invite.role
                    membership.status = WorkspaceMembership.STATUS_ACTIVE
                    membership.joined_at = timezone.now()
                    membership.save(update_fields=['role', 'status', 'joined_at', 'updated_at'])

                invite.status = WorkspaceInvitation.STATUS_ACCEPTED
                invite.accepted_at = timezone.now()
                invite.save(update_fields=['status', 'accepted_at'])
                ActivityLog.log(request.user, 'joined', 'WorkspaceMembership', membership.pk, f'Accepted invitation to {invite.workspace.name}.', workspace=invite.workspace)

            request.session['active_workspace_id'] = str(invite.workspace.id)
            messages.success(request, f'You have joined "{invite.workspace.name}".')
            return redirect('ws:workspace_dashboard', workspace_slug=invite.workspace.slug)

        return render(request, 'workspaces/invitation_accept.html', {'invite': invite, 'existing_user': True})

    # New user account setup
    if request.method == 'POST':
        full_name = (request.POST.get('full_name') or '').strip()
        password = request.POST.get('password') or ''
        confirm = request.POST.get('confirm_password') or ''
        if not full_name:
            messages.error(request, 'Full name is required.')
        elif password != confirm:
            messages.error(request, 'Passwords do not match.')
        else:
            try:
                validate_password(password)
                with transaction.atomic():
                    user = User.objects.create_user(
                        username=invite.email,
                        email=invite.email,
                        password=password,
                        first_name=full_name[:150],
                        is_active=True,
                    )
                    profile = get_user_profile(user)
                    profile.email_verified = True
                    profile.save(update_fields=['email_verified'])

                    membership = WorkspaceMembership.objects.create(
                        user=user,
                        workspace=invite.workspace,
                        role=invite.role,
                        status=WorkspaceMembership.STATUS_ACTIVE,
                        invited_at=invite.created_at,
                        joined_at=timezone.now(),
                    )
                    invite.status = WorkspaceInvitation.STATUS_ACCEPTED
                    invite.accepted_at = timezone.now()
                    invite.save(update_fields=['status', 'accepted_at'])
                    ActivityLog.log(user, 'joined', 'WorkspaceMembership', membership.pk, f'Created account and joined {invite.workspace.name}.', workspace=invite.workspace)

                login(request, user, backend='accounts.backends.EmailOrUsernameBackend')
                track_user_session(request, user)
                request.session['active_workspace_id'] = str(invite.workspace.id)
                messages.success(request, f'Welcome to "{invite.workspace.name}"!')
                return redirect('ws:workspace_dashboard', workspace_slug=invite.workspace.slug)
            except ValidationError as exc:
                messages.error(request, '; '.join(exc.messages))

    return render(request, 'workspaces/invitation_accept.html', {'invite': invite, 'existing_user': False})


@login_required
@workspace_permission_required('members.invite')
@require_POST
def invitation_revoke(request, invite_id, workspace_slug=None):
    ws = request.workspace
    invite = get_object_or_404(WorkspaceInvitation, pk=invite_id, workspace=ws)
    if invite.status == WorkspaceInvitation.STATUS_PENDING:
        invite.status = WorkspaceInvitation.STATUS_REVOKED
        invite.save(update_fields=['status'])
        ActivityLog.log(request.user, 'revoked', 'WorkspaceInvitation', invite.pk, f'Revoked invitation for {invite.email}.', workspace=ws)
        messages.success(request, f'Invitation for {invite.email} revoked.')
    return redirect('ws:members', workspace_slug=ws.slug)


@login_required
@workspace_permission_required('members.assign_roles')
@require_POST
def member_update_role(request, membership_id, workspace_slug=None):
    ws = request.workspace
    target = get_object_or_404(WorkspaceMembership, pk=membership_id, workspace=ws)
    new_role = request.POST.get('role')

    if not request.membership or not can_assign_role(request.membership, new_role):
        raise PermissionDenied('You cannot assign this role.')
    if target.role == WorkspaceMembership.ROLE_MASTER_ADMIN and request.membership.role != WorkspaceMembership.ROLE_MASTER_ADMIN:
        raise PermissionDenied('Only a Workspace Master Admin can modify another Master Admin.')

    try:
        with transaction.atomic():
            target.ensure_not_last_master_admin_loss(new_role=new_role)
            old_role = target.role
            target.role = new_role
            target.save(update_fields=['role', 'updated_at'])
            ActivityLog.log(
                request.user,
                'role_changed',
                'WorkspaceMembership',
                target.pk,
                f'Changed role for {target.user.email or target.user.username} from {old_role} to {new_role}.',
                workspace=ws,
            )
        messages.success(request, 'Member role updated.')
    except ValidationError as exc:
        messages.error(request, '; '.join(exc.messages))
    return redirect('ws:members', workspace_slug=ws.slug)


@login_required
@workspace_permission_required('members.remove')
@require_POST
def member_change_status(request, membership_id, workspace_slug=None):
    ws = request.workspace
    target = get_object_or_404(WorkspaceMembership, pk=membership_id, workspace=ws)
    new_status = request.POST.get('status')
    if new_status not in (WorkspaceMembership.STATUS_ACTIVE, WorkspaceMembership.STATUS_SUSPENDED, WorkspaceMembership.STATUS_REMOVED):
        return redirect('ws:members', workspace_slug=ws.slug)
    if target.role == WorkspaceMembership.ROLE_MASTER_ADMIN and request.membership.role != WorkspaceMembership.ROLE_MASTER_ADMIN:
        raise PermissionDenied('Only a Workspace Master Admin can suspend or remove another Master Admin.')

    try:
        with transaction.atomic():
            target.ensure_not_last_master_admin_loss(new_status=new_status)
            target.status = new_status
            target.save(update_fields=['status', 'updated_at'])
            ActivityLog.log(
                request.user,
                f'member_{new_status}',
                'WorkspaceMembership',
                target.pk,
                f'Set membership status for {target.user.email or target.user.username} to {new_status}.',
                workspace=ws,
            )
        messages.success(request, f'Member status updated to {new_status}.')
    except ValidationError as exc:
        messages.error(request, '; '.join(exc.messages))
    return redirect('ws:members', workspace_slug=ws.slug)


@login_required
@workspace_permission_required('audit.view')
def workspace_audit_log(request, workspace_slug=None):
    logs = ActivityLog.objects.filter(workspace=request.workspace).select_related('user')[:100]
    return render(request, 'workspaces/audit_logs.html', {'logs': logs})


# --- Platform Super Master Dashboard ---

@platform_super_master_required
def platform_dashboard(request):
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    workspaces = Workspace.objects.all().order_by('-created_at')
    if query:
        workspaces = workspaces.filter(Q(name__icontains=query) | Q(slug__icontains=query) | Q(contact_email__icontains=query))
    if status_filter:
        workspaces = workspaces.filter(status=status_filter)

    stats = {
        'total_workspaces': Workspace.objects.count(),
        'active_workspaces': Workspace.objects.filter(status=Workspace.STATUS_ACTIVE).count(),
        'pending_workspaces': Workspace.objects.filter(status=Workspace.STATUS_PENDING).count(),
        'suspended_workspaces': Workspace.objects.filter(status=Workspace.STATUS_SUSPENDED).count(),
        'archived_workspaces': Workspace.objects.filter(status=Workspace.STATUS_ARCHIVED).count(),
        'total_users': User.objects.filter(is_active=True).count(),
        'total_memberships': WorkspaceMembership.objects.filter(status=WorkspaceMembership.STATUS_ACTIVE).count(),
    }
    platform_logs = ActivityLog.objects.select_related('user', 'workspace')[:25]
    pending_workspaces = Workspace.objects.filter(status=Workspace.STATUS_PENDING).select_related('created_by').order_by('-created_at')
    return render(
        request,
        'platform/dashboard.html',
        {
            'stats': stats,
            'pending_workspaces': pending_workspaces,
            'workspaces': workspaces[:50],
            'platform_logs': platform_logs,
            'query': query,
            'status_filter': status_filter,
            'status_choices': Workspace.STATUS_CHOICES,
        },
    )


@platform_super_master_required
@require_POST
def platform_approve_workspace(request, workspace_id):
    """Approve a pending workspace and activate its creator account so they can log in."""
    ws = get_object_or_404(Workspace, pk=workspace_id)
    with transaction.atomic():
        ws.status = Workspace.STATUS_ACTIVE
        ws.save(update_fields=['status', 'updated_at'])

        if ws.created_by:
            owner = ws.created_by
            owner.is_active = True
            owner.save(update_fields=['is_active'])
            profile = get_user_profile(owner)
            profile.email_verified = True
            profile.save(update_fields=['email_verified', 'updated_at'])

        ActivityLog.log(
            request.user,
            'approved_by_admin',
            'Workspace',
            ws.pk,
            f'Platform Super Master approved workspace "{ws.slug}" and activated owner account.',
            workspace=ws,
        )
    messages.success(request, f'Approved "{ws.name}". The owner can now sign in.')
    return redirect('platform:dashboard')


@platform_super_master_required
def platform_workspace_detail(request, workspace_id):
    ws = get_object_or_404(Workspace, pk=workspace_id)
    members_count = ws.memberships.filter(status=WorkspaceMembership.STATUS_ACTIVE).count()
    support_requests = ws.support_access_requests.select_related('super_master')[:10]
    return render(
        request,
        'platform/workspace_detail.html',
        {
            'target_workspace': ws,
            'members_count': members_count,
            'support_requests': support_requests,
            'status_choices': Workspace.STATUS_CHOICES,
            'plan_choices': Workspace.PLAN_CHOICES,
        },
    )


@platform_super_master_required
@require_POST
def platform_workspace_update(request, workspace_id):
    ws = get_object_or_404(Workspace, pk=workspace_id)
    new_status = request.POST.get('status')
    new_plan = request.POST.get('plan')
    max_members = request.POST.get('max_members')
    max_invoices = request.POST.get('max_invoices_per_month')

    updated = []
    if new_status in dict(Workspace.STATUS_CHOICES) and new_status != ws.status:
        ws.status = new_status
        updated.append('status')
        if new_status == Workspace.STATUS_ACTIVE and ws.created_by:
            owner = ws.created_by
            if not owner.is_active:
                owner.is_active = True
                owner.save(update_fields=['is_active'])
            owner_profile = get_user_profile(owner)
            if not owner_profile.email_verified:
                owner_profile.email_verified = True
                owner_profile.save(update_fields=['email_verified', 'updated_at'])
    if new_plan in dict(Workspace.PLAN_CHOICES) and new_plan != ws.plan:
        ws.plan = new_plan
        updated.append('plan')
    if max_members and max_members.isdigit():
        ws.max_members = max(1, int(max_members))
        updated.append('max_members')
    if max_invoices and max_invoices.isdigit():
        ws.max_invoices_per_month = max(1, int(max_invoices))
        updated.append('max_invoices_per_month')

    if updated:
        ws.save(update_fields=updated + ['updated_at'])
        ActivityLog.log(
            request.user,
            'platform_updated',
            'Workspace',
            ws.pk,
            f'Platform Super Master updated {", ".join(updated)} on workspace "{ws.slug}".',
            workspace=ws,
        )
        messages.success(request, 'Workspace updated.')
    return redirect('platform:workspace_detail', workspace_id=ws.pk)


@platform_super_master_required
@require_POST
def platform_request_support_access(request, workspace_id):
    ws = get_object_or_404(Workspace, pk=workspace_id)
    reason = (request.POST.get('reason') or '').strip()
    scope = request.POST.get('scope', SupportAccessRequest.SCOPE_READ_ONLY)
    hours = int(request.POST.get('hours', 2) or 2)
    if not reason:
        messages.error(request, 'A support reason is required for audited access.')
        return redirect('platform:workspace_detail', workspace_id=ws.pk)

    req = SupportAccessRequest.objects.create(
        super_master=request.user,
        workspace=ws,
        reason=reason,
        scope=scope if scope in dict(SupportAccessRequest.SCOPE_CHOICES) else SupportAccessRequest.SCOPE_READ_ONLY,
        expires_at=timezone.now() + timedelta(hours=min(max(hours, 1), 24)),
    )
    ActivityLog.log(
        request.user,
        'support_access_granted',
        'SupportAccessRequest',
        req.pk,
        f'Platform Super Master initiated {req.scope} support access for "{ws.slug}". Reason: {reason}',
        workspace=ws,
    )
    messages.success(request, f'Audited support access active for {hours}h.')
    return redirect('ws:workspace_dashboard', workspace_slug=ws.slug)
