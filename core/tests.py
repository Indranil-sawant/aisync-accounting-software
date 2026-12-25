import io
from decimal import Decimal
from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from core.models import ActivityLog, BusinessProfile
from core.templatetags.currency_tags import format_indian_number, inr_filter
from workspaces.testing import setup_user_workspace

User = get_user_model()


class CurrencyFormatTests(TestCase):
    def test_indian_numbering_formatting(self):
        self.assertEqual(format_indian_number(Decimal('500')), '500.00')
        self.assertEqual(format_indian_number(Decimal('1500')), '1,500.00')
        self.assertEqual(format_indian_number(Decimal('123456.78')), '1,23,456.78')
        self.assertEqual(format_indian_number(Decimal('10000000')), '1,00,00,000.00')
        self.assertEqual(inr_filter(Decimal('25000')), '₹25,000.00')


class BusinessSettingsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='freelancer', password='StrongPassword123!')
        self.ws, _ = setup_user_workspace(self.user)

    def test_settings_requires_login(self):
        response = self.client.get(reverse('core:business_settings'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)

    def test_update_business_settings_and_logo(self):
        self.client.login(username='freelancer', password='StrongPassword123!')
        img_io = io.BytesIO()
        Image.new('RGB', (100, 100), color='navy').save(img_io, format='PNG')
        logo_file = SimpleUploadedFile('logo.png', img_io.getvalue(), content_type='image/png')

        response = self.client.post(
            reverse('core:business_settings'),
            data={
                'business_name': 'Indranil Dev Studio',
                'owner_name': 'Indranil Sawant',
                'brand_color': '#1d4ed8',
                'email': 'hello@aisync.dev',
                'gstin': '27ABCDE1234F1Z5',
                'pan': 'ABCDE1234F',
                'upi_id': 'indranil@okicici',
                'country': 'India',
                'invoice_prefix': 'INV',
                'quotation_prefix': 'QTN',
                'default_gst_rate': '18.00',
                'logo': logo_file,
            },
        )
        self.assertEqual(response.status_code, 302)
        profile = BusinessProfile.get_for_workspace(self.ws)
        self.assertEqual(profile.business_name, 'Indranil Dev Studio')
        self.assertEqual(profile.gstin, '27ABCDE1234F1Z5')
        self.assertTrue(bool(profile.logo) or bool(profile.logo_path))
        self.assertTrue(ActivityLog.objects.filter(entity_type='BusinessProfile').exists())

    def test_reject_invalid_logo_extension(self):
        self.client.login(username='freelancer', password='StrongPassword123!')
        bad_file = SimpleUploadedFile('script.exe', b'not-an-image', content_type='application/octet-stream')
        response = self.client.post(
            reverse('core:business_settings'),
            data={
                'business_name': 'Indranil Dev Studio',
                'brand_color': '#0f172a',
                'country': 'India',
                'invoice_prefix': 'INV',
                'quotation_prefix': 'QTN',
                'default_gst_rate': '18.00',
                'logo': bad_file,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors.get('logo'))
