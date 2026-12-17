from rest_framework import serializers

from .models import Playlist, Track


class AccountSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    email = serializers.EmailField()


class AuthTokenSerializer(serializers.Serializer):
    access_token = serializers.CharField()
    user = AccountSerializer()


class FollowResponseSerializer(serializers.Serializer):
    following = serializers.BooleanField()


class ReorderTracksSerializer(serializers.Serializer):
    track_ids = serializers.ListField(child=serializers.UUIDField())


class HealthSerializer(serializers.Serializer):
    status = serializers.CharField()


class TrackSerializer(serializers.ModelSerializer):
    class Meta:
        model = Track
        fields = ["id", "title", "url", "position"]
        read_only_fields = ["id"]
        extra_kwargs = {
            "title": {"max_length": 200},
            "url": {"max_length": 2048},
            "position": {"min_value": 0},
        }


class PlaylistSerializer(serializers.ModelSerializer):
    tracks = TrackSerializer(many=True, read_only=True)
    track_count = serializers.IntegerField(read_only=True, default=0)
    follower_count = serializers.IntegerField(read_only=True, default=0)
    is_following = serializers.BooleanField(read_only=True, default=False)

    class Meta:
        model = Playlist
        fields = [
            "id",
            "name",
            "is_public",
            "owner_id",
            "created_at",
            "tracks",
            "track_count",
            "follower_count",
            "is_following",
        ]
        read_only_fields = ["id", "owner_id", "created_at"]


class PlaylistCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Playlist
        fields = ["name", "is_public"]


class TrackCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Track
        fields = ["title", "url", "position"]
        extra_kwargs = {
            "title": {"max_length": 200},
            "url": {"max_length": 2048},
            "position": {"min_value": 0, "required": False},
        }
