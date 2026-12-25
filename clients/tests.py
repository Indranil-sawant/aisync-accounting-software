from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from clients.models import Client
from workspaces.testing import setup_user_workspace

User = get_user_model()


class ClientManagementTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='tester', password='Password123!')
        self.ws, _ = setup_user_workspace(self.user)
        self.client.login(username='tester', password='Password123!')

    def test_create_search_edit_and_archive_client(self):
        resp = self.client.post(
            reverse('clients:create'),
            {
                'name': 'Rohan Sharma',
                'company_name': 'Acme Tech Pvt Ltd',
                'email': 'rohan@acmetech.in',
                'phone': '+91 9820011223',
                'state': 'Maharashtra',
                'state_code': '27',
                'country': 'India',
                'gstin': '27AABCU9603R1ZM',
            },
        )
        self.assertEqual(resp.status_code, 302)
        c = Client.objects.get(name='Rohan Sharma')
        self.assertEqual(c.gstin, '27AABCU9603R1ZM')

        # Search
        list_resp = self.client.get(reverse('clients:list'), {'q': 'Acme'})
        self.assertContains(list_resp, 'Acme Tech Pvt Ltd')

        # Archive
        arch_resp = self.client.post(reverse('clients:toggle_archive', args=[c.pk]))
        self.assertEqual(arch_resp.status_code, 302)
        c.refresh_from_db()
        self.assertTrue(c.is_archived)
