from rest_framework import serializers

from . import storage
from .models import Playlist, Track
from .uploads import ImageUploadField, validate_audio_file


class AccountSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    email = serializers.EmailField()
    avatar_url = serializers.CharField(allow_null=True, required=False)


class AuthTokenSerializer(serializers.Serializer):
    access_token = serializers.CharField()
    user = AccountSerializer()


class FollowResponseSerializer(serializers.Serializer):
    following = serializers.BooleanField()


class ReorderTracksSerializer(serializers.Serializer):
    track_ids = serializers.ListField(child=serializers.UUIDField())


class HealthSerializer(serializers.Serializer):
    status = serializers.CharField()


class ArtworkUploadSerializer(serializers.Serializer):
    artwork_file = ImageUploadField()


class AvatarUploadSerializer(serializers.Serializer):
    avatar_file = ImageUploadField()


class TrackSerializer(serializers.ModelSerializer):
    audio_url = serializers.SerializerMethodField()
    audio_file = serializers.FileField(
        required=False,
        write_only=True,
        validators=[validate_audio_file],
    )
    url = serializers.URLField(
        max_length=2048,
        required=False,
        allow_blank=True,
        allow_null=True,
    )

    class Meta:
        model = Track
        fields = ["id", "title", "url", "audio_url", "audio_file", "position"]
        read_only_fields = ["id", "audio_url"]
        extra_kwargs = {
            "title": {"max_length": 200},
            "position": {"min_value": 0},
        }

    def get_audio_url(self, track) -> str | None:
        if not track.audio_path or not self.context.get("include_media_urls", True):
            return None
        return storage.create_signed_url(track.audio_path)

    def validate(self, attrs):
        url = attrs.get("url", getattr(self.instance, "url", None))
        audio_file = attrs.get("audio_file")
        has_existing_audio = bool(
            self.instance and self.instance.audio_path and not audio_file
        )
        if not url and not audio_file and not has_existing_audio:
            raise serializers.ValidationError(
                {"url": "Provide an external link or upload an audio file."}
            )
        return attrs


class PlaylistSerializer(serializers.ModelSerializer):
    tracks = TrackSerializer(many=True, read_only=True)
    track_count = serializers.IntegerField(read_only=True, default=0)
    follower_count = serializers.IntegerField(read_only=True, default=0)
    is_following = serializers.BooleanField(read_only=True, default=False)
    artwork_url = serializers.SerializerMethodField()
    owner_avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = Playlist
        fields = [
            "id",
            "name",
            "is_public",
            "owner_id",
            "created_at",
            "artwork_url",
            "owner_avatar_url",
            "tracks",
            "track_count",
            "follower_count",
            "is_following",
        ]
        read_only_fields = ["id", "owner_id", "created_at"]

    def get_artwork_url(self, playlist) -> str | None:
        return (
            storage.create_signed_url(playlist.artwork_path)
            if playlist.artwork_path
            else None
        )

    def get_owner_avatar_url(self, playlist) -> str | None:
        avatar_path = getattr(playlist, "owner_avatar_path", "")
        return storage.create_signed_url(avatar_path) if avatar_path else None


class PlaylistCreateSerializer(serializers.ModelSerializer):
    artwork_file = ImageUploadField(
        required=False,
        write_only=True,
    )

    class Meta:
        model = Playlist
        fields = ["name", "is_public", "artwork_file"]


class TrackCreateSerializer(serializers.ModelSerializer):
    audio_file = serializers.FileField(
        required=False,
        write_only=True,
        validators=[validate_audio_file],
    )
    url = serializers.URLField(
        max_length=2048,
        required=False,
        allow_blank=True,
        allow_null=True,
    )

    class Meta:
        model = Track
        fields = ["title", "url", "position", "audio_file"]
        extra_kwargs = {
            "title": {"max_length": 200},
            "position": {"min_value": 0, "required": False},
        }

    def validate(self, attrs):
        if not attrs.get("url") and not attrs.get("audio_file"):
            raise serializers.ValidationError(
                {"url": "Provide an external link or upload an audio file."}
            )
        return attrs
