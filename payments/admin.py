from django.contrib import admin
from payments.models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('invoice', 'amount', 'payment_date', 'method', 'transaction_reference')
    list_filter = ('method', 'payment_date')
    search_fields = ('invoice__invoice_number', 'transaction_reference')
