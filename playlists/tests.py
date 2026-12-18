from io import BytesIO
from time import time
from unittest.mock import patch

import jwt
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient, APITestCase

from django.contrib.auth.hashers import make_password

from .models import AppUser, Playlist, PlaylistFollow, Track, TrackLike, TrackPlay


def image_upload(name):
    image = Image.new("RGB", (2, 2), "green")
    image_data = BytesIO()
    image.save(image_data, format="PNG")
    return SimpleUploadedFile(name, image_data.getvalue(), content_type="image/png")


class PlaylistAPITests(APITestCase):
    def setUp(self):
        self.owner = AppUser.objects.create(
            email="owner@example.com",
            password_hash=make_password("owner-password"),
        )
        self.owner_id = self.owner.id
        self.other = AppUser.objects.create(
            email="other@example.com",
            password_hash=make_password("other-password"),
        )
        self.other_id = self.other.id
        self.playlist = Playlist.objects.create(
            name="Public mix", is_public=True, owner_id=self.owner_id
        )
        self.client.force_authenticate(user=self.owner)

    def make_token(self, role="user", user_id=None, secret="test-signing-key-at-least-32-bytes"):
        return jwt.encode(
            {
                "sub": str(user_id or self.owner_id),
                "role": role,
                "aud": "mixtape-frontend",
                "iss": "mixtape-api",
                "iat": int(time()),
                "exp": int(time()) + 60,
            },
            secret,
            algorithm="HS256",
        )

    def test_list_returns_public_and_owned_playlists(self):
        response = self.client.get("/api/playlists/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

    def test_search_matches_playlist_names_and_track_titles(self):
        playlist = Playlist.objects.create(
            name="Late night", is_public=True, owner_id=self.other_id
        )
        Track.objects.create(
            playlist=playlist,
            title="Quiet morning",
            url="https://example.com/quiet-morning",
            position=0,
        )

        name_response = self.client.get("/api/playlists/?search=late")
        track_response = self.client.get("/api/playlists/?search=quiet")

        self.assertEqual(name_response.data["count"], 1)
        self.assertEqual(str(name_response.data["results"][0]["id"]), str(playlist.id))
        self.assertEqual(track_response.data["count"], 1)
        self.assertEqual(str(track_response.data["results"][0]["id"]), str(playlist.id))

    def test_search_does_not_expose_another_users_private_playlist(self):
        Playlist.objects.create(
            name="Private late night", is_public=False, owner_id=self.other_id
        )

        response = self.client.get("/api/playlists/?search=late")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

    def test_list_includes_personalized_follow_state_and_counts(self):
        PlaylistFollow.objects.create(
            playlist=self.playlist, user_id=self.owner_id
        )

        response = self.client.get("/api/playlists/")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["results"][0]["is_following"])
        self.assertEqual(response.data["results"][0]["follower_count"], 1)

    def test_follow_and_unfollow_updates_playlist_state(self):
        self.client.force_authenticate(user=self.other)

        follow_response = self.client.post(
            f"/api/playlists/{self.playlist.id}/follow/"
        )
        detail_response = self.client.get(f"/api/playlists/{self.playlist.id}/")
        unfollow_response = self.client.delete(
            f"/api/playlists/{self.playlist.id}/follow/"
        )
        updated_response = self.client.get(f"/api/playlists/{self.playlist.id}/")

        self.assertEqual(follow_response.status_code, 201)
        self.assertTrue(detail_response.data["is_following"])
        self.assertEqual(detail_response.data["follower_count"], 1)
        self.assertEqual(unfollow_response.status_code, 204)
        self.assertFalse(updated_response.data["is_following"])
        self.assertEqual(updated_response.data["follower_count"], 0)

    def test_track_like_is_idempotent_and_updates_personalized_state(self):
        track = Track.objects.create(
            playlist=self.playlist,
            title="Liked track",
            url="https://cdn.example.com/liked.mp3",
            position=0,
        )
        self.client.force_authenticate(user=self.other)

        first_like = self.client.post(f"/api/tracks/{track.id}/like/")
        duplicate_like = self.client.post(f"/api/tracks/{track.id}/like/")
        track_response = self.client.get(f"/api/playlists/{self.playlist.id}/tracks/")
        self.client.force_authenticate(user=self.owner)
        other_user_tracks = self.client.get(
            f"/api/playlists/{self.playlist.id}/tracks/"
        )
        self.client.force_authenticate(user=self.other)
        unlike = self.client.delete(f"/api/tracks/{track.id}/like/")
        after_unlike = self.client.get(f"/api/playlists/{self.playlist.id}/tracks/")

        self.assertEqual(first_like.status_code, 201)
        self.assertEqual(first_like.data, {"like_count": 1, "is_liked": True})
        self.assertEqual(duplicate_like.status_code, 200)
        self.assertEqual(duplicate_like.data, {"like_count": 1, "is_liked": True})
        self.assertEqual(track_response.data[0]["like_count"], 1)
        self.assertTrue(track_response.data[0]["is_liked"])
        self.assertEqual(other_user_tracks.data[0]["like_count"], 1)
        self.assertFalse(other_user_tracks.data[0]["is_liked"])
        self.assertEqual(unlike.status_code, 200)
        self.assertEqual(unlike.data, {"like_count": 0, "is_liked": False})
        self.assertEqual(after_unlike.data[0]["like_count"], 0)
        self.assertFalse(after_unlike.data[0]["is_liked"])
        self.assertFalse(TrackLike.objects.filter(track=track).exists())

    def test_track_like_cannot_access_another_users_private_track(self):
        private_playlist = Playlist.objects.create(
            name="Private", is_public=False, owner_id=self.owner_id
        )
        track = Track.objects.create(
            playlist=private_playlist,
            title="Private track",
            url="https://cdn.example.com/private.mp3",
            position=0,
        )
        self.client.force_authenticate(user=self.other)

        response = self.client.post(f"/api/tracks/{track.id}/like/")

        self.assertEqual(response.status_code, 404)
        self.assertFalse(TrackLike.objects.filter(track=track).exists())

    def test_create_rejects_missing_playlist_name(self):
        response = self.client.post(
            "/api/playlists/", {"is_public": True}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Playlist.objects.filter(owner_id=self.owner_id).count(), 1)

    def test_private_playlist_is_hidden_from_another_user(self):
        private_playlist = Playlist.objects.create(
            name="Secret mix", is_public=False, owner_id=self.owner_id
        )
        self.client.force_authenticate(user=self.other)
        response = self.client.get(f"/api/playlists/{private_playlist.id}/")
        self.assertEqual(response.status_code, 404)

    def test_wrong_role_is_denied(self):
        client = APIClient()
        with self.settings(
            JWT_SECRET_KEY="test-signing-key-at-least-32-bytes",
        ):
            client.credentials(
                HTTP_AUTHORIZATION=f"Bearer {self.make_token(role='admin')}"
            )
            response = client.get("/api/playlists/")
        self.assertEqual(response.status_code, 403)

    def test_signed_backend_token_authenticates(self):
        client = APIClient()
        with self.settings(
            JWT_SECRET_KEY="test-signing-key-at-least-32-bytes",
        ):
            client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.make_token()}")
            response = client.get("/api/playlists/")
        self.assertEqual(response.status_code, 200)

    def test_register_creates_account_and_returns_jwt(self):
        response = self.client.post(
            "/api/auth/register/",
            {"email": "new@example.com", "password": "a-strong-password"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["user"]["email"], "new@example.com")
        self.assertTrue(response.data["access_token"])
        self.assertTrue(
            AppUser.objects.filter(email="new@example.com").exists()
        )

    def test_register_rejects_short_password(self):
        response = self.client.post(
            "/api/auth/register/",
            {"email": "new@example.com", "password": "short"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(AppUser.objects.filter(email="new@example.com").exists())

    def test_create_playlist_uploads_artwork_to_storage(self):
        with (
            patch(
                "playlists.views.upload_media_file",
                return_value=f"artwork/{self.owner_id}/cover.png",
            ),
            patch(
                "playlists.serializers.storage.create_signed_url",
                return_value="https://storage.example/cover",
            ),
        ):
            response = self.client.post(
                "/api/playlists/",
                {
                    "name": "Artwork mix",
                    "is_public": "true",
                    "artwork_file": image_upload("cover.png"),
                },
                format="multipart",
            )

        self.assertEqual(response.status_code, 201)
        playlist = Playlist.objects.get(name="Artwork mix")
        self.assertEqual(playlist.artwork_path, f"artwork/{self.owner_id}/cover.png")
        self.assertEqual(
            response.data["artwork_url"], "https://storage.example/cover"
        )

    def test_create_track_uploads_audio_and_keeps_external_links_optional(self):
        audio = SimpleUploadedFile(
            "track.mp3", b"sample audio", content_type="audio/mpeg"
        )
        with (
            patch(
                "playlists.views.upload_media_file",
                return_value=f"audio/{self.owner_id}/track.mp3",
            ),
            patch(
                "playlists.serializers.storage.create_signed_url",
                return_value="https://storage.example/audio",
            ),
        ):
            response = self.client.post(
                f"/api/playlists/{self.playlist.id}/tracks/",
                {"title": "Uploaded track", "audio_file": audio},
                format="multipart",
            )

        self.assertEqual(response.status_code, 201)
        track = Track.objects.get(title="Uploaded track")
        self.assertIsNone(track.url)
        self.assertEqual(track.audio_path, f"audio/{self.owner_id}/track.mp3")
        self.assertEqual(response.data["audio_url"], "https://storage.example/audio")

    def test_track_requires_a_link_or_an_uploaded_audio_file(self):
        response = self.client.post(
            f"/api/playlists/{self.playlist.id}/tracks/",
            {"title": "Missing media"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Track.objects.count(), 0)

    def test_play_count_is_recorded_only_for_direct_or_uploaded_audio(self):
        direct_track = Track.objects.create(
            playlist=self.playlist,
            title="Direct audio",
            url="https://cdn.example.com/music/song.mp3?download=1",
            position=0,
        )
        audiomack_track = Track.objects.create(
            playlist=self.playlist,
            title="Audiomack",
            url="https://audiomack.com/artist/song/example",
            position=1,
        )
        tracks_response = self.client.get(
            f"/api/playlists/{self.playlist.id}/tracks/"
        )
        self.client.force_authenticate(user=self.other)

        counted = self.client.post(f"/api/tracks/{direct_track.id}/play/")
        rejected = self.client.post(f"/api/tracks/{audiomack_track.id}/play/")

        self.assertEqual(tracks_response.status_code, 200)
        self.assertEqual(tracks_response.data[0]["playback_type"], "direct")
        self.assertTrue(tracks_response.data[0]["can_count_plays"])
        self.assertEqual(
            tracks_response.data[1]["embed_url"],
            "https://audiomack.com/embed/artist/song/example",
        )
        self.assertEqual(tracks_response.data[1]["playback_type"], "audiomack")
        self.assertEqual(counted.status_code, 200)
        self.assertEqual(counted.data, {"play_count": 1})
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(TrackPlay.objects.filter(track=direct_track).count(), 1)
        self.assertEqual(TrackPlay.objects.filter(track=audiomack_track).count(), 0)

    def test_play_count_hides_private_tracks_from_other_users(self):
        private_playlist = Playlist.objects.create(
            name="Private", is_public=False, owner_id=self.owner_id
        )
        track = Track.objects.create(
            playlist=private_playlist,
            title="Private track",
            url="https://cdn.example.com/private.mp3",
            position=0,
        )
        self.client.force_authenticate(user=self.other)

        response = self.client.post(f"/api/tracks/{track.id}/play/")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(TrackPlay.objects.filter(track=track).count(), 0)

    def test_most_played_ranks_visible_tracks_and_excludes_private_tracks(self):
        top_track = Track.objects.create(
            playlist=self.playlist,
            title="Top",
            url="https://cdn.example.com/top.mp3",
            position=0,
        )
        second_track = Track.objects.create(
            playlist=self.playlist,
            title="Second",
            url="https://cdn.example.com/second.mp3",
            position=1,
        )
        private_playlist = Playlist.objects.create(
            name="Private", is_public=False, owner_id=self.owner_id
        )
        private_track = Track.objects.create(
            playlist=private_playlist,
            title="Hidden",
            url="https://cdn.example.com/hidden.mp3",
            position=0,
        )
        for track in (top_track, top_track, second_track, private_track):
            TrackPlay.objects.create(track=track)
        self.client.force_authenticate(user=self.other)

        response = self.client.get("/api/analytics/most-played/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [track["title"] for track in response.data["results"]],
            ["Top", "Second"],
        )
        self.assertEqual(response.data["results"][0]["play_count"], 2)

    def test_account_avatar_upload_returns_signed_url(self):
        with (
            patch(
                "playlists.auth_views.upload_media_file",
                return_value=f"avatars/{self.owner_id}/avatar.png",
            ),
            patch(
                "playlists.auth_views.storage.create_signed_url",
                return_value="https://storage.example/avatar",
            ),
        ):
            response = self.client.post(
                "/api/auth/me/avatar/",
                {"avatar_file": image_upload("avatar.png")},
                format="multipart",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.owner.avatar_path, f"avatars/{self.owner_id}/avatar.png")
        self.assertEqual(response.data["avatar_url"], "https://storage.example/avatar")

    def test_public_playlist_exposes_owner_avatar_to_authenticated_users(self):
        playlist = Playlist.objects.create(
            name="Member mix", is_public=True, owner_id=self.other_id
        )
        self.other.avatar_path = f"avatars/{self.other_id}/avatar.png"
        self.other.save(update_fields=["avatar_path"])

        with patch(
            "playlists.serializers.storage.create_signed_url",
            return_value="https://storage.example/avatar",
        ) as create_signed_url:
            response = self.client.get("/api/playlists/")

        result = next(
            item for item in response.data["results"] if item["id"] == str(playlist.id)
        )
        self.assertEqual(
            result["owner_avatar_url"], "https://storage.example/avatar"
        )
        create_signed_url.assert_called_once_with(self.other.avatar_path)

    def test_login_returns_jwt_for_valid_credentials(self):
        response = self.client.post(
            "/api/auth/login/",
            {"email": self.owner.email, "password": "owner-password"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user"]["id"], str(self.owner.id))
        self.assertTrue(response.data["access_token"])
        client = APIClient()
        client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {response.data['access_token']}"
        )
        current_user = client.get("/api/auth/me/")
        self.assertEqual(current_user.status_code, 200)
        self.assertEqual(current_user.data["id"], str(self.owner.id))

    def test_login_rejects_invalid_password(self):
        response = self.client.post(
            "/api/auth/login/",
            {"email": self.owner.email, "password": "wrong-password"},
            format="json",
        )
        self.assertEqual(response.status_code, 401)

    def test_openapi_schema_documents_frontend_api_and_jwt_auth(self):
        response = self.client.get("/api/schema/")

        self.assertEqual(response.status_code, 200)
        schema = response.data
        self.assertIn("/api/auth/login/", schema["paths"])
        self.assertIn("/api/auth/me/avatar/", schema["paths"])
        self.assertIn("/api/playlists/{playlist_id}/artwork/", schema["paths"])
        self.assertIn("/api/playlists/{playlist_id}/tracks/reorder/", schema["paths"])
        self.assertIn("/api/tracks/{track_id}/play/", schema["paths"])
        self.assertIn("/api/analytics/most-played/", schema["paths"])
        self.assertEqual(
            schema["components"]["securitySchemes"]["bearerAuth"],
            {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"},
        )
        self.assertTrue(
            schema["paths"]["/api/playlists/"]["get"]["security"]
        )
        self.assertEqual(
            schema["paths"]["/api/auth/login/"]["post"].get("security", []),
            [],
        )

    def test_swagger_ui_is_available(self):
        response = self.client.get("/api/docs/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "SwaggerUIBundle")

    def test_reorder_updates_track_positions(self):
        first = Track.objects.create(
            playlist=self.playlist,
            title="First",
            url="https://example.com/first",
            position=0,
        )
        second = Track.objects.create(
            playlist=self.playlist,
            title="Second",
            url="https://example.com/second",
            position=1,
        )
        response = self.client.patch(
            f"/api/playlists/{self.playlist.id}/tracks/reorder/",
            {"track_ids": [str(second.id), str(first.id)]},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(
                self.playlist.tracks.order_by("position").values_list(
                    "id", flat=True
                )
            ),
            [second.id, first.id],
        )

    def test_reorder_rejects_an_incomplete_track_list(self):
        Track.objects.create(
            playlist=self.playlist,
            title="First",
            url="https://example.com/first",
            position=0,
        )
        response = self.client.patch(
            f"/api/playlists/{self.playlist.id}/tracks/reorder/",
            {"track_ids": []},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
