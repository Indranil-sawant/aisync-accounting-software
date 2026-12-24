from django.contrib import admin
from invoicing.models import Invoice, InvoiceItem, InvoiceSequence


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 0


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ('invoice_number', 'client', 'status', 'issue_date', 'grand_total', 'balance_due')
    list_filter = ('status', 'tax_mode', 'supply_type')
    search_fields = ('invoice_number', 'client__name', 'client__company_name')
    inlines = [InvoiceItemInline]


@admin.register(InvoiceSequence)
class InvoiceSequenceAdmin(admin.ModelAdmin):
    list_display = ('doc_type', 'prefix', 'financial_year', 'last_number')
