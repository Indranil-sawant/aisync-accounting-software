from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from services.models import ServiceItem
from workspaces.testing import setup_user_workspace

User = get_user_model()


class ServiceCatalogueTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='tester', password='Password123!')
        self.ws, _ = setup_user_workspace(self.user)
        self.client.login(username='tester', password='Password123!')

    def test_seed_default_services(self):
        resp = self.client.post(reverse('services:seed_defaults'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(ServiceItem.objects.count(), 9)
