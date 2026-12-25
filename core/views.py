from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from core.forms import BusinessProfileForm
from core.models import ActivityLog, BusinessProfile
from core.storage import StorageServiceError, storage_service
from workspaces.permissions import workspace_permission_required


@login_required
@workspace_permission_required('workspace.settings')
def business_settings(request):
    """Create or update persistent business branding, tax, and payment settings."""
    profile = BusinessProfile.get_for_workspace(request.workspace)
    if request.method == 'POST':
        form = BusinessProfileForm(request.POST, request.FILES, instance=profile)
        if form.is_valid():
            logo_file = request.FILES.get('logo')
            clear_logo = request.POST.get('logo-clear') == 'on'

            if logo_file and storage_service.is_configured():
                try:
                    new_logo_path = storage_service.replace_image(
                        logo_file,
                        old_path=profile.logo_path or '',
                        user_id=request.user.pk,
                        folder='business-logos',
                    )
                    profile = form.save(commit=False)
                    profile.logo_path = new_logo_path
                    profile.logo = None
                    profile.save()
                except StorageServiceError as exc:
                    messages.error(request, str(exc))
                    return render(request, 'core/settings.html', {'form': form, 'profile': profile})
            else:
                profile = form.save(commit=False)
                if clear_logo and profile.logo_path:
                    old_path = profile.logo_path
                    profile.logo_path = None
                    storage_service.delete_file(old_path)
                profile.save()

            ActivityLog.log(
                request.user,
                action='updated',
                entity_type='BusinessProfile',
                entity_id=profile.pk,
                description=f'Updated business settings for {profile.business_name}.',
                workspace=request.workspace,
            )
            messages.success(request, 'Business settings saved successfully.')
            return redirect('core:business_settings')
        messages.error(request, 'Please correct the errors below.')
    else:
        form = BusinessProfileForm(instance=profile)

    return render(request, 'core/settings.html', {'form': form, 'profile': profile})


def error_403(request, exception=None):
    return render(request, 'errors/403.html', status=403)


def error_404(request, exception=None):
    return render(request, 'errors/404.html', status=404)


def error_500(request):
    return render(request, 'errors/500.html', status=500)
