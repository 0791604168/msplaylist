import json
from io import BytesIO
from urllib.error import HTTPError
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile

from . import storage


class SupabaseStorageTests(SimpleTestCase):
    @override_settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="server-only-key",
        SUPABASE_STORAGE_BUCKET="playlist-media",
    )
    @patch("playlists.storage.urlopen")
    def test_signed_url_uses_private_bucket_and_service_role(self, urlopen):
        response = urlopen.return_value.__enter__.return_value
        response.read.return_value = json.dumps(
            {"signedURL": "/object/sign/playlist-media/artwork/user/cover.png?token=x"}
        ).encode()

        signed_url = storage.create_signed_url("artwork/user/cover.png")

        request = urlopen.call_args.args[0]
        self.assertEqual(
            signed_url,
            "https://project.supabase.co/storage/v1/object/sign/"
            "playlist-media/artwork/user/cover.png?token=x",
        )
        self.assertEqual(
            request.full_url,
            "https://project.supabase.co/storage/v1/object/sign/"
            "playlist-media/artwork/user/cover.png",
        )
        self.assertEqual(request.headers["Authorization"], "Bearer server-only-key")
        self.assertEqual(request.headers["Apikey"], "server-only-key")
        self.assertEqual(
            json.loads(request.data),
            {"expiresIn": storage.SIGNED_URL_TTL_SECONDS},
        )

    @override_settings(SUPABASE_URL="", SUPABASE_SERVICE_ROLE_KEY="")
    def test_storage_operations_fail_explicitly_when_not_configured(self):
        with self.assertRaises(storage.StorageNotConfigured):
            storage.create_signed_url("artwork/user/cover.png")

    @override_settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="server-only-key",
        SUPABASE_STORAGE_BUCKET="playlist-media",
    )
    @patch("playlists.storage.logger")
    @patch("playlists.storage.urlopen")
    def test_storage_http_errors_log_safe_provider_details(self, urlopen, logger):
        urlopen.side_effect = HTTPError(
            "https://project.supabase.co/storage/v1/object/playlist-media/audio/test.mp3",
            404,
            "Not Found",
            None,
            BytesIO(b'{"error":"Bucket not found","message":"Bucket not found"}'),
        )
        uploaded_file = SimpleUploadedFile(
            "track.mp3", b"sample audio", content_type="audio/mpeg"
        )

        with self.assertRaises(storage.StorageUnavailable):
            storage.upload_file("audio/user/track.mp3", uploaded_file)

        logger.error.assert_called_once_with(
            "Supabase Storage returned HTTP %s for %s: %s.",
            404,
            "POST",
            "Bucket not found",
        )

    @override_settings(
        SUPABASE_URL="https://project.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="server-only-key",
        SUPABASE_STORAGE_BUCKET="playlist-media",
    )
    @patch("playlists.storage.urlopen")
    def test_upload_and_delete_use_storage_object_endpoints(self, urlopen):
        response = urlopen.return_value.__enter__.return_value
        response.read.return_value = b""
        uploaded_file = SimpleUploadedFile(
            "track.mp3", b"sample audio", content_type="audio/mpeg"
        )

        storage.upload_file("audio/user/track.mp3", uploaded_file)
        storage.delete_files(["audio/user/track.mp3", ""])

        upload_request = urlopen.call_args_list[0].args[0]
        delete_request = urlopen.call_args_list[1].args[0]
        self.assertEqual(upload_request.method, "POST")
        self.assertEqual(
            upload_request.full_url,
            "https://project.supabase.co/storage/v1/object/"
            "playlist-media/audio/user/track.mp3",
        )
        self.assertEqual(upload_request.data, b"sample audio")
        self.assertEqual(upload_request.headers["Content-type"], "audio/mpeg")
        self.assertEqual(delete_request.method, "DELETE")
        self.assertEqual(
            json.loads(delete_request.data),
            {"prefixes": ["audio/user/track.mp3"]},
        )
