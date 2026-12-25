from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum
from core.models import TimeStampedModel


class Project(TimeStampedModel):
    """Client project tracking status, pricing, dates, and profitability."""

    STATUS_PLANNED = 'planned'
    STATUS_IN_PROGRESS = 'in_progress'
    STATUS_ON_HOLD = 'on_hold'
    STATUS_COMPLETED = 'completed'
    STATUS_CANCELLED = 'cancelled'

    STATUS_CHOICES = [
        (STATUS_PLANNED, 'Planned'),
        (STATUS_IN_PROGRESS, 'In Progress'),
        (STATUS_ON_HOLD, 'On Hold'),
        (STATUS_COMPLETED, 'Completed'),
        (STATUS_CANCELLED, 'Cancelled'),
    ]

    BILLING_FIXED = 'fixed'
    BILLING_HOURLY = 'hourly'
    BILLING_MIXED = 'mixed'

    BILLING_CHOICES = [
        (BILLING_FIXED, 'Fixed Price'),
        (BILLING_HOURLY, 'Hourly'),
        (BILLING_MIXED, 'Mixed'),
    ]

    workspace = models.ForeignKey(
        'workspaces.Workspace',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='projects',
    )
    client = models.ForeignKey(
        'clients.Client',
        on_delete=models.PROTECT,
        related_name='projects',
    )
    name = models.CharField(max_length=200, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_IN_PROGRESS, db_index=True)
    billing_type = models.CharField(max_length=20, choices=BILLING_CHOICES, default=BILLING_FIXED)
    quoted_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    hourly_rate = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    start_date = models.DateField(null=True, blank=True)
    completion_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['client', 'status']),
        ]

    def __str__(self):
        return f'{self.name} ({self.client.display_name})'

    def clean(self):
        if self.start_date and self.completion_date and self.completion_date < self.start_date:
            raise ValidationError({'completion_date': 'Completion date cannot be before start date.'})

    @property
    def total_invoiced(self):
        if not hasattr(self, 'invoices'):
            return Decimal('0.00')
        agg = self.invoices.exclude(status__in=['draft', 'cancelled', 'void']).aggregate(
            total=Sum('grand_total')
        )
        return agg['total'] or Decimal('0.00')

    @property
    def total_expenses(self):
        if not hasattr(self, 'expenses'):
            return Decimal('0.00')
        agg = self.expenses.aggregate(total=Sum('amount'))
        return agg['total'] or Decimal('0.00')

    @property
    def net_profit(self):
        return self.total_invoiced - self.total_expenses
