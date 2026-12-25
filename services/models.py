from decimal import Decimal
from django.db import models
from core.models import TimeStampedModel


class ServiceItem(TimeStampedModel):
    """Reusable service catalogue item for fast quotation and invoice creation."""

    CATEGORY_CHOICES = [
        ('website_dev', 'Website Development'),
        ('website_redesign', 'Website Redesign'),
        ('ecommerce', 'E-commerce Development'),
        ('seo', 'SEO Services'),
        ('web_app', 'Web Application Development'),
        ('api_dev', 'API Development'),
        ('automation', 'Business Automation'),
        ('graphic_design', 'Graphic Design'),
        ('maintenance', 'Maintenance & Technical Support'),
        ('other', 'Other'),
    ]

    PRICING_FIXED = 'fixed'
    PRICING_HOURLY = 'hourly'
    PRICING_CHOICES = [
        (PRICING_FIXED, 'Fixed Price'),
        (PRICING_HOURLY, 'Hourly Rate'),
    ]

    workspace = models.ForeignKey(
        'workspaces.Workspace',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='services',
    )
    name = models.CharField(max_length=150, db_index=True)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES, default='website_dev')
    description = models.TextField(blank=True)
    pricing_model = models.CharField(max_length=20, choices=PRICING_CHOICES, default=PRICING_FIXED)
    default_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    default_unit = models.CharField(max_length=30, default='Project')
    default_gst_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('18.00'))
    sac_code = models.CharField(max_length=20, blank=True, default='998314', help_text='HSN/SAC code for GST invoices')
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name
