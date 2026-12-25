from django.urls import path
from workspaces import views

app_name = 'platform'

urlpatterns = [
    path('dashboard/', views.platform_dashboard, name='dashboard'),
    path('workspaces/<uuid:workspace_id>/', views.platform_workspace_detail, name='workspace_detail'),
    path('workspaces/<uuid:workspace_id>/approve/', views.platform_approve_workspace, name='workspace_approve'),
    path('workspaces/<uuid:workspace_id>/update/', views.platform_workspace_update, name='workspace_update'),
    path('workspaces/<uuid:workspace_id>/support-access/', views.platform_request_support_access, name='support_access'),
]
