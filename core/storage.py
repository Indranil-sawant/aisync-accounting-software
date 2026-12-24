"""
Reusable Supabase Storage service for private image/screenshot uploads.
All Supabase credentials remain strictly on the backend.
"""
import logging
import posixpath
import uuid
from django.conf import settings
from django.utils import timezone
from core.validators import validate_image_upload

logger = logging.getLogger(__name__)


class StorageServiceError(Exception):
    """Raised when Supabase Storage is misconfigured or an operation fails."""


def _sanitize_segment(value: str) -> str:
    cleaned = str(value).strip().strip('/')
    if not cleaned or '..' in cleaned or '\\' in cleaned or '/' in cleaned:
        raise StorageServiceError('Invalid storage path segment.')
    return cleaned


def _validate_object_path(object_path: str) -> str:
    if not object_path or not isinstance(object_path, str):
        raise StorageServiceError('Invalid storage object path.')
    normalized = posixpath.normpath(object_path.strip())
    if normalized.startswith('/') or normalized.startswith('..') or '/../' in normalized or '\\' in normalized:
        raise StorageServiceError('Unsafe storage object path.')
    return normalized


class SupabaseStorageService:
    """Backend-only wrapper for private Supabase Storage bucket operations."""

    def __init__(self, bucket: str = None):
        self.url = getattr(settings, 'SUPABASE_URL', '').strip()
        self.secret_key = getattr(settings, 'SUPABASE_SECRET_KEY', '').strip()
        self.bucket = (bucket or getattr(settings, 'SUPABASE_STORAGE_BUCKET', 'payment-screenshots')).strip()
        self._client = None

    def is_configured(self) -> bool:
        return bool(self.url and self.secret_key and self.bucket)

    def _get_client(self):
        if not self.is_configured():
            raise StorageServiceError(
                'Supabase Storage is not configured. Set SUPABASE_URL, SUPABASE_SECRET_KEY, and SUPABASE_STORAGE_BUCKET.'
            )
        if self._client is None:
            from supabase import create_client
            self._client = create_client(self.url, self.secret_key)
        return self._client

    @staticmethod
    def build_object_path(user_id, folder: str, ext: str) -> str:
        uid = _sanitize_segment(str(user_id or 'system'))
        clean_folder = _sanitize_segment(folder)
        now = timezone.now()
        unique_name = f'{uuid.uuid4().hex}{ext}'
        return f'{uid}/{clean_folder}/{now.year:04d}/{now.month:02d}/{unique_name}'

    def upload_image(self, file_obj, *, user_id, folder: str = 'payment-screenshots') -> str:
        """Validate and upload an image file to the private Supabase Storage bucket."""
        ext, content_type = validate_image_upload(file_obj)
        object_path = self.build_object_path(user_id=user_id, folder=folder, ext=ext)
        client = self._get_client()

        try:
            file_obj.seek(0)
            payload = file_obj.read()
            client.storage.from_(self.bucket).upload(
                path=object_path,
                file=payload,
                file_options={'content-type': content_type, 'upsert': 'false'},
            )
            return object_path
        except StorageServiceError:
            raise
        except Exception as exc:
            logger.error('Supabase Storage upload failed for folder=%s: %s', folder, exc.__class__.__name__)
            raise StorageServiceError('Failed to upload file to Supabase Storage.') from exc

    def replace_image(self, file_obj, *, old_path: str, user_id, folder: str = 'payment-screenshots') -> str:
        """Upload replacement image first, then safely remove old object if present."""
        new_path = self.upload_image(file_obj, user_id=user_id, folder=folder)
        if old_path and old_path != new_path:
            self.delete_file(old_path)
        return new_path

    def get_signed_url(self, object_path: str, expires_in: int = None) -> str:
        """Generate a short-lived signed URL for an authorized user to view a private object."""
        clean_path = _validate_object_path(object_path)
        ttl = int(expires_in or getattr(settings, 'SUPABASE_SIGNED_URL_EXPIRY', 300))
        client = self._get_client()

        try:
            res = client.storage.from_(self.bucket).create_signed_url(clean_path, ttl)
            if isinstance(res, dict):
                signed = res.get('signedURL') or res.get('signedUrl') or res.get('signed_url')
                if signed:
                    return signed
            raise StorageServiceError('Supabase did not return a signed URL.')
        except StorageServiceError:
            raise
        except Exception as exc:
            logger.error('Supabase signed URL generation failed: %s', exc.__class__.__name__)
            raise StorageServiceError('Failed to generate signed URL.') from exc

    def delete_file(self, object_path: str) -> bool:
        """Delete an object from Supabase Storage without crashing on non-existent keys."""
        if not object_path:
            return False
        try:
            clean_path = _validate_object_path(object_path)
            client = self._get_client()
            client.storage.from_(self.bucket).remove([clean_path])
            return True
        except Exception as exc:
            logger.warning('Supabase Storage delete failed: %s', exc.__class__.__name__)
            return False


storage_service = SupabaseStorageService()
