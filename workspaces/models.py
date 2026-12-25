import hashlib
import secrets
import uuid
from datetime import timedelta
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone
from django.utils.text import slugify


def hash_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of a raw token (never store plaintext tokens)."""
    return hashlib.sha256(raw_token.encode('utf-8')).hexdigest()


class Workspace(models.Model):
    """Independent tenant organization."""

    STATUS_PENDING = 'pending_verification'
    STATUS_ACTIVE = 'active'
    STATUS_SUSPENDED = 'suspended'
    STATUS_ARCHIVED = 'archived'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending Verification'),
        (STATUS_ACTIVE, 'Active'),
        (STATUS_SUSPENDED, 'Suspended'),
        (STATUS_ARCHIVED, 'Archived'),
    ]

    PLAN_FREE = 'free'
    PLAN_PRO = 'pro'
    PLAN_ENTERPRISE = 'enterprise'
    PLAN_CHOICES = [
        (PLAN_FREE, 'Starter / Free'),
        (PLAN_PRO, 'Pro Studio'),
        (PLAN_ENTERPRISE, 'Enterprise'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=160, unique=True, db_index=True)
    logo_path = models.CharField(max_length=512, blank=True, null=True)
    contact_email = models.EmailField()
    status = models.CharField(max_length=25, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    plan = models.CharField(max_length=25, choices=PLAN_CHOICES, default=PLAN_FREE)
    max_members = models.PositiveIntegerField(default=5)
    max_invoices_per_month = models.PositiveIntegerField(default=100)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_workspaces',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        indexes = [
            models.Index(fields=['status', 'slug']),
        ]

    def __str__(self):
        return f'{self.name} ({self.slug})'

    @classmethod
    def generate_unique_slug(cls, name: str) -> str:
        base = slugify(name)[:140] or 'workspace'
        candidate = base
        counter = 1
        while cls.objects.filter(slug=candidate).exists():
            counter += 1
            candidate = f'{base}-{counter}'
        return candidate


class WorkspaceMembership(models.Model):
    """Links a User to a Workspace with a specific role and status."""

    ROLE_MASTER_ADMIN = 'master_admin'
    ROLE_ADMIN = 'admin'
    ROLE_MEMBER = 'member'
    ROLE_VIEWER = 'viewer'

    ROLE_CHOICES = [
        (ROLE_MASTER_ADMIN, 'Workspace Master Admin'),
        (ROLE_ADMIN, 'Workspace Admin'),
        (ROLE_MEMBER, 'Workspace Member'),
        (ROLE_VIEWER, 'Workspace Viewer'),
    ]

    # Roles assignable by workspace admins (never Platform Super Master)
    ASSIGNABLE_ROLES = [
        (ROLE_MASTER_ADMIN, 'Workspace Master Admin'),
        (ROLE_ADMIN, 'Workspace Admin'),
        (ROLE_MEMBER, 'Workspace Member'),
        (ROLE_VIEWER, 'Workspace Viewer'),
    ]

    STATUS_INVITED = 'invited'
    STATUS_ACTIVE = 'active'
    STATUS_SUSPENDED = 'suspended'
    STATUS_REMOVED = 'removed'

    STATUS_CHOICES = [
        (STATUS_INVITED, 'Invited'),
        (STATUS_ACTIVE, 'Active'),
        (STATUS_SUSPENDED, 'Suspended'),
        (STATUS_REMOVED, 'Removed'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='workspace_memberships',
    )
    workspace = models.ForeignKey(
        Workspace,
        on_delete=models.CASCADE,
        related_name='memberships',
    )
    role = models.CharField(max_length=25, choices=ROLE_CHOICES, default=ROLE_MEMBER)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    invited_at = models.DateTimeField(null=True, blank=True)
    joined_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'workspace'], name='unique_user_workspace_membership'),
        ]
        indexes = [
            models.Index(fields=['workspace', 'status']),
            models.Index(fields=['user', 'status']),
            models.Index(fields=['workspace', 'role']),
        ]

    def __str__(self):
        return f'{self.user.email or self.user.username} -> {self.workspace.slug} ({self.role})'

    def _is_last_active_master_admin(self) -> bool:
        if not self.pk:
            return False
        other_masters = WorkspaceMembership.objects.filter(
            workspace=self.workspace,
            role=self.ROLE_MASTER_ADMIN,
            status=self.STATUS_ACTIVE,
        ).exclude(pk=self.pk)
        return not other_masters.exists()

    def ensure_not_last_master_admin_loss(self, new_role: str = None, new_status: str = None):
        """Prevent removing or demoting the last active Workspace Master Admin."""
        if not self.pk:
            return
        orig = WorkspaceMembership.objects.get(pk=self.pk)
        was_active_master = orig.role == self.ROLE_MASTER_ADMIN and orig.status == self.STATUS_ACTIVE
        if not was_active_master:
            return
        target_role = new_role if new_role is not None else self.role
        target_status = new_status if new_status is not None else self.status
        still_active_master = target_role == self.ROLE_MASTER_ADMIN and target_status == self.STATUS_ACTIVE
        if not still_active_master and self._is_last_active_master_admin():
            raise ValidationError('Cannot remove or demote the last active Workspace Master Admin.')


class WorkspaceInvitation(models.Model):
    """Cryptographically secure, single-use invitation to join a Workspace."""

    STATUS_PENDING = 'pending'
    STATUS_ACCEPTED = 'accepted'
    STATUS_REVOKED = 'revoked'
    STATUS_EXPIRED = 'expired'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending'),
        (STATUS_ACCEPTED, 'Accepted'),
        (STATUS_REVOKED, 'Revoked'),
        (STATUS_EXPIRED, 'Expired'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name='invitations')
    email = models.EmailField(db_index=True)
    role = models.CharField(max_length=25, choices=WorkspaceMembership.ASSIGNABLE_ROLES, default=WorkspaceMembership.ROLE_MEMBER)
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='sent_invitations')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['workspace', 'email', 'status']),
        ]

    def __str__(self):
        return f'Invite {self.email} -> {self.workspace.slug} ({self.status})'

    @property
    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at

    @classmethod
    def create_invitation(cls, *, workspace: Workspace, email: str, role: str, invited_by, ttl_hours: int = 72):
        normalized_email = email.strip().lower()
        raw_token = secrets.token_urlsafe(32)
        invite = cls.objects.create(
            workspace=workspace,
            email=normalized_email,
            role=role,
            token_hash=hash_token(raw_token),
            invited_by=invited_by,
            status=cls.STATUS_PENDING,
            expires_at=timezone.now() + timedelta(hours=ttl_hours),
        )
        return invite, raw_token

    @classmethod
    def get_valid_by_token(cls, raw_token: str):
        if not raw_token:
            return None
        inv = cls.objects.select_related('workspace').filter(
            token_hash=hash_token(raw_token),
            status=cls.STATUS_PENDING,
        ).first()
        if not inv:
            return None
        if inv.is_expired:
            inv.status = cls.STATUS_EXPIRED
            inv.save(update_fields=['status'])
            return None
        return inv


class SupportAccessRequest(models.Model):
    """Explicit, time-limited, audited support access for Platform Super Master."""

    SCOPE_READ_ONLY = 'read_only'
    SCOPE_FULL = 'full'
    SCOPE_CHOICES = [
        (SCOPE_READ_ONLY, 'Read-Only Support'),
        (SCOPE_FULL, 'Full Support Access'),
    ]

    STATUS_ACTIVE = 'active'
    STATUS_REVOKED = 'revoked'
    STATUS_EXPIRED = 'expired'
    STATUS_CHOICES = [
        (STATUS_ACTIVE, 'Active'),
        (STATUS_REVOKED, 'Revoked'),
        (STATUS_EXPIRED, 'Expired'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    super_master = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='support_access_requests')
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name='support_access_requests')
    reason = models.TextField()
    scope = models.CharField(max_length=20, choices=SCOPE_CHOICES, default=SCOPE_READ_ONLY)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE, db_index=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    @property
    def is_valid(self) -> bool:
        return self.status == self.STATUS_ACTIVE and timezone.now() < self.expires_at
