from django.contrib import admin
from projects.models import Project


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'client', 'status', 'billing_type', 'quoted_price', 'start_date')
    list_filter = ('status', 'billing_type')
    search_fields = ('name', 'client__name', 'client__company_name')
