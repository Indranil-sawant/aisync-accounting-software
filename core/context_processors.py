from django.conf import settings


def business_context(request):
    """Inject business profile, signed logo URL (when in Supabase Storage), and currency settings."""
    profile = None
    logo_url = ''
    try:
        from core.models import BusinessProfile
        from core.storage import StorageServiceError, storage_service

        profile = BusinessProfile.objects.first()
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
        'currency_symbol': getattr(settings, 'CURRENCY_SYMBOL', '₹'),
        'currency_code': getattr(settings, 'CURRENCY_CODE', 'INR'),
    }
