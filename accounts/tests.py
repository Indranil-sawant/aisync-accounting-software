from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from workspaces.testing import setup_user_workspace

User = get_user_model()


class AuthenticationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='admin', password='OldPassword123!')
        setup_user_workspace(self.user)

    def test_dashboard_redirects_unauthenticated(self):
        response = self.client.get(reverse('dashboard:index'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('accounts:login'), response.url)

    def test_login_and_password_change(self):
        login_ok = self.client.login(username='admin', password='OldPassword123!')
        self.assertTrue(login_ok)
        dash = self.client.get(reverse('dashboard:index'))
        self.assertEqual(dash.status_code, 200)

        resp = self.client.post(
            reverse('accounts:password_change'),
            {
                'old_password': 'OldPassword123!',
                'new_password1': 'NewSecurePass456!',
                'new_password2': 'NewSecurePass456!',
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NewSecurePass456!'))
