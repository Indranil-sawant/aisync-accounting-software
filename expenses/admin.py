from django.contrib import admin
from expenses.models import ResourceExpense


@admin.register(ResourceExpense)
class ResourceExpenseAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'project', 'amount', 'expense_date', 'is_billable')
    list_filter = ('category', 'is_billable')
    search_fields = ('title', 'vendor', 'project__name')
