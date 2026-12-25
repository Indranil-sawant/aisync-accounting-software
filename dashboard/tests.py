from datetime import date, timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from clients.models import Client
from dashboard.reporting import resolve_date_range
from expenses.models import ResourceExpense
from invoicing.models import Invoice, InvoiceItem
from payments.models import Payment
from projects.models import Project
from workspaces.testing import setup_user_workspace

User = get_user_model()


class DashboardTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='dev@t.com', email='dev@t.com', password='Password123!')
        self.ws, _ = setup_user_workspace(self.user, 'Studio One')
        self.client.login(username='dev@t.com', password='Password123!')
        self.customer = Client.objects.create(workspace=self.ws, name='Test Client')
        self.today = timezone.localdate()

    def test_dashboard_metrics_and_project_breakdown(self):
        proj_a = Project.objects.create(workspace=self.ws, client=self.customer, name='Website Redesign', quoted_price=Decimal('30000.00'))
        proj_b = Project.objects.create(workspace=self.ws, client=self.customer, name='Maintenance', quoted_price=Decimal('10000.00'))

        # Project A: 20,000 invoiced, 5,000 paid -> 15,000 outstanding
        inv_a = Invoice.objects.create(workspace=self.ws, invoice_number='INV-A-1', client=self.customer, project=proj_a, status=Invoice.STATUS_SENT, issue_date=self.today, due_date=self.today + timedelta(days=10))
        InvoiceItem.objects.create(invoice=inv_a, description='Dev', quantity=Decimal('1'), unit_price=Decimal('20000.00'))
        inv_a.recalculate_totals(save=True)
        Payment.objects.create(workspace=self.ws, invoice=inv_a, amount=Decimal('5000.00'), method='upi', payment_date=self.today)
        ResourceExpense.objects.create(workspace=self.ws, project=proj_a, title='Hosting', amount=Decimal('1500.00'), expense_date=self.today)

        # Unassigned invoice (overdue) + draft (excluded) + cancelled (excluded)
        inv_u = Invoice.objects.create(workspace=self.ws, invoice_number='INV-U-1', client=self.customer, project=None, status=Invoice.STATUS_SENT, issue_date=self.today, due_date=self.today - timedelta(days=2))
        InvoiceItem.objects.create(invoice=inv_u, description='Consulting', quantity=Decimal('1'), unit_price=Decimal('4000.00'))
        inv_u.recalculate_totals(save=True)

        inv_draft = Invoice.objects.create(workspace=self.ws, invoice_number='INV-D-1', client=self.customer, project=proj_b, status=Invoice.STATUS_DRAFT, issue_date=self.today)
        InvoiceItem.objects.create(invoice=inv_draft, description='Draft', quantity=Decimal('1'), unit_price=Decimal('9999.00'))
        inv_draft.recalculate_totals(save=True)

        resp = self.client.get(reverse('dashboard:index'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['total_invoiced'], Decimal('24000.00'))
        self.assertEqual(resp.context['total_collected'], Decimal('5000.00'))
        self.assertEqual(resp.context['outstanding_payments'], Decimal('19000.00'))
        self.assertEqual(resp.context['overdue_count'], 1)
        self.assertEqual(resp.context['overdue_amount'], Decimal('4000.00'))
        self.assertEqual(resp.context['summary']['unassigned_invoice_count'], 1)

        rows = resp.context['project_rows']
        self.assertTrue(any(r['is_unassigned'] and r['invoiced'] == Decimal('4000.00') for r in rows))

    def test_date_filter_presets_and_indian_fy(self):
        dr_fy = resolve_date_range('this_fy', today=date(2026, 12, 25))
        self.assertEqual(dr_fy.start_date, date(2026, 4, 1))
        self.assertEqual(dr_fy.end_date, date(2027, 3, 31))

        dr_bad = resolve_date_range('custom', start_str='2026-12-31', end_str='2026-12-01', today=date(2026, 12, 25))
        self.assertTrue(bool(dr_bad.error))

    def test_dedicated_project_dashboard_and_isolation(self):
        proj = Project.objects.create(workspace=self.ws, client=self.customer, name='API Build', quoted_price=Decimal('50000.00'), start_date=date(2026, 12, 1))
        inv = Invoice.objects.create(workspace=self.ws, invoice_number='INV-P-1', client=self.customer, project=proj, status=Invoice.STATUS_SENT, issue_date=self.today)
        InvoiceItem.objects.create(invoice=inv, description='API', quantity=Decimal('1'), unit_price=Decimal('20000.00'))
        inv.recalculate_totals(save=True)
        Payment.objects.create(workspace=self.ws, invoice=inv, amount=Decimal('10000.00'), payment_date=self.today)
        ResourceExpense.objects.create(workspace=self.ws, project=proj, title='Cloud', amount=Decimal('2000.00'), expense_date=self.today)

        resp = self.client.get(reverse('projects:detail', args=[proj.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['lifetime']['invoiced'], Decimal('20000.00'))
        self.assertEqual(resp.context['lifetime']['collected'], Decimal('10000.00'))
        self.assertEqual(resp.context['lifetime']['remaining_uninvoiced'], Decimal('30000.00'))
        self.assertEqual(resp.context['lifetime']['cash_contribution'], Decimal('8000.00'))

        # Quick deadline update
        dl_resp = self.client.post(reverse('projects:update_deadline', args=[proj.pk]), {'completion_date': '2026-12-30'})
        self.assertEqual(dl_resp.status_code, 302)
        proj.refresh_from_db()
        self.assertEqual(proj.completion_date, date(2026, 12, 30))

        # Cross-workspace isolation
        other_user = User.objects.create_user(username='other@t.com', email='other@t.com', password='Password123!')
        setup_user_workspace(other_user, 'Other Studio')
        self.client.login(username='other@t.com', password='Password123!')
        self.assertEqual(self.client.get(reverse('projects:detail', args=[proj.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('projects:update_deadline', args=[proj.pk]), {'completion_date': '2026-12-31'}).status_code, 404)

    def test_assign_unassigned_invoice_and_expense_to_project(self):
        proj = Project.objects.create(workspace=self.ws, client=self.customer, name='Target Project')
        inv = Invoice.objects.create(workspace=self.ws, invoice_number='INV-UN-1', client=self.customer, project=None, status=Invoice.STATUS_SENT)
        exp = ResourceExpense.objects.create(workspace=self.ws, project=None, title='Domain', amount=Decimal('900.00'))

        self.client.post(reverse('invoicing:assign_project', args=[inv.pk]), {'project_id': proj.pk})
        self.client.post(reverse('expenses:assign_project', args=[exp.pk]), {'project_id': proj.pk})
        inv.refresh_from_db()
        exp.refresh_from_db()
        self.assertEqual(inv.project, proj)
        self.assertEqual(exp.project, proj)
