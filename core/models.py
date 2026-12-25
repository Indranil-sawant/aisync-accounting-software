"""Shared abstract models, BusinessProfile, and ActivityLog."""
from decimal import Decimal
from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from core.validators import validate_logo_file


class TimeStampedModel(models.Model):
    """Abstract base model with created_at and updated_at timestamps."""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


gstin_validator = RegexValidator(
    regex=r'^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$',
    message='Enter a valid 15-character GSTIN (e.g. 27ABCDE1234F1Z5).',
)

pan_validator = RegexValidator(
    regex=r'^[A-Z]{5}[0-9]{4}[A-Z]{1}$',
    message='Enter a valid 10-character PAN (e.g. ABCDE1234F).',
)


class BusinessProfile(TimeStampedModel):
    """Per-workspace business branding, tax, and payment configuration."""

    workspace = models.OneToOneField(
        'workspaces.Workspace',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='business_profile',
    )
    business_name = models.CharField(max_length=150, default='AIsync Software Solutions')
    tagline = models.CharField(max_length=200, blank=True)
    owner_name = models.CharField(max_length=120, blank=True)
    logo = models.ImageField(
        upload_to='business/logos/',
        blank=True,
        null=True,
        validators=[validate_logo_file],
    )
    logo_path = models.CharField(max_length=512, blank=True, null=True)
    brand_color = models.CharField(max_length=7, default='#0f172a')

    # Contact
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    website = models.URLField(blank=True)

    # Address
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

    # Bank & UPI
    bank_name = models.CharField(max_length=120, blank=True)
    account_holder_name = models.CharField(max_length=120, blank=True)
    account_number = models.CharField(max_length=50, blank=True)
    ifsc_code = models.CharField(max_length=20, blank=True)
    branch_name = models.CharField(max_length=120, blank=True)
    upi_id = models.CharField(max_length=100, blank=True)
    payment_instructions = models.TextField(blank=True)

    # Document Defaults
    invoice_prefix = models.CharField(max_length=15, default='INV')
    quotation_prefix = models.CharField(max_length=15, default='QTN')
    default_gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('18.00'))
    invoice_footer = models.TextField(blank=True, default='Thank you for your business.')
    terms_and_conditions = models.TextField(
        blank=True,
        default='1. Payment is due within the specified due date.\n2. Please mention the invoice number in payment remarks.',
    )

    class Meta:
        verbose_name = 'Business Profile'
        verbose_name_plural = 'Business Profiles'

    def __str__(self):
        return self.business_name

    @property
    def full_address(self):
        parts = [
            self.address_line_1,
            self.address_line_2,
            ', '.join(p for p in [self.city, self.state, self.postal_code] if p),
            self.country,
        ]
        return '\n'.join(p for p in parts if p)

    @classmethod
    def get_for_workspace(cls, workspace):
        if workspace is None:
            return cls.get_solo()
        profile, _ = cls.objects.get_or_create(
            workspace=workspace,
            defaults={'business_name': workspace.name, 'email': workspace.contact_email},
        )
        return profile

    @classmethod
    def get_solo(cls):
        profile = cls.objects.filter(workspace__isnull=True).first() or cls.objects.first()
        if profile is None:
            profile = cls.objects.create(business_name='AIsync Software Solutions')
        return profile


class ActivityLog(models.Model):
    """Audit trail for key business, workspace, and platform actions."""

    workspace = models.ForeignKey(
        'workspaces.Workspace',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='activity_logs',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='activity_logs',
    )
    action = models.CharField(max_length=50)
    entity_type = models.CharField(max_length=50)
    entity_id = models.CharField(max_length=50, blank=True)
    description = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['workspace', '-created_at']),
            models.Index(fields=['entity_type', 'entity_id']),
            models.Index(fields=['-created_at']),
        ]

    def __str__(self):
        return f'{self.action} {self.entity_type} #{self.entity_id}'

    @classmethod
    def log(cls, user, action, entity_type, entity_id, description, workspace=None):
        return cls.objects.create(
            workspace=workspace,
            user=user if (user and getattr(user, 'is_authenticated', False)) else None,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id is not None else '',
            description=description,
        )
