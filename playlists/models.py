import uuid

from django.db import models


class AppUser(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    password_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    avatar_path = models.CharField(max_length=1024, blank=True)
    role = "user"

    @property
    def is_authenticated(self):
        return True


class Playlist(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=150)
    is_public = models.BooleanField(default=False)
    owner_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)
    artwork_path = models.CharField(max_length=1024, blank=True)

    class Meta:
        ordering = ["-created_at", "name"]


class Track(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    playlist = models.ForeignKey(
        Playlist, related_name="tracks", on_delete=models.CASCADE
    )
    title = models.CharField(max_length=200)
    url = models.URLField(max_length=2048, blank=True, null=True)
    position = models.PositiveIntegerField()
    audio_path = models.CharField(max_length=1024, blank=True)

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["playlist", "position"],
                name="unique_track_position_per_playlist",
            )
        ]


class TrackPlay(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    track = models.ForeignKey(
        Track, related_name="plays", on_delete=models.CASCADE
    )
    created_at = models.DateTimeField(auto_now_add=True)


class TrackLike(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    track = models.ForeignKey(
        Track, related_name="likes", on_delete=models.CASCADE
    )
    user_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["track", "user_id"], name="unique_track_liker"
            )
        ]


class PlaylistFollow(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    playlist = models.ForeignKey(
        Playlist, related_name="follows", on_delete=models.CASCADE
    )
    user_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["playlist", "user_id"], name="unique_playlist_follower"
            )
        ]
