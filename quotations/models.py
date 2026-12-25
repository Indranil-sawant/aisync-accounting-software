from decimal import Decimal
from django.db import models
from django.utils import timezone
from core.models import BusinessProfile, TimeStampedModel
from invoicing.calculations import ZERO, calculate_document_totals
from invoicing.models import Invoice


class Quotation(TimeStampedModel):
    """Project quotation / proposal that can be converted into an Invoice."""

    STATUS_DRAFT = 'draft'
    STATUS_SENT = 'sent'
    STATUS_ACCEPTED = 'accepted'
    STATUS_REJECTED = 'rejected'
    STATUS_EXPIRED = 'expired'
    STATUS_CONVERTED = 'converted'

    STATUS_CHOICES = [
        (STATUS_DRAFT, 'Draft'),
        (STATUS_SENT, 'Sent'),
        (STATUS_ACCEPTED, 'Accepted'),
        (STATUS_REJECTED, 'Rejected'),
        (STATUS_EXPIRED, 'Expired'),
        (STATUS_CONVERTED, 'Converted to Invoice'),
    ]

    workspace = models.ForeignKey(
        'workspaces.Workspace',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='quotations',
    )
    quotation_number = models.CharField(max_length=40, db_index=True)
    client = models.ForeignKey('clients.Client', on_delete=models.PROTECT, related_name='quotations')
    project = models.ForeignKey('projects.Project', on_delete=models.SET_NULL, null=True, blank=True, related_name='quotations')

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT, db_index=True)
    issue_date = models.DateField(default=timezone.localdate)
    valid_until = models.DateField(null=True, blank=True)

    title = models.CharField(max_length=200, blank=True, help_text='Proposal title / summary')
    project_scope = models.TextField(blank=True)
    deliverables = models.TextField(blank=True)
    payment_milestones = models.TextField(blank=True)
    terms_and_conditions = models.TextField(blank=True)

    # Tax & Discount Configuration
    tax_mode = models.CharField(max_length=20, choices=Invoice.TAX_MODE_CHOICES, default=Invoice.TAX_NONE)
    supply_type = models.CharField(max_length=20, choices=Invoice.SUPPLY_TYPE_CHOICES, default=Invoice.SUPPLY_INTRA)
    discount_type = models.CharField(max_length=10, choices=Invoice.DISCOUNT_TYPE_CHOICES, default=Invoice.DISCOUNT_FLAT)
    discount_value = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    additional_charges = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)

    # Computed Totals
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    discount_total = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    taxable_amount = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    cgst_total = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    sgst_total = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    igst_total = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    tax_total = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    grand_total = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)

    business_snapshot = models.JSONField(default=dict, blank=True)
    client_snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-issue_date', '-id']
        constraints = [
            models.UniqueConstraint(fields=['workspace', 'quotation_number'], name='unique_quotation_number_per_workspace'),
        ]

    def __str__(self):
        return f'{self.quotation_number} - {self.client.display_name}'

    def capture_snapshots(self):
        profile = BusinessProfile.get_for_workspace(self.workspace)
        self.business_snapshot = {
            'business_name': profile.business_name,
            'tagline': profile.tagline,
            'owner_name': profile.owner_name,
            'email': profile.email,
            'phone': profile.phone,
            'website': profile.website,
            'full_address': profile.full_address,
            'gstin': profile.gstin,
            'pan': profile.pan,
            'brand_color': profile.brand_color,
            'logo_url': profile.logo.url if profile.logo else '',
        }
        self.client_snapshot = {
            'name': self.client.name,
            'company_name': self.client.company_name,
            'display_name': self.client.display_name,
            'email': self.client.email,
            'phone': self.client.phone,
            'full_address': self.client.full_address,
            'gstin': self.client.gstin,
        }

    def recalculate_totals(self, save=True):
        items = list(self.items.all().order_by('sort_order', 'id'))
        raw_items = [
            {
                'billing_mode': item.billing_mode,
                'quantity': item.quantity,
                'unit_price': item.unit_price,
                'hours': item.hours,
                'hourly_rate': item.hourly_rate,
                'resource_charges': item.resource_charges,
                'discount_amount': item.discount_amount,
                'gst_rate': item.gst_rate,
            }
            for item in items
        ]
        totals = calculate_document_totals(
            raw_items=raw_items,
            tax_mode=self.tax_mode,
            supply_type=self.supply_type,
            discount_type=self.discount_type,
            discount_value=self.discount_value,
            additional_charges=self.additional_charges,
        )
        for item, lc in zip(items, totals.lines):
            item.base_amount = lc.base_amount
            item.taxable_amount = lc.taxable_amount
            item.cgst_amount = lc.cgst_amount
            item.sgst_amount = lc.sgst_amount
            item.igst_amount = lc.igst_amount
            item.tax_amount = lc.tax_amount
            item.line_total = lc.line_total
            if save:
                item.save(update_fields=[
                    'base_amount', 'taxable_amount', 'cgst_amount',
                    'sgst_amount', 'igst_amount', 'tax_amount', 'line_total',
                ])

        self.subtotal = totals.subtotal
        self.discount_total = totals.discount_total
        self.taxable_amount = totals.taxable_amount
        self.cgst_total = totals.cgst_total
        self.sgst_total = totals.sgst_total
        self.igst_total = totals.igst_total
        self.tax_total = totals.tax_total
        self.grand_total = totals.grand_total
        if save:
            self.save(update_fields=[
                'subtotal', 'discount_total', 'taxable_amount',
                'cgst_total', 'sgst_total', 'igst_total', 'tax_total',
                'grand_total', 'updated_at',
            ])


class QuotationItem(models.Model):
    """Line item belonging to a Quotation."""

    quotation = models.ForeignKey(Quotation, on_delete=models.CASCADE, related_name='items')
    service = models.ForeignKey('services.ServiceItem', on_delete=models.SET_NULL, null=True, blank=True)
    description = models.TextField()
    sac_code = models.CharField(max_length=20, blank=True)

    billing_mode = models.CharField(max_length=15, choices=[('fixed', 'Fixed / Unit'), ('hourly', 'Hourly')], default='fixed')
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('1.00'))
    unit = models.CharField(max_length=30, default='Unit')
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    hours = models.DecimalField(max_digits=10, decimal_places=2, default=ZERO)
    hourly_rate = models.DecimalField(max_digits=10, decimal_places=2, default=ZERO)
    resource_charges = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=ZERO)

    base_amount = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    taxable_amount = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    cgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    sgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    igst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    line_total = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)

    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self):
        return f'{self.quotation.quotation_number} - {self.description[:40]}'
