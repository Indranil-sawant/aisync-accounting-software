"""
Root URL configuration for aisync_invoices.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('dashboard.urls')),
    path('accounts/', include('accounts.urls')),
    path('clients/', include('clients.urls')),
    path('projects/', include('projects.urls')),
    path('services/', include('services.urls')),
    path('invoices/', include('invoicing.urls')),
    path('quotations/', include('quotations.urls')),
    path('payments/', include('payments.urls')),
    path('expenses/', include('expenses.urls')),
    path('settings/', include('core.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler403 = 'core.views.error_403'
handler404 = 'core.views.error_404'
handler500 = 'core.views.error_500'
