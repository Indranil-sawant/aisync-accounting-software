from django.urls import path
from workspaces import views

app_name = 'workspaces'

urlpatterns = [
    path('post-login/', views.post_login_redirect, name='post_login_redirect'),
    path('select/', views.workspace_select, name='select'),
    path('switch/', views.workspace_switch, name='switch'),
    path('create/', views.workspace_create, name='create'),
    path('invitations/accept/<str:token>/', views.invitation_accept, name='accept_invitation'),
]
