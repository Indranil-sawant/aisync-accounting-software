import io
from decimal import Decimal
from unittest.mock import patch
from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from clients.models import Client
from core.storage import StorageServiceError, SupabaseStorageService
from invoicing.models import Invoice, InvoiceItem
from payments.models import Payment
from workspaces.testing import setup_user_workspace

User = get_user_model()


def _make_test_png(name='proof.png'):
    buf = io.BytesIO()
    Image.new('RGB', (60, 60), color='blue').save(buf, format='PNG')
    return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')


class PaymentTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='dev', password='Password123!')
        self.ws, _ = setup_user_workspace(self.user)
        self.client.login(username='dev', password='Password123!')
        self.customer = Client.objects.create(workspace=self.ws, name='Karan Patel')
        self.invoice = Invoice.objects.create(
            workspace=self.ws,
            invoice_number='INV-2026-27-0001',
            client=self.customer,
            status=Invoice.STATUS_SENT,
            tax_mode=Invoice.TAX_NONE,
        )
        InvoiceItem.objects.create(
            invoice=self.invoice,
            description='API Integration',
            quantity=Decimal('1'),
            unit_price=Decimal('10000.00'),
        )
        self.invoice.recalculate_totals(save=True)

    def test_partial_and_full_payments_and_duplicate_prevention(self):
        # Partial payment 4000
        self.client.post(
            reverse('payments:create'),
            {
                'invoice': self.invoice.pk,
                'amount': '4000.00',
                'payment_date': '2026-12-23',
                'method': 'upi',
                'transaction_reference': 'UTR111',
                'idempotency_key': 'idem-key-1',
            },
        )
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.amount_paid, Decimal('4000.00'))
        self.assertEqual(self.invoice.balance_due, Decimal('6000.00'))
        self.assertEqual(self.invoice.status, Invoice.STATUS_PARTIALLY_PAID)

        # Duplicate submission with same idempotency_key is ignored
        self.client.post(
            reverse('payments:create'),
            {
                'invoice': self.invoice.pk,
                'amount': '4000.00',
                'payment_date': '2026-12-23',
                'method': 'upi',
                'transaction_reference': 'UTR111',
                'idempotency_key': 'idem-key-1',
            },
        )
        self.assertEqual(Payment.objects.count(), 1)

        # Remaining payment 6000 -> Paid
        self.client.post(
            reverse('payments:create'),
            {
                'invoice': self.invoice.pk,
                'amount': '6000.00',
                'payment_date': '2026-12-24',
                'method': 'bank_transfer',
                'transaction_reference': 'NEFT222',
                'idempotency_key': 'idem-key-2',
            },
        )
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.amount_paid, Decimal('10000.00'))
        self.assertEqual(self.invoice.balance_due, Decimal('0.00'))
        self.assertEqual(self.invoice.status, Invoice.STATUS_PAID)


class PaymentScreenshotStorageTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username='owner', password='Password123!')
        self.ws, _ = setup_user_workspace(self.owner)
        self.other_user = User.objects.create_user(username='other', password='Password123!')
        self.client.login(username='owner', password='Password123!')
        self.customer = Client.objects.create(workspace=self.ws, name='Sonia Rao')
        self.invoice = Invoice.objects.create(
            workspace=self.ws,
            invoice_number='INV-2026-27-0002',
            client=self.customer,
            status=Invoice.STATUS_SENT,
            tax_mode=Invoice.TAX_NONE,
        )
        InvoiceItem.objects.create(
            invoice=self.invoice,
            description='Web App',
            quantity=Decimal('1'),
            unit_price=Decimal('15000.00'),
        )
        self.invoice.recalculate_totals(save=True)

    @patch('payments.views.storage_service.upload_image')
    def test_upload_screenshot_stores_object_path_not_signed_url(self, mock_upload):
        mock_upload.return_value = f'{self.owner.pk}/payment-screenshots/2026/12/uuid123.png'
        resp = self.client.post(
            reverse('payments:create'),
            {
                'invoice': self.invoice.pk,
                'amount': '5000.00',
                'payment_date': '2026-12-24',
                'method': 'upi',
                'idempotency_key': 'shot-key-1',
                'screenshot': _make_test_png(),
            },
        )
        self.assertEqual(resp.status_code, 302)
        pmt = Payment.objects.get()
        self.assertEqual(pmt.screenshot_path, f'{self.owner.pk}/payment-screenshots/2026/12/uuid123.png')
        self.assertEqual(pmt.uploaded_by, self.owner)

    def test_reject_invalid_and_oversized_files(self):
        bad_file = SimpleUploadedFile('malware.exe', b'MZ\x90\x00', content_type='application/octet-stream')
        resp = self.client.post(
            reverse('payments:create'),
            {
                'invoice': self.invoice.pk,
                'amount': '1000.00',
                'payment_date': '2026-12-24',
                'method': 'upi',
                'idempotency_key': 'bad-file-key',
                'screenshot': bad_file,
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context['form'].errors.get('screenshot'))
        self.assertEqual(Payment.objects.count(), 0)

        with override_settings(MAX_UPLOAD_SIZE_MB=0):
            resp_big = self.client.post(
                reverse('payments:create'),
                {
                    'invoice': self.invoice.pk,
                    'amount': '1000.00',
                    'payment_date': '2026-12-24',
                    'method': 'upi',
                    'idempotency_key': 'big-file-key',
                    'screenshot': _make_test_png(),
                },
            )
            self.assertEqual(resp_big.status_code, 200)
            self.assertTrue(resp_big.context['form'].errors.get('screenshot'))
            self.assertEqual(Payment.objects.count(), 0)

    @patch('payments.views.storage_service.upload_image', side_effect=StorageServiceError('Bucket unreachable'))
    def test_storage_failure_prevents_orphaned_payment(self, _mock_upload):
        resp = self.client.post(
            reverse('payments:create'),
            {
                'invoice': self.invoice.pk,
                'amount': '5000.00',
                'payment_date': '2026-12-24',
                'method': 'upi',
                'idempotency_key': 'fail-key-1',
                'screenshot': _make_test_png(),
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Payment.objects.count(), 0)

    @patch('payments.views.storage_service.get_signed_url', return_value='https://example.supabase.co/signed/token')
    def test_signed_url_and_authorization(self, mock_signed):
        pmt = Payment.objects.create(
            invoice=self.invoice,
            amount=Decimal('5000.00'),
            method='upi',
            uploaded_by=self.owner,
            screenshot_path=f'{self.owner.pk}/payment-screenshots/2026/12/abc.png',
        )
        # Owner gets signed URL redirect
        ok_resp = self.client.get(reverse('payments:screenshot', args=[pmt.pk]))
        self.assertEqual(ok_resp.status_code, 302)
        self.assertEqual(ok_resp.url, 'https://example.supabase.co/signed/token')
        mock_signed.assert_called_once()

        # Other user in a different workspace gets 404 (strict cross-tenant isolation)
        setup_user_workspace(self.other_user, 'Other Workspace')
        self.client.login(username='other', password='Password123!')
        denied_resp = self.client.get(reverse('payments:screenshot', args=[pmt.pk]))
        self.assertEqual(denied_resp.status_code, 404)

    @patch('payments.views.storage_service.delete_file')
    @patch('payments.views.storage_service.replace_image')
    def test_replace_and_delete_screenshot(self, mock_replace, mock_delete):
        old_path = f'{self.owner.pk}/payment-screenshots/2026/12/old.png'
        new_path = f'{self.owner.pk}/payment-screenshots/2026/12/new.png'
        mock_replace.return_value = new_path

        pmt = Payment.objects.create(
            invoice=self.invoice,
            amount=Decimal('5000.00'),
            method='upi',
            uploaded_by=self.owner,
            screenshot_path=old_path,
        )

        # Replace
        rep_resp = self.client.post(
            reverse('payments:screenshot_replace', args=[pmt.pk]),
            {'screenshot': _make_test_png('new.png')},
        )
        self.assertEqual(rep_resp.status_code, 302)
        pmt.refresh_from_db()
        self.assertEqual(pmt.screenshot_path, new_path)

        # Delete
        del_resp = self.client.post(reverse('payments:screenshot_delete', args=[pmt.pk]))
        self.assertEqual(del_resp.status_code, 302)
        pmt.refresh_from_db()
        self.assertIsNone(pmt.screenshot_path)
        mock_delete.assert_called_once_with(new_path)

    def test_delete_payment_reverts_invoice_balance_and_status(self):
        pmt = Payment.objects.create(
            workspace=self.ws,
            invoice=self.invoice,
            amount=Decimal('15000.00'),
            method='upi',
            uploaded_by=self.owner,
        )
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, Invoice.STATUS_PAID)

        del_resp = self.client.post(reverse('payments:delete', args=[pmt.pk]))
        self.assertEqual(del_resp.status_code, 302)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.amount_paid, Decimal('0.00'))
        self.assertEqual(self.invoice.balance_due, Decimal('15000.00'))
        self.assertEqual(self.invoice.status, Invoice.STATUS_SENT)

    def test_path_traversal_rejected_by_storage_service(self):
        svc = SupabaseStorageService(bucket='payment-screenshots')
        with self.assertRaises(StorageServiceError):
            svc.get_signed_url('../../etc/passwd')
