from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from clients.models import Client
from expenses.models import ResourceExpense
from invoicing.models import Invoice
from projects.models import Project
from quotations.models import Quotation
from services.models import ServiceItem
from workspaces.testing import setup_user_workspace

User = get_user_model()


class EndToEndRoutesAndWorkflowTests(TestCase):
    """Verify every app route, template, form, PDF, and workflow end-to-end."""

    def setUp(self):
        self.user = User.objects.create_user(username='qa_user', password='StrongPassword123!')
        self.ws, _ = setup_user_workspace(self.user)

    def test_all_protected_routes_require_login(self):
        protected_urls = [
            reverse('dashboard:index'),
            reverse('core:business_settings'),
            reverse('accounts:password_change'),
            reverse('clients:list'),
            reverse('clients:create'),
            reverse('projects:list'),
            reverse('projects:create'),
            reverse('services:list'),
            reverse('services:create'),
            reverse('invoicing:list'),
            reverse('invoicing:create'),
            reverse('quotations:list'),
            reverse('quotations:create'),
            reverse('payments:list'),
            reverse('payments:create'),
            reverse('expenses:list'),
            reverse('expenses:create'),
        ]
        for url in protected_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302, f'Expected redirect for {url}')
            self.assertIn('/accounts/login/', resp.url)

    def test_complete_end_to_end_business_workflow(self):
        self.client.login(username='qa_user', password='StrongPassword123!')

        # 1. Business settings
        resp = self.client.get(reverse('core:business_settings'))
        self.assertEqual(resp.status_code, 200)

        # 2. Seed services & list/create/edit
        self.client.post(reverse('services:seed_defaults'))
        self.assertEqual(ServiceItem.objects.count(), 9)
        self.assertEqual(self.client.get(reverse('services:list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('services:create')).status_code, 200)
        svc = ServiceItem.objects.first()
        self.assertEqual(self.client.get(reverse('services:edit', args=[svc.pk])).status_code, 200)

        # 3. Client create, detail, edit, list
        self.assertEqual(self.client.get(reverse('clients:create')).status_code, 200)
        self.client.post(
            reverse('clients:create'),
            {
                'name': 'Arjun Mehta',
                'company_name': 'Mehta Ventures',
                'email': 'arjun@mehtaventures.in',
                'state': 'Maharashtra',
                'state_code': '27',
                'country': 'India',
                'gstin': '27ABCDE1234F1Z5',
            },
        )
        client_obj = Client.objects.get(name='Arjun Mehta')
        self.assertEqual(self.client.get(reverse('clients:list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('clients:detail', args=[client_obj.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('clients:edit', args=[client_obj.pk])).status_code, 200)

        # 4. Project create, detail, edit, list
        self.assertEqual(self.client.get(reverse('projects:create')).status_code, 200)
        self.client.post(
            reverse('projects:create'),
            {
                'client': client_obj.pk,
                'name': 'Portal Build',
                'status': 'in_progress',
                'billing_type': 'fixed',
                'quoted_price': '50000.00',
                'hourly_rate': '0.00',
            },
        )
        project = Project.objects.get(name='Portal Build')
        self.assertEqual(self.client.get(reverse('projects:list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('projects:detail', args=[project.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('projects:edit', args=[project.pk])).status_code, 200)

        # 5. Quotation create, edit, preview, PDF, convert
        self.assertEqual(self.client.get(reverse('quotations:create')).status_code, 200)
        self.client.post(
            reverse('quotations:create'),
            {
                'client': client_obj.pk,
                'project': project.pk,
                'title': 'Portal Proposal',
                'issue_date': '2026-12-24',
                'valid_until': '2027-01-24',
                'tax_mode': 'exclusive',
                'supply_type': 'intra_state',
                'discount_type': 'flat',
                'discount_value': '0.00',
                'additional_charges': '0.00',
                'item_service': [str(svc.pk)],
                'item_description': [svc.name],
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
        qtn = Quotation.objects.get()
        self.assertEqual(self.client.get(reverse('quotations:list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('quotations:detail', args=[qtn.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('quotations:edit', args=[qtn.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('quotations:preview', args=[qtn.pk])).status_code, 200)
        qtn_pdf = self.client.get(reverse('quotations:pdf', args=[qtn.pk]))
        self.assertEqual(qtn_pdf.status_code, 200)
        self.assertTrue(qtn_pdf.content.startswith(b'%PDF-'))

        # Convert quotation -> draft invoice
        self.client.post(reverse('quotations:convert', args=[qtn.pk]))
        inv = Invoice.objects.get(source_quotation=qtn)
        self.assertEqual(self.client.get(reverse('invoicing:list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('invoicing:detail', args=[inv.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('invoicing:edit', args=[inv.pk])).status_code, 200)
        self.client.post(reverse('invoicing:issue', args=[inv.pk]))
        self.assertEqual(self.client.get(reverse('invoicing:preview', args=[inv.pk])).status_code, 200)
        inv_pdf = self.client.get(reverse('invoicing:pdf', args=[inv.pk]))
        self.assertEqual(inv_pdf.status_code, 200)
        self.assertTrue(inv_pdf.content.startswith(b'%PDF-'))

        # 6. Payment recording & list
        self.assertEqual(self.client.get(reverse('payments:create')).status_code, 200)
        self.client.post(
            reverse('payments:create'),
            {
                'invoice': inv.pk,
                'amount': '59000.00',
                'payment_date': '2026-12-24',
                'method': 'upi',
                'transaction_reference': 'UTR999',
                'idempotency_key': 'e2e-key-1',
            },
        )
        inv.refresh_from_db()
        self.assertEqual(inv.status, Invoice.STATUS_PAID)
        self.assertEqual(self.client.get(reverse('payments:list')).status_code, 200)

        # 7. Expense create, edit, list, delete
        self.assertEqual(self.client.get(reverse('expenses:create')).status_code, 200)
        self.client.post(
            reverse('expenses:create'),
            {
                'project': project.pk,
                'category': 'hosting',
                'title': 'Cloud VPS',
                'vendor': 'DigitalOcean',
                'amount': '1500.00',
                'expense_date': '2026-12-24',
                'is_billable': 'on',
            },
        )
        exp = ResourceExpense.objects.get()
        self.assertEqual(self.client.get(reverse('expenses:list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('expenses:edit', args=[exp.pk])).status_code, 200)
        self.assertEqual(project.net_profit, Decimal('57500.00'))
        self.client.post(reverse('expenses:delete', args=[exp.pk]))
        self.assertEqual(ResourceExpense.objects.count(), 0)

        # 8. Dashboard & 404
        dash = self.client.get(reverse('dashboard:index'))
        self.assertEqual(dash.status_code, 200)
        self.assertEqual(self.client.get('/nonexistent-page-xyz/').status_code, 404)
