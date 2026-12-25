import secrets
from datetime import timedelta
from django.conf import settings
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone
from workspaces.models import hash_token


class UserProfile(models.Model):
    """Extended security, verification, 2FA, and platform-level role metadata for auth.User."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    email_verified = models.BooleanField(default=False)
    is_platform_super_master = models.BooleanField(default=False)
    totp_secret = models.CharField(max_length=64, blank=True)
    totp_enabled = models.BooleanField(default=False)
    last_workspace = models.ForeignKey(
        'workspaces.Workspace',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='last_selected_by',
    )
    last_reauth_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Profile({self.user.email or self.user.username})'


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def ensure_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(
            user=instance,
            defaults={'email_verified': instance.is_superuser},
        )


def get_user_profile(user) -> UserProfile:
    profile, _ = UserProfile.objects.get_or_create(
        user=user,
        defaults={'email_verified': getattr(user, 'is_superuser', False)},
    )
    return profile


class EmailVerificationToken(models.Model):
    """Single-use expiring token for email verification and workspace activation."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='verification_tokens')
    workspace = models.ForeignKey('workspaces.Workspace', on_delete=models.CASCADE, null=True, blank=True)
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @classmethod
    def create_for_user(cls, user, workspace=None, ttl_hours: int = 24):
        raw = secrets.token_urlsafe(32)
        obj = cls.objects.create(
            user=user,
            workspace=workspace,
            token_hash=hash_token(raw),
            expires_at=timezone.now() + timedelta(hours=ttl_hours),
        )
        return obj, raw

    @classmethod
    def verify_and_consume(cls, raw_token: str):
        if not raw_token:
            return None
        tok = cls.objects.select_related('user', 'workspace').filter(
            token_hash=hash_token(raw_token),
            used_at__isnull=True,
        ).first()
        if not tok or timezone.now() >= tok.expires_at:
            return None
        tok.used_at = timezone.now()
        tok.save(update_fields=['used_at'])
        return tok


class LoginThrottle(models.Model):
    """Database-backed brute-force login protection."""

    identifier = models.CharField(max_length=255, unique=True, db_index=True)
    failed_attempts = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_attempt_at = models.DateTimeField(auto_now=True)

    def is_locked(self) -> bool:
        if self.locked_until and timezone.now() < self.locked_until:
            return True
        return False


class UserSession(models.Model):
    """Tracks active user sessions for security visibility and remote revocation."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='tracked_sessions')
    session_key = models.CharField(max_length=64, unique=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    last_seen_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-last_seen_at']
