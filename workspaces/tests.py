from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from accounts.models import EmailVerificationToken, get_user_profile
from accounts.totp import generate_totp_secret, _totp_at
from clients.models import Client
from core.models import ActivityLog
from invoicing.models import Invoice, InvoiceItem
from payments.models import Payment
from workspaces.models import SupportAccessRequest, Workspace, WorkspaceInvitation, WorkspaceMembership
from workspaces.testing import setup_user_workspace

User = get_user_model()


class MultiTenantAuthAndSecurityTests(TestCase):
    def test_registration_admin_approval_and_duplicate_email(self):
        resp = self.client.post(
            reverse('accounts:register'),
            {
                'full_name': 'Priya Sharma',
                'email': 'Priya@Studio.IN',
                'workspace_name': 'Priya Web Studio',
                'password': 'StrongPassword123!',
                'confirm_password': 'StrongPassword123!',
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Account Pending Approval')
        user = User.objects.get(email='priya@studio.in')
        self.assertFalse(user.is_active)
        ws = Workspace.objects.get(created_by=user)
        self.assertEqual(ws.status, Workspace.STATUS_PENDING)

        # Unapproved user cannot log in yet
        pending_login = self.client.post(
            reverse('accounts:login'),
            {'email': 'priya@studio.in', 'password': 'StrongPassword123!'},
        )
        self.assertEqual(pending_login.status_code, 200)
        self.assertContains(pending_login, 'pending administrator approval')

        # Duplicate case-insensitive email rejected
        dup = self.client.post(
            reverse('accounts:register'),
            {
                'full_name': 'Other',
                'email': 'PRIYA@studio.in',
                'workspace_name': 'Dup Studio',
                'password': 'StrongPassword123!',
                'confirm_password': 'StrongPassword123!',
            },
        )
        self.assertEqual(dup.status_code, 200)
        self.assertFormError(dup.context['form'], 'email', 'An account with this email address already exists.')

        # Platform Super Master approves & activates account + workspace
        sm = User.objects.create_superuser(username='sm_ap@t.com', email='sm_ap@t.com', password='Password123!')
        p = get_user_profile(sm)
        p.email_verified = True
        p.is_platform_super_master = True
        p.save()
        self.client.login(username='sm_ap@t.com', password='Password123!')

        approve_resp = self.client.post(reverse('platform:workspace_approve', args=[ws.pk]))
        self.assertEqual(approve_resp.status_code, 302)
        user.refresh_from_db()
        ws.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertTrue(get_user_profile(user).email_verified)
        self.assertEqual(ws.status, Workspace.STATUS_ACTIVE)
        self.client.logout()

        # Approved user can now sign in
        ok_login = self.client.post(
            reverse('accounts:login'),
            {'email': 'priya@studio.in', 'password': 'StrongPassword123!'},
        )
        self.assertEqual(ok_login.status_code, 302)

    def test_login_throttling_and_generic_error(self):
        User.objects.create_user(username='a@b.com', email='a@b.com', password='ValidPassword123!')
        for _ in range(5):
            r = self.client.post(reverse('accounts:login'), {'email': 'A@B.COM', 'password': 'wrong'})
            self.assertContains(r, 'Invalid email or password.')
        locked = self.client.post(reverse('accounts:login'), {'email': 'a@b.com', 'password': 'ValidPassword123!'})
        self.assertContains(locked, 'Too many failed login attempts')

    def test_totp_2fa_login_flow(self):
        user = User.objects.create_user(username='2fa@b.com', email='2fa@b.com', password='ValidPassword123!')
        setup_user_workspace(user, '2FA Studio')
        profile = get_user_profile(user)
        profile.totp_secret = generate_totp_secret()
        profile.totp_enabled = True
        profile.save()

        r1 = self.client.post(reverse('accounts:login'), {'email': '2fa@b.com', 'password': 'ValidPassword123!'})
        self.assertRedirects(r1, reverse('accounts:verify_2fa'))

        import time
        code = _totp_at(profile.totp_secret, int(time.time() // 30))
        r2 = self.client.post(reverse('accounts:verify_2fa'), {'code': code})
        self.assertEqual(r2.status_code, 302)

    def test_cross_workspace_idor_isolation_and_fk_protection(self):
        user_a = User.objects.create_user(username='a@t.com', email='a@t.com', password='Password123!')
        ws_a, _ = setup_user_workspace(user_a, 'Workspace A')
        client_a = Client.objects.create(workspace=ws_a, name='Client A')
        inv_a = Invoice.objects.create(workspace=ws_a, invoice_number='INV-A-001', client=client_a, status=Invoice.STATUS_SENT)
        InvoiceItem.objects.create(invoice=inv_a, description='Work A', quantity=1, unit_price=Decimal('1000.00'))
        inv_a.recalculate_totals(save=True)
        pmt_a = Payment.objects.create(workspace=ws_a, invoice=inv_a, amount=Decimal('500.00'), screenshot_path='1/payment-screenshots/2026/12/x.png')

        user_b = User.objects.create_user(username='b@t.com', email='b@t.com', password='Password123!')
        ws_b, _ = setup_user_workspace(user_b, 'Workspace B')
        self.client.login(username='b@t.com', password='Password123!')

        # User B cannot access Workspace A's client, invoice, PDF, or payment screenshot
        self.assertEqual(self.client.get(reverse('clients:detail', args=[client_a.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('invoicing:detail', args=[inv_a.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('invoicing:pdf', args=[inv_a.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('payments:screenshot', args=[pmt_a.pk])).status_code, 404)
        self.assertEqual(self.client.get(f'/w/{ws_a.slug}/dashboard/').status_code, 403)

        # User B cannot create an invoice referencing Workspace A's client FK
        fk_resp = self.client.post(
            reverse('invoicing:create'),
            {
                'client': client_a.pk,
                'issue_date': '2026-12-25',
                'tax_mode': 'none',
                'supply_type': 'intra_state',
                'discount_type': 'flat',
                'discount_value': '0',
                'additional_charges': '0',
                'additional_charges_label': 'Extra',
                'item_description': ['Hack'],
                'item_billing_mode': ['fixed'],
                'item_quantity': ['1'],
                'item_unit': ['Unit'],
                'item_unit_price': ['100'],
                'item_hours': ['0'],
                'item_hourly_rate': ['0'],
                'item_resource_charges': ['0'],
                'item_discount_amount': ['0'],
                'item_gst_rate': ['0'],
            },
        )
        self.assertEqual(fk_resp.status_code, 200)
        self.assertEqual(Invoice.objects.filter(workspace=ws_b).count(), 0)

    def test_role_boundaries_and_last_master_admin_protection(self):
        master = User.objects.create_user(username='m@t.com', email='m@t.com', password='Password123!')
        ws, m_ship = setup_user_workspace(master, 'Team Studio', role=WorkspaceMembership.ROLE_MASTER_ADMIN)
        viewer = User.objects.create_user(username='v@t.com', email='v@t.com', password='Password123!')
        WorkspaceMembership.objects.create(user=viewer, workspace=ws, role=WorkspaceMembership.ROLE_VIEWER, status=WorkspaceMembership.STATUS_ACTIVE)

        # Viewer cannot create invoices or invite members
        self.client.login(username='v@t.com', password='Password123!')
        self.assertEqual(self.client.get(reverse('invoicing:create')).status_code, 403)
        self.assertEqual(self.client.get(reverse('ws:members', args=[ws.slug])).status_code, 403)

        # Master Admin cannot be demoted if they are the last active Master Admin
        self.client.login(username='m@t.com', password='Password123!')
        self.client.post(reverse('ws:update_member_role', args=[ws.slug, m_ship.pk]), {'role': 'viewer'})
        m_ship.refresh_from_db()
        self.assertEqual(m_ship.role, WorkspaceMembership.ROLE_MASTER_ADMIN)

    def test_invitation_accept_and_replay_prevention(self):
        master = User.objects.create_user(username='m2@t.com', email='m2@t.com', password='Password123!')
        ws, _ = setup_user_workspace(master, 'Invite Studio')
        self.client.login(username='m2@t.com', password='Password123!')

        self.client.post(reverse('ws:invite_member', args=[ws.slug]), {'email': 'newdev@t.com', 'role': 'member'})
        self.assertEqual(len(mail.outbox), 1)
        token = mail.outbox[0].body.split('/workspaces/invitations/accept/')[1].split('/')[0]

        self.client.logout()
        acc = self.client.post(
            reverse('workspaces:accept_invitation', args=[token]),
            {'full_name': 'New Dev', 'password': 'StrongPassword123!', 'confirm_password': 'StrongPassword123!'},
        )
        self.assertEqual(acc.status_code, 302)
        new_user = User.objects.get(email='newdev@t.com')
        self.assertTrue(WorkspaceMembership.objects.filter(user=new_user, workspace=ws, role='member', status='active').exists())

        # Replay fails
        replay = self.client.get(reverse('workspaces:accept_invitation', args=[token]))
        self.assertEqual(replay.status_code, 400)

    def test_platform_super_master_dashboard_and_support_access(self):
        owner = User.objects.create_user(username='owner@t.com', email='owner@t.com', password='Password123!')
        ws, _ = setup_user_workspace(owner, 'Customer Co')

        # Regular user denied
        self.client.login(username='owner@t.com', password='Password123!')
        self.assertEqual(self.client.get(reverse('platform:dashboard')).status_code, 403)

        # Super Master allowed
        sm = User.objects.create_superuser(username='sm@platform.com', email='sm@platform.com', password='Password123!')
        p = get_user_profile(sm)
        p.email_verified = True
        p.is_platform_super_master = True
        p.save()

        self.client.login(username='sm@platform.com', password='Password123!')
        self.assertEqual(self.client.get(reverse('platform:dashboard')).status_code, 200)
        # No direct access to customer records without SupportAccessRequest
        self.assertEqual(self.client.get(f'/w/{ws.slug}/dashboard/').status_code, 403)

        # Request audited support access
        self.client.post(
            reverse('platform:support_access', args=[ws.pk]),
            {'reason': 'Investigating PDF export issue', 'scope': 'read_only', 'hours': '2'},
        )
        self.assertEqual(self.client.get(f'/w/{ws.slug}/dashboard/').status_code, 200)
        self.assertTrue(ActivityLog.objects.filter(action='support_access_granted', workspace=ws).exists())
