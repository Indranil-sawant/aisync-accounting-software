from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from core.models import BusinessProfile
from core.storage import StorageServiceError, storage_service


class Command(BaseCommand):
    help = 'Migrate local media images (e.g., BusinessProfile logos) to private Supabase Storage.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Simulate migration without uploading files or modifying database records.',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        if not dry_run and not storage_service.is_configured():
            raise CommandError(
                'Supabase Storage is not configured. Set SUPABASE_URL, SUPABASE_SECRET_KEY, and SUPABASE_STORAGE_BUCKET.'
            )

        succeeded = 0
        skipped = 0
        failed = 0

        for profile in BusinessProfile.objects.all():
            if profile.logo_path:
                skipped += 1
                self.stdout.write(f'[SKIP] BusinessProfile #{profile.pk}: already has logo_path ({profile.logo_path}).')
                continue

            if not profile.logo:
                skipped += 1
                self.stdout.write(f'[SKIP] BusinessProfile #{profile.pk}: no local logo.')
                continue

            try:
                local_path = Path(profile.logo.path)
            except Exception as exc:
                failed += 1
                self.stderr.write(f'[FAIL] BusinessProfile #{profile.pk}: invalid logo path ({exc}).')
                continue

            if not local_path.exists():
                failed += 1
                self.stderr.write(f'[FAIL] BusinessProfile #{profile.pk}: local file missing at {local_path}.')
                continue

            if dry_run:
                succeeded += 1
                self.stdout.write(f'[DRY-RUN] Would upload BusinessProfile #{profile.pk} logo from {local_path}.')
                continue

            try:
                with local_path.open('rb') as fh:
                    new_path = storage_service.upload_image(fh, user_id='system', folder='business-logos')
                profile.logo_path = new_path
                profile.save(update_fields=['logo_path', 'updated_at'])
                succeeded += 1
                self.stdout.write(self.style.SUCCESS(f'[OK] BusinessProfile #{profile.pk} -> {new_path}'))
            except (StorageServiceError, Exception) as exc:
                failed += 1
                self.stderr.write(f'[FAIL] BusinessProfile #{profile.pk}: {exc}')

        self.stdout.write(
            f'\nMigration Summary (dry_run={dry_run}): succeeded={succeeded}, skipped={skipped}, failed={failed}'
        )
