from time import time

import jwt
from rest_framework.test import APIClient, APITestCase

from django.contrib.auth.hashers import make_password

from .models import AppUser, Playlist, PlaylistFollow, Track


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
        self.assertIn("/api/playlists/{playlist_id}/tracks/reorder/", schema["paths"])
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
