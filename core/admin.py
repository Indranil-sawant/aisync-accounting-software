from django.contrib import admin
from core.models import ActivityLog, BusinessProfile


@admin.register(BusinessProfile)
class BusinessProfileAdmin(admin.ModelAdmin):
    list_display = ('business_name', 'email', 'phone', 'gstin', 'updated_at')


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'user', 'action', 'entity_type', 'entity_id', 'description')
    list_filter = ('action', 'entity_type')
    readonly_fields = ('user', 'action', 'entity_type', 'entity_id', 'description', 'created_at')
