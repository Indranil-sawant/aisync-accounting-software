from django.urls import path
from . import views

app_name = 'payments'

urlpatterns = [
    path('', views.payment_list, name='list'),
    path('new/', views.payment_create, name='create'),
    path('<int:pk>/delete/', views.payment_delete, name='delete'),
    path('<int:pk>/screenshot/', views.payment_screenshot, name='screenshot'),
    path('<int:pk>/screenshot/replace/', views.payment_screenshot_replace, name='screenshot_replace'),
    path('<int:pk>/screenshot/delete/', views.payment_screenshot_delete, name='screenshot_delete'),
]
