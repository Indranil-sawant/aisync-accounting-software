from django.conf import settings


def business_context(request):
    """Inject workspace-scoped business profile, signed logo URL, and workspace context."""
    profile = None
    logo_url = ''
    ws = getattr(request, 'workspace', None)
    try:
        from core.models import BusinessProfile
        from core.storage import StorageServiceError, storage_service

        if ws is not None:
            profile = BusinessProfile.objects.filter(workspace=ws).first()
        elif not getattr(request, 'user', None) or not request.user.is_authenticated:
            profile = BusinessProfile.objects.filter(workspace__isnull=True).first() or BusinessProfile.objects.first()

        if profile:
            if profile.logo_path and storage_service.is_configured():
                try:
                    logo_url = storage_service.get_signed_url(profile.logo_path)
                except StorageServiceError:
                    logo_url = ''
            elif profile.logo:
                logo_url = profile.logo.url
    except Exception:
        profile = None
        logo_url = ''

    return {
        'business_profile': profile,
        'business_logo_url': logo_url,
        'current_workspace': ws,
        'current_membership': getattr(request, 'membership', None),
        'workspace_perms': getattr(request, 'workspace_perms', set()),
        'user_workspaces': getattr(request, 'user_workspaces', []),
        'is_platform_super_master': getattr(request, 'is_platform_super_master', False),
        'currency_symbol': getattr(settings, 'CURRENCY_SYMBOL', '₹'),
        'currency_code': getattr(settings, 'CURRENCY_CODE', 'INR'),
    }
