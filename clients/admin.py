from django.contrib import admin
from clients.models import Client


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ('name', 'company_name', 'email', 'phone', 'gstin', 'is_archived')
    list_filter = ('is_archived',)
    search_fields = ('name', 'company_name', 'email', 'gstin')
