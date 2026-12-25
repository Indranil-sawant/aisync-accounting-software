from decimal import Decimal
from django.db import models, transaction
from django.utils import timezone
from core.models import BusinessProfile, TimeStampedModel
from invoicing.calculations import ZERO, calculate_document_totals


def get_current_financial_year(ref_date=None) -> str:
    """Return Indian financial year string, e.g. '2026-27'."""
    d = ref_date or timezone.localdate()
    if d.month >= 4:
        start_year = d.year
        end_year = (d.year + 1) % 100
    else:
        start_year = d.year - 1
        end_year = d.year % 100
    return f'{start_year}-{end_year:02d}'


class InvoiceSequence(models.Model):
    """Transaction-safe sequential numbering for invoices and quotations."""

    DOC_INVOICE = 'INV'
    DOC_QUOTATION = 'QTN'

    workspace = models.ForeignKey(
        'workspaces.Workspace',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='sequences',
    )
    doc_type = models.CharField(max_length=10, default=DOC_INVOICE)
    prefix = models.CharField(max_length=15)
    financial_year = models.CharField(max_length=10)
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ('workspace', 'doc_type', 'prefix', 'financial_year')

    def __str__(self):
        return f'{self.prefix}/{self.financial_year}/{self.last_number:04d}'

    @classmethod
    def next_number(cls, doc_type: str, prefix: str, ref_date=None, workspace=None) -> str:
        fy = get_current_financial_year(ref_date)
        with transaction.atomic():
            seq, _ = cls.objects.select_for_update().get_or_create(
                workspace=workspace,
                doc_type=doc_type,
                prefix=prefix,
                financial_year=fy,
                defaults={'last_number': 0},
            )
            seq.last_number += 1
            seq.save(update_fields=['last_number'])
            return f'{prefix}-{fy}-{seq.last_number:04d}'


