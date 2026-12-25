from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from clients.models import Client
from invoicing.models import Invoice, InvoiceItem
from payments.models import Payment
from workspaces.testing import setup_user_workspace

User = get_user_model()


class DashboardTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='dev', password='Password123!')
        self.ws, _ = setup_user_workspace(self.user)
        self.client.login(username='dev', password='Password123!')

    def test_dashboard_metrics(self):
        c = Client.objects.create(workspace=self.ws, name='Test Client')
        inv = Invoice.objects.create(workspace=self.ws, invoice_number='INV-2026-27-0001', client=c, status=Invoice.STATUS_SENT)
        InvoiceItem.objects.create(invoice=inv, description='Dev', quantity=Decimal('1'), unit_price=Decimal('20000.00'))
        inv.recalculate_totals(save=True)
        Payment.objects.create(invoice=inv, amount=Decimal('5000.00'), method='upi')

        resp = self.client.get(reverse('dashboard:index'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['total_invoiced'], Decimal('20000.00'))
        self.assertEqual(resp.context['total_collected'], Decimal('5000.00'))
        self.assertEqual(resp.context['outstanding_payments'], Decimal('15000.00'))
