from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from accounts.security import normalize_email
from clients.models import Client
from core.models import ActivityLog, BusinessProfile
from expenses.models import ResourceExpense
from invoicing.models import Invoice, InvoiceSequence
from payments.models import Payment
from projects.models import Project
from quotations.models import Quotation
from services.models import ServiceItem
from workspaces.models import Workspace, WorkspaceMembership

User = get_user_model()


class Command(BaseCommand):
    help = 'Safely assign existing un-scoped records (workspace=None) to an initial Workspace.'

    def add_arguments(self, parser):
        parser.add_argument('--owner-email', required=True, help='Email of existing owner user')
        parser.add_argument('--workspace-name', default='Primary Studio', help='Workspace name')
        parser.add_argument('--dry-run', action='store_true', help='Preview counts without modifying DB')

    def handle(self, *args, **options):
        email = normalize_email(options['owner_email'])
        ws_name = options['workspace_name'].strip()
        dry_run = options['dry_run']

        owner = User.objects.filter(email__iexact=email).first()
        if not owner:
            raise CommandError(f'No user found with email "{email}".')

        models_to_backfill = [
            BusinessProfile,
            ActivityLog,
            Client,
            Project,
            ServiceItem,
            InvoiceSequence,
            Invoice,
            Quotation,
            Payment,
            ResourceExpense,
        ]

        counts = {m.__name__: m.objects.filter(workspace__isnull=True).count() for m in models_to_backfill}
        if dry_run:
            self.stdout.write(f'[DRY-RUN] Un-scoped records for "{ws_name}" (owner={email}): {counts}')
            return

        with transaction.atomic():
            ws, _ = Workspace.objects.get_or_create(
                slug=Workspace.generate_unique_slug(ws_name) if not Workspace.objects.filter(contact_email=email).exists() else Workspace.objects.filter(contact_email=email).first().slug,
                defaults={
                    'name': ws_name,
                    'contact_email': email,
                    'status': Workspace.STATUS_ACTIVE,
                    'created_by': owner,
                },
            )
            WorkspaceMembership.objects.get_or_create(
                user=owner,
                workspace=ws,
                defaults={
                    'role': WorkspaceMembership.ROLE_MASTER_ADMIN,
                    'status': WorkspaceMembership.STATUS_ACTIVE,
                    'joined_at': timezone.now(),
                },
            )
            for model in models_to_backfill:
                model.objects.filter(workspace__isnull=True).update(workspace=ws)

        self.stdout.write(self.style.SUCCESS(f'Backfilled records into workspace "{ws.slug}": {counts}'))