class Invoice(TimeStampedModel):
    """Customer invoice with historical snapshots and backend-reconciled totals."""

    STATUS_DRAFT = 'draft'
    STATUS_SENT = 'sent'
    STATUS_PARTIALLY_PAID = 'partially_paid'
    STATUS_PAID = 'paid'
    STATUS_OVERDUE = 'overdue'
    STATUS_CANCELLED = 'cancelled'
    STATUS_VOID = 'void'

    STATUS_CHOICES = [
        (STATUS_DRAFT, 'Draft'),
        (STATUS_SENT, 'Sent / Issued'),
        (STATUS_PARTIALLY_PAID, 'Partially Paid'),
        (STATUS_PAID, 'Paid'),
        (STATUS_OVERDUE, 'Overdue'),
        (STATUS_CANCELLED, 'Cancelled'),
        (STATUS_VOID, 'Void'),
    ]

    TAX_NONE = 'none'
    TAX_EXCLUSIVE = 'exclusive'
    TAX_INCLUSIVE = 'inclusive'
    TAX_MODE_CHOICES = [
        (TAX_NONE, 'No Tax'),
        (TAX_EXCLUSIVE, 'GST Exclusive'),
        (TAX_INCLUSIVE, 'GST Inclusive'),
    ]

    SUPPLY_INTRA = 'intra_state'
    SUPPLY_INTER = 'inter_state'
    SUPPLY_TYPE_CHOICES = [
        (SUPPLY_INTRA, 'Intra-State (CGST + SGST)'),
        (SUPPLY_INTER, 'Inter-State (IGST)'),
    ]

    DISCOUNT_FLAT = 'flat'
    DISCOUNT_PERCENT = 'percent'
    DISCOUNT_TYPE_CHOICES = [
        (DISCOUNT_FLAT, 'Flat Amount (₹)'),
        (DISCOUNT_PERCENT, 'Percentage (%)'),
    ]

    workspace = models.ForeignKey(
        'workspaces.Workspace',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='invoices',
    )
    invoice_number = models.CharField(max_length=40, db_index=True)
    client = models.ForeignKey('clients.Client', on_delete=models.PROTECT, related_name='invoices')
    project = models.ForeignKey('projects.Project', on_delete=models.SET_NULL, null=True, blank=True, related_name='invoices')
    source_quotation = models.ForeignKey(
        'quotations.Quotation',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='converted_invoices',
    )

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT, db_index=True)
    issue_date = models.DateField(default=timezone.localdate, db_index=True)
    due_date = models.DateField(null=True, blank=True, db_index=True)

    # Tax & Discount Configuration
    tax_mode = models.CharField(max_length=20, choices=TAX_MODE_CHOICES, default=TAX_NONE)
    supply_type = models.CharField(max_length=20, choices=SUPPLY_TYPE_CHOICES, default=SUPPLY_INTRA)
    discount_type = models.CharField(max_length=10, choices=DISCOUNT_TYPE_CHOICES, default=DISCOUNT_FLAT)
    discount_value = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    additional_charges = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    additional_charges_label = models.CharField(max_length=100, blank=True, default='Additional Charges')

    # Backend-calculated Totals
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    discount_total = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    taxable_amount = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    cgst_total = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    sgst_total = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    igst_total = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    tax_total = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    grand_total = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    balance_due = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)

    notes = models.TextField(blank=True)
    terms_and_conditions = models.TextField(blank=True)

    # Historical Snapshots (preserves issued invoice details even if profile/client changes later)
    business_snapshot = models.JSONField(default=dict, blank=True)
    client_snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-issue_date', '-id']
        constraints = [
            models.UniqueConstraint(fields=['workspace', 'invoice_number'], name='unique_invoice_number_per_workspace'),
        ]
        indexes = [
            models.Index(fields=['workspace', 'status']),
            models.Index(fields=['status', 'due_date']),
            models.Index(fields=['client', '-issue_date']),
        ]

    def __str__(self):
        return f'{self.invoice_number} - {self.client.display_name}'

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
            'state_code': profile.state_code,
            'gstin': profile.gstin,
            'pan': profile.pan,
            'bank_name': profile.bank_name,
            'account_holder_name': profile.account_holder_name,
            'account_number': profile.account_number,
            'ifsc_code': profile.ifsc_code,
            'branch_name': profile.branch_name,
            'upi_id': profile.upi_id,
            'payment_instructions': profile.payment_instructions,
            'invoice_footer': profile.invoice_footer,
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
            'state': self.client.state,
            'state_code': self.client.state_code,
            'gstin': self.client.gstin,
            'pan': self.client.pan,
        }

    def recalculate_totals(self, save=True):
        """Recalculate all line and invoice totals from database line items."""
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
        self.balance_due = max(ZERO, self.grand_total - self.amount_paid)

        if save:
            self.save(update_fields=[
                'subtotal', 'discount_total', 'taxable_amount',
                'cgst_total', 'sgst_total', 'igst_total', 'tax_total',
                'grand_total', 'balance_due', 'updated_at',
            ])

    def sync_payment_status(self, save=True):
        """Update amount_paid, balance_due, and status from recorded payments."""
        if self.status in (self.STATUS_CANCELLED, self.STATUS_VOID):
            return
        total_paid = self.payments.aggregate(total=models.Sum('amount'))['total'] or ZERO
        self.amount_paid = total_paid
        self.balance_due = max(ZERO, self.grand_total - self.amount_paid)

        if self.amount_paid >= self.grand_total and self.grand_total > ZERO and self.payments.exists():
            self.status = self.STATUS_PAID
        elif self.amount_paid > ZERO:
            self.status = self.STATUS_PARTIALLY_PAID
        elif self.status in (self.STATUS_PAID, self.STATUS_PARTIALLY_PAID):
            self.status = self.STATUS_SENT

        if save:
            self.save(update_fields=['amount_paid', 'balance_due', 'status', 'updated_at'])

    @property
    def is_locked(self):
        """Cancelled and void invoices are locked against edits."""
        return self.status in (self.STATUS_CANCELLED, self.STATUS_VOID)

    @property
    def is_overdue(self):
        if self.status in (self.STATUS_PAID, self.STATUS_CANCELLED, self.STATUS_VOID, self.STATUS_DRAFT):
            return False
        if self.due_date and self.balance_due > ZERO:
            return timezone.localdate() > self.due_date
        return False


class InvoiceItem(models.Model):
    """Line item belonging to an Invoice."""

    BILLING_FIXED = 'fixed'
    BILLING_HOURLY = 'hourly'
    BILLING_MODE_CHOICES = [
        (BILLING_FIXED, 'Fixed / Unit'),
        (BILLING_HOURLY, 'Hourly'),
    ]

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='items')
    service = models.ForeignKey('services.ServiceItem', on_delete=models.SET_NULL, null=True, blank=True)
    description = models.TextField()
    sac_code = models.CharField(max_length=20, blank=True)

    billing_mode = models.CharField(max_length=15, choices=BILLING_MODE_CHOICES, default=BILLING_FIXED)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('1.00'))
    unit = models.CharField(max_length=30, default='Unit')
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    hours = models.DecimalField(max_digits=10, decimal_places=2, default=ZERO)
    hourly_rate = models.DecimalField(max_digits=10, decimal_places=2, default=ZERO)
    resource_charges = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2, default=ZERO)
    gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=ZERO)

    # Computed fields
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
        return f'{self.invoice.invoice_number} - {self.description[:40]}'
