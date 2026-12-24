from django.contrib import admin
from services.models import ServiceItem


@admin.register(ServiceItem)
class ServiceItemAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'pricing_model', 'default_price', 'default_gst_rate', 'is_active')
    list_filter = ('category', 'pricing_model', 'is_active')
    search_fields = ('name', 'description')
