from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone
from core.models import TimeStampedModel


class Payment(TimeStampedModel):
    """Payment recorded against an Invoice (supports full, partial, and installment payments)."""

    METHOD_UPI = 'upi'
    METHOD_BANK = 'bank_transfer'
    METHOD_CASH = 'cash'
    METHOD_CARD = 'card'
    METHOD_OTHER = 'other'

    METHOD_CHOICES = [
        (METHOD_UPI, 'UPI'),
        (METHOD_BANK, 'Bank Transfer (NEFT/IMPS/RTGS)'),
        (METHOD_CASH, 'Cash'),
        (METHOD_CARD, 'Card'),
        (METHOD_OTHER, 'Other'),
    ]

    workspace = models.ForeignKey(
        'workspaces.Workspace',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='payments',
    )
    invoice = models.ForeignKey('invoicing.Invoice', on_delete=models.PROTECT, related_name='payments')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_date = models.DateField(default=timezone.localdate, db_index=True)
    method = models.CharField(max_length=20, choices=METHOD_CHOICES, default=METHOD_UPI)
    transaction_reference = models.CharField(max_length=120, blank=True, db_index=True)
    idempotency_key = models.CharField(max_length=64, blank=True, null=True, unique=True)
    screenshot_path = models.CharField(max_length=512, blank=True, null=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='uploaded_payments',
    )
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-payment_date', '-id']
        indexes = [
            models.Index(fields=['invoice', '-payment_date']),
        ]

    def __str__(self):
        return f'Payment {self.amount} for {self.invoice.invoice_number}'

    def clean(self):
        if self.amount is None or self.amount <= Decimal('0.00'):
            raise ValidationError({'amount': 'Payment amount must be greater than zero.'})
        if self.invoice_id:
            if self.invoice.status in ('cancelled', 'void'):
                raise ValidationError('Cannot record payment for a cancelled or void invoice.')
            existing_other = self.invoice.payments.exclude(pk=self.pk).aggregate(
                total=models.Sum('amount')
            )['total'] or Decimal('0.00')
            if existing_other + self.amount > self.invoice.grand_total:
                raise ValidationError({
                    'amount': f'Payment exceeds invoice balance due ({self.invoice.grand_total - existing_other:.2f}).'
                })

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.workspace_id is None and self.invoice_id:
                self.workspace_id = self.invoice.workspace_id
            self.full_clean()
            super().save(*args, **kwargs)
            self.invoice.sync_payment_status(save=True)
