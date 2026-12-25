from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from clients.models import Client
from projects.models import Project
from workspaces.testing import setup_user_workspace

User = get_user_model()


class ProjectTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='tester', password='Password123!')
        self.ws, _ = setup_user_workspace(self.user)
        self.client.login(username='tester', password='Password123!')
        self.customer = Client.objects.create(workspace=self.ws, name='Priya Nair', company_name='Nair Digital')

    def test_create_project(self):
        resp = self.client.post(
            reverse('projects:create'),
            {
                'client': self.customer.pk,
                'name': 'E-commerce Storefront',
                'status': 'in_progress',
                'billing_type': 'fixed',
                'quoted_price': '45000.00',
                'hourly_rate': '0.00',
            },
        )
        self.assertEqual(resp.status_code, 302)
        proj = Project.objects.get(name='E-commerce Storefront')
        self.assertEqual(proj.quoted_price, Decimal('45000.00'))
