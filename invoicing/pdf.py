from pathlib import Path
from django.conf import settings
from django.template.loader import render_to_string
import weasyprint
from core.models import BusinessProfile
from core.storage import StorageServiceError, storage_service


def _resolve_logo_src(profile: BusinessProfile, is_preview: bool = False) -> str:
    if not profile:
        return ''
    if profile.logo_path and storage_service.is_configured():
        try:
            return storage_service.get_signed_url(profile.logo_path)
        except StorageServiceError:
            pass
    if not profile.logo:
        return ''
    if is_preview:
        return profile.logo.url
    try:
        logo_path = Path(profile.logo.path)
        if logo_path.exists():
            return logo_path.as_uri()
    except Exception:
        pass
    return profile.logo.url


def render_invoice_pdf(invoice, request=None) -> bytes:
    profile = BusinessProfile.get_for_workspace(invoice.workspace)
    html_string = render_to_string(
        'invoicing/invoice_pdf.html',
        {
            'invoice': invoice,
            'business_profile': profile,
            'logo_src': _resolve_logo_src(profile, is_preview=False),
            'currency_symbol': getattr(settings, 'CURRENCY_SYMBOL', '₹'),
            'is_preview': False,
        },
        request=request,
    )
    base_url = request.build_absolute_uri('/') if request else Path(settings.BASE_DIR).as_uri()
    return weasyprint.HTML(string=html_string, base_url=base_url).write_pdf()


def render_quotation_pdf(quotation, request=None) -> bytes:
    profile = BusinessProfile.get_for_workspace(quotation.workspace)
    html_string = render_to_string(
        'quotations/quotation_pdf.html',
        {
            'quotation': quotation,
            'business_profile': profile,
            'logo_src': _resolve_logo_src(profile, is_preview=False),
            'currency_symbol': getattr(settings, 'CURRENCY_SYMBOL', '₹'),
            'is_preview': False,
        },
        request=request,
    )
    base_url = request.build_absolute_uri('/') if request else Path(settings.BASE_DIR).as_uri()
    return weasyprint.HTML(string=html_string, base_url=base_url).write_pdf()
