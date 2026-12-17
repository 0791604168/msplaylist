from pathlib import Path

from django.core.files.uploadedfile import UploadedFile
from rest_framework import serializers


MAX_IMAGE_SIZE = 5 * 1024 * 1024
MAX_AUDIO_SIZE = 25 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
ALLOWED_AUDIO_TYPES = {
    ".aac": {"audio/aac", "audio/x-aac"},
    ".m4a": {"audio/mp4", "audio/x-m4a"},
    ".mp3": {"audio/mpeg", "audio/mp3"},
    ".ogg": {"audio/ogg", "application/ogg"},
    ".wav": {"audio/wav", "audio/x-wav", "audio/wave"},
    ".webm": {"audio/webm"},
}


class ImageUploadField(serializers.ImageField):
    default_error_messages = {
        **serializers.ImageField.default_error_messages,
        "size": "Images must be 5 MB or smaller.",
        "format": "Upload a JPEG, PNG, or WebP image.",
    }

    def to_internal_value(self, data):
        if not isinstance(data, UploadedFile):
            return super().to_internal_value(data)
        if data.size > MAX_IMAGE_SIZE:
            self.fail("size")
        extension = Path(data.name).suffix.lower()
        if ALLOWED_IMAGE_TYPES.get(extension) != data.content_type:
            self.fail("format")
        return super().to_internal_value(data)


def validate_audio_file(uploaded_file):
    if uploaded_file.size > MAX_AUDIO_SIZE:
        raise serializers.ValidationError("Audio files must be 25 MB or smaller.")
    extension = Path(uploaded_file.name).suffix.lower()
    allowed_types = ALLOWED_AUDIO_TYPES.get(extension)
    if not allowed_types or uploaded_file.content_type not in allowed_types:
        raise serializers.ValidationError(
            "Upload an MP3, M4A, AAC, OGG, WAV, or WebM audio file."
        )
    return uploaded_file
