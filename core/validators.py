import os
from django.conf import settings
from django.core.exceptions import ValidationError
from PIL import Image

ALLOWED_IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp'}
ALLOWED_PIL_FORMATS = {'PNG', 'JPEG', 'WEBP'}
EXTENSION_MIME_MAP = {
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.webp': 'image/webp',
}


def get_max_upload_bytes() -> int:
    mb = getattr(settings, 'MAX_UPLOAD_SIZE_MB', 5)
    return int(mb) * 1024 * 1024


def validate_image_upload(file_obj):
    """
    Validate an uploaded image file for allowed extension, configurable size limit,
    and actual image content via Pillow (rejecting executables and spoofed files).
    Returns (normalized_ext, content_type).
    """
    if not file_obj:
        raise ValidationError('No file provided.')

    raw_name = os.path.basename(getattr(file_obj, 'name', '') or '')
    ext = os.path.splitext(raw_name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError(
            f'Unsupported file type "{ext or "unknown"}". Allowed types: PNG, JPG, JPEG, WEBP.'
        )

    max_bytes = get_max_upload_bytes()
    if file_obj.size > max_bytes:
        max_mb = getattr(settings, 'MAX_UPLOAD_SIZE_MB', 5)
        raise ValidationError(f'File size must not exceed {max_mb} MB.')

    try:
        file_obj.seek(0)
        img = Image.open(file_obj)
        img_format = (img.format or '').upper()
        img.verify()
    except Exception:
        raise ValidationError('Uploaded file is not a valid image.')
    finally:
        file_obj.seek(0)

    if img_format not in ALLOWED_PIL_FORMATS:
        raise ValidationError('Uploaded image format is not permitted.')

    return ext, EXTENSION_MIME_MAP[ext]


def validate_logo_file(file_obj):
    """Model field validator for BusinessProfile.logo."""
    if not file_obj:
        return
    validate_image_upload(file_obj)
