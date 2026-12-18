import json
import logging
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

from django.conf import settings
from rest_framework.exceptions import APIException


logger = logging.getLogger(__name__)
SIGNED_URL_TTL_SECONDS = 3600


class StorageUnavailable(APIException):
    status_code = 503
    default_detail = "Supabase Storage is unavailable. Please try again later."
    default_code = "storage_unavailable"


class StorageNotConfigured(APIException):
    status_code = 503
    default_detail = "Supabase Storage is not configured on the server."
    default_code = "storage_not_configured"


def _storage_error_detail(error):
    try:
        payload = json.loads(error.read(4096))
    except (TypeError, ValueError):
        return ""
    if not isinstance(payload, dict):
        return ""
    details = []
    for key in ("error", "message"):
        value = payload.get(key)
        if isinstance(value, str):
            detail = " ".join(value.split())[:160]
            if detail and detail not in details:
                details.append(detail)
    return ": ".join(details)


def _storage_config():
    base_url = getattr(settings, "SUPABASE_URL", "").rstrip("/")
    service_key = getattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "")
    bucket = getattr(settings, "SUPABASE_STORAGE_BUCKET", "playlist-media")
    if not base_url or not service_key:
        raise StorageNotConfigured()
    return base_url, service_key, bucket


def _request(method, path, body=None, content_type="application/json"):
    base_url, service_key, _ = _storage_config()
    headers = {
        "Authorization": f"Bearer {service_key}",
        "apikey": service_key,
    }
    data = None
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        headers["Content-Type"] = content_type
    request = Request(
        f"{base_url}/storage/v1/{path}",
        data=data,
        headers=headers,
        method=method,
    )
    try:
        with urlopen(request, timeout=15) as response:
            response_body = response.read()
    except HTTPError as error:
        detail = _storage_error_detail(error)
        if detail:
            logger.error(
                "Supabase Storage returned HTTP %s for %s: %s.",
                error.code,
                method,
                detail,
            )
        else:
            logger.error("Supabase Storage returned HTTP %s for %s.", error.code, method)
        raise StorageUnavailable() from error
    except (URLError, TimeoutError, OSError) as error:
        logger.error(
            "Supabase Storage request failed (%s) for %s.",
            type(error).__name__,
            method,
        )
        raise StorageUnavailable() from error
    if not response_body:
        return {}
    try:
        return json.loads(response_body)
    except (TypeError, ValueError) as error:
        logger.error("Supabase Storage returned invalid JSON for %s.", method)
        raise StorageUnavailable() from error


def upload_file(path, uploaded_file):
    _, _, bucket = _storage_config()
    encoded_path = quote(path, safe="/")
    _request(
        "POST",
        f"object/{quote(bucket, safe='')}/{encoded_path}",
        uploaded_file.read(),
        uploaded_file.content_type or "application/octet-stream",
    )


def delete_files(paths):
    paths = [path for path in paths if path]
    if not paths:
        return
    _, _, bucket = _storage_config()
    _request(
        "DELETE",
        f"object/{quote(bucket, safe='')}",
        {"prefixes": paths},
    )


def create_signed_url(path):
    _, _, bucket = _storage_config()
    response = _request(
        "POST",
        f"object/sign/{quote(bucket, safe='')}/{quote(path, safe='/')}",
        {"expiresIn": SIGNED_URL_TTL_SECONDS},
    )
    signed_url = response.get("signedURL")
    if not isinstance(signed_url, str) or not signed_url:
        logger.error("Supabase Storage did not return a signed URL.")
        raise StorageUnavailable()
    base_url, _, _ = _storage_config()
    if signed_url.startswith("http://") or signed_url.startswith("https://"):
        if urlparse(signed_url).netloc != urlparse(base_url).netloc:
            logger.error("Supabase Storage returned a URL for an unexpected host.")
            raise StorageUnavailable()
        return signed_url
    if signed_url.startswith("/storage/v1/"):
        return f"{base_url}{signed_url}"
    if signed_url.startswith("/"):
        return f"{base_url}/storage/v1{signed_url}"
    return f"{base_url}/storage/v1/{signed_url}"
