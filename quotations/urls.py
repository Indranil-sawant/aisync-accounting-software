from django.urls import path
from . import views

app_name = 'quotations'

urlpatterns = [
    path('', views.quotation_list, name='list'),
    path('new/', views.quotation_create, name='create'),
    path('<int:pk>/', views.quotation_detail, name='detail'),
    path('<int:pk>/edit/', views.quotation_edit, name='edit'),
    path('<int:pk>/status/', views.quotation_set_status, name='set_status'),
    path('<int:pk>/convert/', views.quotation_convert, name='convert'),
    path('<int:pk>/delete/', views.quotation_delete, name='delete'),
    path('<int:pk>/preview/', views.quotation_preview, name='preview'),
    path('<int:pk>/pdf/', views.quotation_pdf, name='pdf'),
]
