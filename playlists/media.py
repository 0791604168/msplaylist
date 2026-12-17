import logging
from pathlib import Path
from uuid import uuid4

from . import storage
from .storage import StorageUnavailable


logger = logging.getLogger(__name__)


def upload_media_file(category, owner_id, uploaded_file):
    extension = Path(uploaded_file.name).suffix.lower()
    path = f"{category}/{owner_id}/{uuid4().hex}{extension}"
    storage.upload_file(path, uploaded_file)
    return path


def discard_uploaded_file(path):
    if not path:
        return
    try:
        storage.delete_files([path])
    except StorageUnavailable:
        logger.exception("Could not remove an uploaded file after a failed save.")


def remove_replaced_file(path):
    if not path:
        return
    try:
        storage.delete_files([path])
    except StorageUnavailable:
        logger.exception("Could not remove a replaced Supabase Storage object.")
