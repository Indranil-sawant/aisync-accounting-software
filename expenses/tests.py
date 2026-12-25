from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from clients.models import Client
from expenses.models import ResourceExpense
from projects.models import Project
from workspaces.testing import setup_user_workspace

User = get_user_model()


class ExpenseTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='dev', password='Password123!')
        self.ws, _ = setup_user_workspace(self.user)
        self.client.login(username='dev', password='Password123!')
        self.customer = Client.objects.create(workspace=self.ws, name='Neha Gupta')
        self.project = Project.objects.create(workspace=self.ws, client=self.customer, name='SaaS App', quoted_price=Decimal('50000.00'))

    def test_log_project_expense(self):
        resp = self.client.post(
            reverse('expenses:create'),
            {
                'project': self.project.pk,
                'category': 'hosting',
                'title': 'AWS EC2',
                'vendor': 'AWS',
                'amount': '2500.00',
                'expense_date': '2026-12-23',
                'is_billable': 'on',
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(ResourceExpense.objects.count(), 1)
        self.assertEqual(self.project.total_expenses, Decimal('2500.00'))
