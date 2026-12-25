from django.contrib import admin
from workspaces.models import SupportAccessRequest, Workspace, WorkspaceInvitation, WorkspaceMembership


@admin.register(Workspace)
class WorkspaceAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'status', 'plan', 'contact_email', 'created_at')
    list_filter = ('status', 'plan')
    search_fields = ('name', 'slug', 'contact_email')


@admin.register(WorkspaceMembership)
class WorkspaceMembershipAdmin(admin.ModelAdmin):
    list_display = ('user', 'workspace', 'role', 'status', 'joined_at')
    list_filter = ('role', 'status')
    search_fields = ('user__email', 'user__username', 'workspace__slug')


@admin.register(WorkspaceInvitation)
class WorkspaceInvitationAdmin(admin.ModelAdmin):
    list_display = ('email', 'workspace', 'role', 'status', 'expires_at')
    list_filter = ('status', 'role')


@admin.register(SupportAccessRequest)
class SupportAccessRequestAdmin(admin.ModelAdmin):
    list_display = ('super_master', 'workspace', 'scope', 'status', 'expires_at')
    list_filter = ('status', 'scope')
