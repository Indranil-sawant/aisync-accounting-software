from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from clients.models import Client
from invoicing.models import Invoice
from quotations.models import Quotation
from workspaces.testing import setup_user_workspace

User = get_user_model()


class QuotationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='dev', password='Password123!')
        self.ws, _ = setup_user_workspace(self.user)
        self.client.login(username='dev', password='Password123!')
        self.customer = Client.objects.create(workspace=self.ws, name='Vikram Mehta', company_name='Mehta Retail')

    def test_create_and_convert_quotation_preserves_original(self):
        resp = self.client.post(
            reverse('quotations:create'),
            {
                'client': self.customer.pk,
                'title': 'E-Commerce Redesign',
                'issue_date': '2026-12-23',
                'valid_until': '2027-01-22',
                'tax_mode': 'exclusive',
                'supply_type': 'intra_state',
                'discount_type': 'flat',
                'discount_value': '0.00',
                'additional_charges': '0.00',
                'project_scope': 'Full storefront redesign',
                'deliverables': 'Responsive UI + Checkout',
                'item_service': [''],
                'item_description': ['Website Redesign'],
                'item_sac_code': ['998314'],
                'item_billing_mode': ['fixed'],
                'item_quantity': ['1'],
                'item_unit': ['Project'],
                'item_unit_price': ['30000.00'],
                'item_hours': ['0'],
                'item_hourly_rate': ['0'],
                'item_resource_charges': ['0'],
                'item_discount_amount': ['0'],
                'item_gst_rate': ['18.00'],
            },
        )
        self.assertEqual(resp.status_code, 302)
        qtn = Quotation.objects.get()
        self.assertEqual(qtn.grand_total, Decimal('35400.00'))

        conv_resp = self.client.post(reverse('quotations:convert', args=[qtn.pk]))
        self.assertEqual(conv_resp.status_code, 302)
        qtn.refresh_from_db()
        self.assertEqual(qtn.status, Quotation.STATUS_CONVERTED)
        self.assertEqual(qtn.items.count(), 1)

        inv = Invoice.objects.get(source_quotation=qtn)
        self.assertEqual(inv.grand_total, Decimal('35400.00'))
        self.assertEqual(inv.items.count(), 1)
