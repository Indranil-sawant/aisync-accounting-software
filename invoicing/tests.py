from datetime import date
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from clients.models import Client
from invoicing.calculations import calculate_document_totals
from invoicing.models import Invoice, InvoiceItem, InvoiceSequence
from workspaces.testing import setup_user_workspace

User = get_user_model()


class FinancialCalculationTests(TestCase):
    def test_no_tax_mixed_billing_and_resource_charges(self):
        totals = calculate_document_totals(
            raw_items=[
                {
                    'billing_mode': 'fixed',
                    'quantity': Decimal('1'),
                    'unit_price': Decimal('25000.00'),
                    'resource_charges': Decimal('2000.00'),
                    'discount_amount': Decimal('1000.00'),
                    'gst_rate': Decimal('18.00'),
                },
                {
                    'billing_mode': 'hourly',
                    'hours': Decimal('10'),
                    'hourly_rate': Decimal('1500.00'),
                    'resource_charges': Decimal('0.00'),
                    'discount_amount': Decimal('0.00'),
                    'gst_rate': Decimal('18.00'),
                },
            ],
            tax_mode='none',
            supply_type='intra_state',
            discount_type='flat',
            discount_value=Decimal('500.00'),
            additional_charges=Decimal('1000.00'),
        )
        # Item 1 base: 25000+2000 = 27000, net: 26000
        # Item 2 base: 15000, net: 15000
        # Subtotal: 42000, item disc: 1000, inv disc: 500 -> taxable: 40500, tax: 0, extra: 1000 -> grand: 41500
        self.assertEqual(totals.subtotal, Decimal('42000.00'))
        self.assertEqual(totals.discount_total, Decimal('1500.00'))
        self.assertEqual(totals.taxable_amount, Decimal('40500.00'))
        self.assertEqual(totals.tax_total, Decimal('0.00'))
        self.assertEqual(totals.grand_total, Decimal('41500.00'))

    def test_gst_exclusive_intra_state_odd_penny_split(self):
        # 101.00 * 5% = 5.05 -> CGST 2.53, SGST 2.52 (total 5.05, zero penny drift)
        totals = calculate_document_totals(
            raw_items=[
                {
                    'billing_mode': 'fixed',
                    'quantity': Decimal('1'),
                    'unit_price': Decimal('101.00'),
                    'gst_rate': Decimal('5.00'),
                }
            ],
            tax_mode='exclusive',
            supply_type='intra_state',
        )
        self.assertEqual(totals.taxable_amount, Decimal('101.00'))
        self.assertEqual(totals.tax_total, Decimal('5.05'))
        self.assertEqual(totals.cgst_total, Decimal('2.53'))
        self.assertEqual(totals.sgst_total, Decimal('2.52'))
        self.assertEqual(totals.cgst_total + totals.sgst_total, totals.tax_total)
        self.assertEqual(totals.grand_total, Decimal('106.05'))

    def test_gst_exclusive_inter_state_igst(self):
        totals = calculate_document_totals(
            raw_items=[
                {
                    'billing_mode': 'fixed',
                    'quantity': Decimal('1'),
                    'unit_price': Decimal('10000.00'),
                    'gst_rate': Decimal('18.00'),
                }
            ],
            tax_mode='exclusive',
            supply_type='inter_state',
        )
        self.assertEqual(totals.cgst_total, Decimal('0.00'))
        self.assertEqual(totals.sgst_total, Decimal('0.00'))
        self.assertEqual(totals.igst_total, Decimal('1800.00'))
        self.assertEqual(totals.grand_total, Decimal('11800.00'))

    def test_gst_inclusive_extraction_reconciles(self):
        totals = calculate_document_totals(
            raw_items=[
                {
                    'billing_mode': 'fixed',
                    'quantity': Decimal('1'),
                    'unit_price': Decimal('11800.00'),
                    'gst_rate': Decimal('18.00'),
                },
                {
                    'billing_mode': 'fixed',
                    'quantity': Decimal('1'),
                    'unit_price': Decimal('1050.00'),
                    'gst_rate': Decimal('5.00'),
                },
            ],
            tax_mode='inclusive',
            supply_type='intra_state',
        )
        self.assertEqual(totals.taxable_amount, Decimal('11000.00'))
        self.assertEqual(totals.tax_total, Decimal('1850.00'))
        self.assertEqual(totals.grand_total, Decimal('12850.00'))
        self.assertEqual(totals.taxable_amount + totals.tax_total, totals.grand_total)

    def test_invoice_level_percent_discount_reconciles_with_gst(self):
        totals = calculate_document_totals(
            raw_items=[
                {
                    'billing_mode': 'fixed',
                    'quantity': Decimal('1'),
                    'unit_price': Decimal('10000.00'),
                    'gst_rate': Decimal('18.00'),
                }
            ],
            tax_mode='exclusive',
            supply_type='inter_state',
            discount_type='percent',
            discount_value=Decimal('10.00'),
        )
        self.assertEqual(totals.discount_total, Decimal('1000.00'))
        self.assertEqual(totals.taxable_amount, Decimal('9000.00'))
        self.assertEqual(totals.igst_total, Decimal('1620.00'))
        self.assertEqual(totals.grand_total, Decimal('10620.00'))


class InvoiceWorkflowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='dev', password='Password123!')
        self.ws, _ = setup_user_workspace(self.user)
        self.client.login(username='dev', password='Password123!')
        self.customer = Client.objects.create(workspace=self.ws, name='Ananya Verma', company_name='Verma Labs', state_code='27')

    def test_sequence_numbering_by_financial_year(self):
        n1 = InvoiceSequence.next_number('INV', 'INV', ref_date=date(2026, 5, 1))
        n2 = InvoiceSequence.next_number('INV', 'INV', ref_date=date(2026, 6, 1))
        self.assertEqual(n1, 'INV-2026-27-0001')
        self.assertEqual(n2, 'INV-2026-27-0002')

    def test_smart_invoice_builder_create_issue_lock_and_duplicate(self):
        resp = self.client.post(
            reverse('invoicing:create'),
            {
                'client': self.customer.pk,
                'issue_date': '2026-12-23',
                'due_date': '2027-01-07',
                'tax_mode': 'exclusive',
                'supply_type': 'intra_state',
                'discount_type': 'flat',
                'discount_value': '0.00',
                'additional_charges': '0.00',
                'additional_charges_label': 'Additional Charges',
                'submit_action': 'issue',
                'item_service': [''],
                'item_description': ['Custom Web App'],
                'item_sac_code': ['998314'],
                'item_billing_mode': ['fixed'],
                'item_quantity': ['1'],
                'item_unit': ['Project'],
                'item_unit_price': ['50000.00'],
                'item_hours': ['0'],
                'item_hourly_rate': ['0'],
                'item_resource_charges': ['0'],
                'item_discount_amount': ['0'],
                'item_gst_rate': ['18.00'],
            },
        )
        self.assertEqual(resp.status_code, 302)
        inv = Invoice.objects.get()
        self.assertEqual(inv.status, Invoice.STATUS_SENT)
        self.assertEqual(inv.grand_total, Decimal('59000.00'))
        self.assertEqual(inv.cgst_total, Decimal('4500.00'))
        self.assertEqual(inv.sgst_total, Decimal('4500.00'))
        self.assertFalse(inv.is_locked)

        # Issued invoice has Edit button on detail page and can be edited
        detail_resp = self.client.get(reverse('invoicing:detail', args=[inv.pk]))
        self.assertContains(detail_resp, reverse('invoicing:edit', args=[inv.pk]))
        self.assertEqual(self.client.get(reverse('invoicing:edit', args=[inv.pk])).status_code, 200)

        # Duplicate creates a new draft
        dup_resp = self.client.post(reverse('invoicing:duplicate', args=[inv.pk]))
        self.assertEqual(dup_resp.status_code, 302)
        self.assertEqual(Invoice.objects.count(), 2)

        # PDF generation returns valid PDF bytes
        pdf_resp = self.client.get(reverse('invoicing:pdf', args=[inv.pk]))
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp['Content-Type'], 'application/pdf')
        self.assertTrue(pdf_resp.content.startswith(b'%PDF-'))

    def test_save_and_mark_as_paid_records_full_payment(self):
        resp = self.client.post(
            reverse('invoicing:create'),
            {
                'client': self.customer.pk,
                'issue_date': '2026-12-24',
                'due_date': '2026-12-24',
                'tax_mode': 'exclusive',
                'supply_type': 'intra_state',
                'discount_type': 'flat',
                'discount_value': '0.00',
                'additional_charges': '0.00',
                'additional_charges_label': 'Additional Charges',
                'submit_action': 'paid',
                'payment_method': 'upi',
                'payment_date': '2026-12-24',
                'payment_reference': 'UTR555',
                'item_service': [''],
                'item_description': ['SEO Audit & Fixes'],
                'item_sac_code': ['998314'],
                'item_billing_mode': ['fixed'],
                'item_quantity': ['1'],
                'item_unit': ['Project'],
                'item_unit_price': ['10000.00'],
                'item_hours': ['0'],
                'item_hourly_rate': ['0'],
                'item_resource_charges': ['0'],
                'item_discount_amount': ['0'],
                'item_gst_rate': ['18.00'],
            },
        )
        self.assertEqual(resp.status_code, 302)
        inv = Invoice.objects.get()
        self.assertEqual(inv.status, Invoice.STATUS_PAID)
        self.assertEqual(inv.grand_total, Decimal('11800.00'))
        self.assertEqual(inv.amount_paid, Decimal('11800.00'))
        self.assertEqual(inv.balance_due, Decimal('0.00'))
        self.assertEqual(inv.payments.count(), 1)
        self.assertEqual(inv.payments.first().transaction_reference, 'UTR555')

    def test_save_with_partial_upfront_payment_tracks_outstanding(self):
        resp = self.client.post(
            reverse('invoicing:create'),
            {
                'client': self.customer.pk,
                'issue_date': '2026-12-24',
                'due_date': '2027-01-08',
                'tax_mode': 'exclusive',
                'supply_type': 'intra_state',
                'discount_type': 'flat',
                'discount_value': '0.00',
                'additional_charges': '0.00',
                'additional_charges_label': 'Additional Charges',
                'submit_action': 'issue',
                'initial_payment_mode': 'partial',
                'payment_amount': '4000.00',
                'payment_method': 'bank_transfer',
                'payment_date': '2026-12-24',
                'payment_reference': 'NEFT100',
                'item_service': [''],
                'item_description': ['API Development'],
                'item_sac_code': ['998314'],
                'item_billing_mode': ['fixed'],
                'item_quantity': ['1'],
                'item_unit': ['Project'],
                'item_unit_price': ['10000.00'],
                'item_hours': ['0'],
                'item_hourly_rate': ['0'],
                'item_resource_charges': ['0'],
                'item_discount_amount': ['0'],
                'item_gst_rate': ['18.00'],
            },
        )
        self.assertEqual(resp.status_code, 302)
        inv = Invoice.objects.get()
        self.assertEqual(inv.status, Invoice.STATUS_PARTIALLY_PAID)
        self.assertEqual(inv.grand_total, Decimal('11800.00'))
        self.assertEqual(inv.amount_paid, Decimal('4000.00'))
        self.assertEqual(inv.balance_due, Decimal('7800.00'))
        self.assertEqual(inv.payments.count(), 1)
