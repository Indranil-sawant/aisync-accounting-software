from django.contrib import admin
from quotations.models import Quotation, QuotationItem


class QuotationItemInline(admin.TabularInline):
    model = QuotationItem
    extra = 0


@admin.register(Quotation)
class QuotationAdmin(admin.ModelAdmin):
    list_display = ('quotation_number', 'client', 'title', 'status', 'issue_date', 'valid_until', 'grand_total')
    list_filter = ('status',)
    search_fields = ('quotation_number', 'title', 'client__name', 'client__company_name')
    inlines = [QuotationItemInline]
