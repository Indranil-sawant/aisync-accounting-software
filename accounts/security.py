from datetime import timedelta
from django.utils import timezone
from accounts.models import LoginThrottle, UserSession, get_user_profile

MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 15


def normalize_email(email: str) -> str:
    return (email or '').strip().lower()


def get_client_ip(request) -> str:
    xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '127.0.0.1')


def _throttle_key(ip: str, identifier: str) -> str:
    return f'{ip}|{normalize_email(identifier)}'[:250]


def is_login_throttled(ip: str, identifier: str) -> bool:
    key = _throttle_key(ip, identifier)
    entry = LoginThrottle.objects.filter(identifier=key).first()
    return bool(entry and entry.is_locked())


def record_failed_login(ip: str, identifier: str):
    key = _throttle_key(ip, identifier)
    entry, _ = LoginThrottle.objects.get_or_create(identifier=key)
    if entry.locked_until and timezone.now() >= entry.locked_until:
        entry.failed_attempts = 0
        entry.locked_until = None
    entry.failed_attempts += 1
    if entry.failed_attempts >= MAX_FAILED_LOGINS:
        entry.locked_until = timezone.now() + timedelta(minutes=LOCKOUT_MINUTES)
    entry.save()


def clear_login_throttle(ip: str, identifier: str):
    key = _throttle_key(ip, identifier)
    LoginThrottle.objects.filter(identifier=key).delete()


def track_user_session(request, user):
    if not request.session.session_key:
        request.session.save()
    UserSession.objects.update_or_create(
        session_key=request.session.session_key,
        defaults={
            'user': user,
            'ip_address': get_client_ip(request),
            'user_agent': (request.META.get('HTTP_USER_AGENT') or '')[:300],
        },
    )


def has_recent_reauth(user, max_age_minutes: int = 15) -> bool:
    profile = get_user_profile(user)
    if not profile.last_reauth_at:
        return False
    return timezone.now() - profile.last_reauth_at <= timedelta(minutes=max_age_minutes)
