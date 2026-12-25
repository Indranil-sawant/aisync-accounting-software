from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from core.models import TimeStampedModel


class ResourceExpense(TimeStampedModel):
    """Internal project or business resource expense for profitability tracking."""

    CATEGORY_HOSTING = 'hosting'
    CATEGORY_DOMAINS = 'domains'
    CATEGORY_SUBSCRIPTIONS = 'subscriptions'
    CATEGORY_APIS = 'apis'
    CATEGORY_SOFTWARE = 'software'
    CATEGORY_OTHER = 'other'

    CATEGORY_CHOICES = [
        (CATEGORY_HOSTING, 'Hosting & Cloud'),
        (CATEGORY_DOMAINS, 'Domains & SSL'),
        (CATEGORY_SUBSCRIPTIONS, 'Subscriptions'),
        (CATEGORY_APIS, 'APIs & Third-Party Services'),
        (CATEGORY_SOFTWARE, 'Software & Licenses'),
        (CATEGORY_OTHER, 'Other'),
    ]

    workspace = models.ForeignKey(
        'workspaces.Workspace',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='expenses',
    )
    project = models.ForeignKey(
        'projects.Project',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='expenses',
    )
    category = models.CharField(max_length=25, choices=CATEGORY_CHOICES, default=CATEGORY_HOSTING, db_index=True)
    title = models.CharField(max_length=200)
    vendor = models.CharField(max_length=120, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    expense_date = models.DateField(default=timezone.localdate, db_index=True)
    is_billable = models.BooleanField(default=False)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-expense_date', '-id']
        indexes = [
            models.Index(fields=['project', '-expense_date']),
        ]

    def __str__(self):
        return f'{self.title} ({self.amount})'

    def clean(self):
        if self.amount is None or self.amount <= Decimal('0.00'):
            raise ValidationError({'amount': 'Expense amount must be greater than zero.'})
