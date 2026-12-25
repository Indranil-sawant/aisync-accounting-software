from django.urls import include, path
from core import views as core_views
from dashboard import views as dashboard_views
from workspaces import views as ws_views

urlpatterns = [
    path('dashboard/', dashboard_views.index, name='workspace_dashboard'),
    path('members/', ws_views.member_list, name='members'),
    path('members/invite/', ws_views.member_invite, name='invite_member'),
    path('members/<int:membership_id>/role/', ws_views.member_update_role, name='update_member_role'),
    path('members/<int:membership_id>/status/', ws_views.member_change_status, name='change_member_status'),
    path('invitations/<uuid:invite_id>/revoke/', ws_views.invitation_revoke, name='revoke_invitation'),
    path('audit/', ws_views.workspace_audit_log, name='audit_logs'),
    path('settings/', core_views.business_settings, name='workspace_settings'),
    path('clients/', include('clients.urls')),
    path('projects/', include('projects.urls')),
    path('services/', include('services.urls')),
    path('invoices/', include('invoicing.urls')),
    path('quotations/', include('quotations.urls')),
    path('payments/', include('payments.urls')),
    path('expenses/', include('expenses.urls')),
]
