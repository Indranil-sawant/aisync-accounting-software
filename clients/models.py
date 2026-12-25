from decimal import Decimal
from django.db import models
from django.db.models import Sum
from core.models import TimeStampedModel, gstin_validator, pan_validator


class Client(TimeStampedModel):
    """Reusable customer/client record scoped to a workspace."""

    workspace = models.ForeignKey(
        'workspaces.Workspace',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='clients',
    )
    name = models.CharField(max_length=150, db_index=True)
    company_name = models.CharField(max_length=150, blank=True, db_index=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)

    # Billing Address
    address_line_1 = models.CharField(max_length=200, blank=True)
    address_line_2 = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    state_code = models.CharField(max_length=10, blank=True, help_text='2-digit GST state code (e.g. 27)')
    postal_code = models.CharField(max_length=20, blank=True)
    country = models.CharField(max_length=100, default='India')

    # Tax Identifiers
    gstin = models.CharField(max_length=15, blank=True, validators=[gstin_validator])
    pan = models.CharField(max_length=10, blank=True, validators=[pan_validator])

    notes = models.TextField(blank=True)
    is_archived = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ['name']
        indexes = [
            models.Index(fields=['is_archived', 'name']),
        ]

    def __str__(self):
        if self.company_name:
            return f'{self.company_name} ({self.name})'
        return self.name

    @property
    def display_name(self):
        return self.company_name or self.name

    @property
    def full_address(self):
        parts = [
            self.address_line_1,
            self.address_line_2,
            ', '.join(p for p in [self.city, self.state, self.postal_code] if p),
            self.country,
        ]
        return '\n'.join(p for p in parts if p)

    @property
    def total_invoiced(self):
        if not hasattr(self, 'invoices'):
            return Decimal('0.00')
        agg = self.invoices.exclude(status__in=['draft', 'cancelled', 'void']).aggregate(
            total=Sum('grand_total')
        )
        return agg['total'] or Decimal('0.00')

    @property
    def total_paid(self):
        if not hasattr(self, 'invoices'):
            return Decimal('0.00')
        agg = self.invoices.exclude(status__in=['draft', 'cancelled', 'void']).aggregate(
            total=Sum('amount_paid')
        )
        return agg['total'] or Decimal('0.00')

    @property
    def outstanding_balance(self):
        if not hasattr(self, 'invoices'):
            return Decimal('0.00')
        agg = self.invoices.exclude(status__in=['draft', 'cancelled', 'void']).aggregate(
            total=Sum('balance_due')
        )
        return agg['total'] or Decimal('0.00')
