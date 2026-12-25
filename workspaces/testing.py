from django.utils import timezone
from accounts.models import get_user_profile
from workspaces.models import Workspace, WorkspaceMembership


def setup_user_workspace(user, name='Test Studio', role=WorkspaceMembership.ROLE_MASTER_ADMIN):
    """Test helper: verify user email, create an active workspace, and attach membership."""
    profile = get_user_profile(user)
    profile.email_verified = True
    profile.save(update_fields=['email_verified'])

    ws = Workspace.objects.create(
        name=name,
        slug=Workspace.generate_unique_slug(name),
        contact_email=user.email or f'{user.username}@example.com',
        status=Workspace.STATUS_ACTIVE,
        created_by=user,
    )
    membership = WorkspaceMembership.objects.create(
        user=user,
        workspace=ws,
        role=role,
        status=WorkspaceMembership.STATUS_ACTIVE,
        joined_at=timezone.now(),
    )
    return ws, membership
