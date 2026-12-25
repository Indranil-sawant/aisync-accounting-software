import getpass
import os
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from accounts.models import get_user_profile
from accounts.security import normalize_email

User = get_user_model()


class Command(BaseCommand):
    help = 'Provision or promote the Platform Super Master user without hardcoding passwords.'

    def add_arguments(self, parser):
        parser.add_argument('--email', required=True, help='Email address for the Platform Super Master')
        parser.add_argument('--name', default='Platform Owner', help='Full name')

    def handle(self, *args, **options):
        email = normalize_email(options['email'])
        name = options['name'].strip()
        if not email:
            raise CommandError('A valid email address is required.')

        user = User.objects.filter(email__iexact=email).first()
        password = os.environ.get('PLATFORM_SUPER_MASTER_PASSWORD', '').strip()

        if not user and not password:
            password = getpass.getpass('Enter Platform Super Master password: ')
            confirm = getpass.getpass('Confirm password: ')
            if password != confirm:
                raise CommandError('Passwords do not match.')

        if password:
            validate_password(password)

        with transaction.atomic():
            if user:
                if password:
                    user.set_password(password)
                user.is_active = True
                user.is_staff = True
                user.is_superuser = True
                user.save()
            else:
                user = User.objects.create_superuser(
                    username=email,
                    email=email,
                    password=password,
                    first_name=name[:150],
                )
            profile = get_user_profile(user)
            profile.email_verified = True
            profile.is_platform_super_master = True
            profile.save(update_fields=['email_verified', 'is_platform_super_master', 'updated_at'])

        self.stdout.write(self.style.SUCCESS(f'Platform Super Master provisioned for {email}.'))
