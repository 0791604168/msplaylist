from django.db import IntegrityError, transaction
from django.db.models import Count, Exists, OuterRef, Prefetch, Q, Subquery
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import generics, serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import storage
from .media import discard_uploaded_file, remove_replaced_file, upload_media_file
from .models import AppUser, Playlist, PlaylistFollow, Track, TrackLike, TrackPlay
from .pagination import PlaylistPagination
from .permissions import IsPlaylistUser
from .playback import can_count_track_play
from .serializers import (
    ArtworkUploadSerializer,
    PlaylistCreateSerializer,
    PlaylistSerializer,
    FollowResponseSerializer,
    MostPlayedTrackSerializer,
    ReorderTracksSerializer,
    TrackPlayResponseSerializer,
    TrackLikeResponseSerializer,
    TrackCreateSerializer,
    TrackSerializer,
)


def track_queryset_for_user(user):
    return Track.objects.select_related("playlist").annotate(
        play_count=Count("plays", distinct=True),
        like_count=Count("likes", distinct=True),
        is_liked=Exists(
            TrackLike.objects.filter(track_id=OuterRef("pk"), user_id=user.id)
        ),
    )


def playlist_queryset_for_user(user):
    return Playlist.objects.prefetch_related(
        Prefetch(
            "tracks",
            queryset=track_queryset_for_user(user).order_by("position"),
        )
    ).annotate(
        owner_avatar_path=Subquery(
            AppUser.objects.filter(id=OuterRef("owner_id")).values("avatar_path")[:1]
        ),
        track_count=Count("tracks", distinct=True),
        follower_count=Count("follows", distinct=True),
        is_following=Exists(
            PlaylistFollow.objects.filter(
                playlist_id=OuterRef("pk"), user_id=user.id
            )
        ),
    )


@extend_schema_view(
    get=extend_schema(
        summary="List visible playlists",
        description="Lists public playlists and playlists owned by the authenticated account.",
    ),
    post=extend_schema(
        summary="Create a playlist",
        request=PlaylistCreateSerializer,
        responses={201: PlaylistSerializer},
    ),
)
class PlaylistListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsPlaylistUser]
    pagination_class = PlaylistPagination

    def get_queryset(self):
        queryset = playlist_queryset_for_user(self.request.user).filter(
            Q(is_public=True) | Q(owner_id=self.request.user.id)
        )
        search = self.request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | Q(tracks__title__icontains=search)
            ).distinct()
        return queryset.order_by("-created_at", "name", "id")

    def get_serializer_class(self):
        return PlaylistCreateSerializer if self.request.method == "POST" else PlaylistSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        artwork_file = serializer.validated_data.pop("artwork_file", None)
        artwork_path = (
            upload_media_file("artwork", request.user.id, artwork_file)
            if artwork_file
            else ""
        )
        try:
            playlist = serializer.save(
                owner_id=request.user.id,
                artwork_path=artwork_path,
            )
        except Exception:
            discard_uploaded_file(artwork_path)
            raise
        playlist = playlist_queryset_for_user(request.user).get(pk=playlist.pk)
        return Response(
            PlaylistSerializer(
                playlist,
                context={**self.get_serializer_context(), "include_media_urls": False},
            ).data,
            status=status.HTTP_201_CREATED,
        )


@extend_schema_view(
    get=extend_schema(summary="Get a playlist", responses=PlaylistSerializer),
    patch=extend_schema(
        summary="Update an owned playlist",
        request=PlaylistCreateSerializer,
        responses=PlaylistSerializer,
    ),
    delete=extend_schema(
        summary="Delete an owned playlist",
        responses={204: OpenApiResponse(description="Playlist deleted.")},
    ),
)
class PlaylistDetailView(APIView):
    permission_classes = [IsPlaylistUser]

    def get_playlist(self, request, playlist_id, owner_only=False):
        queryset = playlist_queryset_for_user(request.user)
        if owner_only:
            queryset = queryset.filter(owner_id=request.user.id)
        else:
            queryset = queryset.filter(
                Q(is_public=True) | Q(owner_id=request.user.id)
            )
        return get_object_or_404(queryset, id=playlist_id)

    def get(self, request, playlist_id):
        playlist = self.get_playlist(request, playlist_id)
        return Response(
            PlaylistSerializer(
                playlist, context={"include_media_urls": False}
            ).data
        )

    def patch(self, request, playlist_id):
        playlist = self.get_playlist(request, playlist_id, owner_only=True)
        serializer = PlaylistCreateSerializer(
            playlist, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        artwork_file = serializer.validated_data.pop("artwork_file", None)
        old_artwork_path = playlist.artwork_path
        new_artwork_path = (
            upload_media_file("artwork", request.user.id, artwork_file)
            if artwork_file
            else None
        )
        try:
            if new_artwork_path:
                serializer.save(artwork_path=new_artwork_path)
            else:
                serializer.save()
        except Exception:
            discard_uploaded_file(new_artwork_path)
            raise
        if new_artwork_path:
            remove_replaced_file(old_artwork_path)
        playlist = playlist_queryset_for_user(request.user).get(pk=playlist.pk)
        return Response(
            PlaylistSerializer(
                playlist, context={"include_media_urls": False}
            ).data
        )

    def delete(self, request, playlist_id):
        playlist = self.get_playlist(request, playlist_id, owner_only=True)
        media_paths = [playlist.artwork_path]
        media_paths.extend(
            playlist.tracks.exclude(audio_path="").values_list("audio_path", flat=True)
        )
        storage.delete_files(media_paths)
        playlist.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class PlaylistArtworkView(APIView):
    permission_classes = [IsPlaylistUser]

    @extend_schema(
        summary="Upload or replace playlist artwork",
        request=ArtworkUploadSerializer,
        responses=PlaylistSerializer,
    )
    def post(self, request, playlist_id):
        playlist = get_object_or_404(
            Playlist.objects.filter(owner_id=request.user.id), id=playlist_id
        )
        serializer = ArtworkUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        artwork_file = serializer.validated_data["artwork_file"]
        new_path = upload_media_file("artwork", request.user.id, artwork_file)
        old_path = playlist.artwork_path
        playlist.artwork_path = new_path
        try:
            playlist.save(update_fields=["artwork_path"])
        except Exception:
            discard_uploaded_file(new_path)
            raise
        remove_replaced_file(old_path)
        playlist = playlist_queryset_for_user(request.user).get(pk=playlist.pk)
        return Response(
            PlaylistSerializer(
                playlist, context={"include_media_urls": False}
            ).data
        )

    @extend_schema(
        summary="Remove playlist artwork",
        responses={204: OpenApiResponse(description="Artwork removed.")},
    )
    def delete(self, request, playlist_id):
        playlist = get_object_or_404(
            Playlist.objects.filter(owner_id=request.user.id), id=playlist_id
        )
        old_path = playlist.artwork_path
        playlist.artwork_path = ""
        playlist.save(update_fields=["artwork_path"])
        remove_replaced_file(old_path)
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema_view(
    get=extend_schema(
        summary="List playlist tracks",
        responses=TrackSerializer(many=True),
    ),
    post=extend_schema(
        summary="Add a track",
        request=TrackCreateSerializer,
        responses={201: TrackSerializer},
    ),
)
class PlaylistTrackListCreateView(APIView):
    permission_classes = [IsPlaylistUser]

    def get_playlist(self, request, playlist_id, owner_only=False):
        queryset = playlist_queryset_for_user(request.user)
        if owner_only:
            queryset = queryset.filter(owner_id=request.user.id)
        else:
            queryset = queryset.filter(
                Q(is_public=True) | Q(owner_id=request.user.id)
            )
        return get_object_or_404(queryset, id=playlist_id)

    def get(self, request, playlist_id):
        playlist = self.get_playlist(request, playlist_id)
        return Response(
            TrackSerializer(
                playlist.tracks.all(),
                many=True,
                context={"include_media_urls": True},
            ).data
        )

    def post(self, request, playlist_id):
        playlist = self.get_playlist(request, playlist_id, owner_only=True)
        serializer = TrackCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        audio_file = serializer.validated_data.pop("audio_file", None)
        audio_path = (
            upload_media_file("audio", request.user.id, audio_file)
            if audio_file
            else ""
        )
        last_position = playlist.tracks.order_by("-position").values_list(
            "position", flat=True
        ).first()
        position = serializer.validated_data.get(
            "position", last_position + 1 if last_position is not None else 0
        )
        try:
            with transaction.atomic():
                track = serializer.save(
                    playlist=playlist,
                    position=position,
                    audio_path=audio_path,
                )
        except IntegrityError as error:
            discard_uploaded_file(audio_path)
            raise ValidationError(
                {"position": "A track already uses this position."}
            ) from error
        except Exception:
            discard_uploaded_file(audio_path)
            raise
        return Response(
            TrackSerializer(
                track_queryset_for_user(request.user).get(pk=track.pk),
                context={"include_media_urls": True},
            ).data,
            status=status.HTTP_201_CREATED,
        )


@extend_schema_view(
    patch=extend_schema(
        summary="Update an owned track",
        request=TrackSerializer(partial=True),
        responses=TrackSerializer,
    ),
    delete=extend_schema(
        summary="Delete an owned track",
        responses={204: OpenApiResponse(description="Track deleted.")},
    ),
)
class TrackDetailView(APIView):
    permission_classes = [IsPlaylistUser]

    def get_track(self, request, track_id):
        return get_object_or_404(
            Track.objects.filter(playlist__owner_id=request.user.id), id=track_id
        )

    def patch(self, request, track_id):
        track = self.get_track(request, track_id)
        serializer = TrackSerializer(track, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        audio_file = serializer.validated_data.pop("audio_file", None)
        old_audio_path = track.audio_path
        new_audio_path = (
            upload_media_file("audio", request.user.id, audio_file)
            if audio_file
            else None
        )
        try:
            if new_audio_path:
                track = serializer.save(audio_path=new_audio_path)
            else:
                track = serializer.save()
        except Exception:
            discard_uploaded_file(new_audio_path)
            raise
        if new_audio_path:
            remove_replaced_file(old_audio_path)
        return Response(
            TrackSerializer(
                track_queryset_for_user(request.user).get(pk=track.pk),
                context={"include_media_urls": True},
            ).data
        )

    def delete(self, request, track_id):
        track = self.get_track(request, track_id)
        storage.delete_files([track.audio_path])
        track.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(
    summary="Record a track play after in-app playback",
    request=None,
    responses=TrackPlayResponseSerializer,
)
class TrackPlayView(APIView):
    permission_classes = [IsPlaylistUser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "track_play"

    def post(self, request, track_id):
        track = get_object_or_404(
            Track.objects.filter(
                Q(playlist__is_public=True) | Q(playlist__owner_id=request.user.id)
            ),
            id=track_id,
        )
        if not can_count_track_play(track):
            raise ValidationError(
                {"detail": "Play counts are available for uploaded or direct audio only."}
            )
        TrackPlay.objects.create(track=track)
        play_count = TrackPlay.objects.filter(track_id=track.pk).count()
        return Response({"play_count": play_count})


@extend_schema(
    summary="Like or unlike a visible track",
    request=None,
    responses=TrackLikeResponseSerializer,
)
class TrackLikeView(APIView):
    permission_classes = [IsPlaylistUser]
    serializer_class = TrackLikeResponseSerializer

    def get_track(self, request, track_id):
        return get_object_or_404(
            Track.objects.filter(
                Q(playlist__is_public=True) | Q(playlist__owner_id=request.user.id)
            ),
            id=track_id,
        )

    def get_response(self, track, user_id, response_status=status.HTTP_200_OK):
        return Response(
            {
                "like_count": TrackLike.objects.filter(track=track).count(),
                "is_liked": TrackLike.objects.filter(
                    track=track, user_id=user_id
                ).exists(),
            },
            status=response_status,
        )

    def post(self, request, track_id):
        track = self.get_track(request, track_id)
        _, created = TrackLike.objects.get_or_create(
            track=track, user_id=request.user.id
        )
        return self.get_response(
            track,
            request.user.id,
            status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def delete(self, request, track_id):
        track = self.get_track(request, track_id)
        TrackLike.objects.filter(track=track, user_id=request.user.id).delete()
        return self.get_response(track, request.user.id)


@extend_schema(
    summary="Reorder playlist tracks",
    request=ReorderTracksSerializer,
    responses=TrackSerializer(many=True),
)
class ReorderTracksView(APIView):
    permission_classes = [IsPlaylistUser]

    def patch(self, request, playlist_id):
        playlist = get_object_or_404(
            Playlist.objects.filter(owner_id=request.user.id), id=playlist_id
        )
        track_ids = request.data.get("track_ids") if isinstance(request.data, dict) else None
        if (
            not isinstance(track_ids, list)
            or any(not isinstance(track_id, str) for track_id in track_ids)
        ):
            raise ValidationError(
                {"track_ids": "Provide an ordered list of track UUIDs."}
            )
        try:
            normalized_ids = [str(serializers.UUIDField().run_validation(value)) for value in track_ids]
        except ValidationError as error:
            raise ValidationError({"track_ids": "Every item must be a track UUID."}) from error
        if len(normalized_ids) != len(set(normalized_ids)):
            raise ValidationError({"track_ids": "Track UUIDs must not be repeated."})

        tracks = list(playlist.tracks.all())
        track_by_id = {str(track.id): track for track in tracks}
        if len(normalized_ids) != len(tracks) or set(normalized_ids) != set(track_by_id):
            raise ValidationError(
                {"track_ids": "Include every playlist track exactly once."}
            )

        with transaction.atomic():
            temporary_position = max(
                (track.position for track in tracks), default=-1
            ) + len(tracks) + 1
            for index, track in enumerate(tracks):
                track.position = temporary_position + index
                track.save(update_fields=["position"])
            for index, track_id in enumerate(normalized_ids):
                track = track_by_id[track_id]
                track.position = index
                track.save(update_fields=["position"])
        tracks = track_queryset_for_user(request.user).filter(
            playlist_id=playlist.id
        ).order_by("position")
        return Response(TrackSerializer(tracks, many=True).data)


@extend_schema_view(
    post=extend_schema(
        summary="Follow a public playlist",
        responses={200: FollowResponseSerializer, 201: FollowResponseSerializer},
    ),
    delete=extend_schema(
        summary="Unfollow a public playlist",
        responses={204: OpenApiResponse(description="Playlist unfollowed.")},
    ),
)
class FollowPlaylistView(APIView):
    permission_classes = [IsPlaylistUser]
    serializer_class = FollowResponseSerializer

    def post(self, request, playlist_id):
        playlist = get_object_or_404(
            Playlist.objects.filter(is_public=True), id=playlist_id
        )
        _, created = PlaylistFollow.objects.get_or_create(
            playlist=playlist, user_id=request.user.id
        )
        return Response(
            {"following": True},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def delete(self, request, playlist_id):
        playlist = get_object_or_404(
            Playlist.objects.filter(is_public=True), id=playlist_id
        )
        PlaylistFollow.objects.filter(
            playlist=playlist, user_id=request.user.id
        ).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(summary="List the most-followed playlists")
class MostFollowedPlaylistsView(generics.ListAPIView):
    permission_classes = [IsPlaylistUser]
    serializer_class = PlaylistSerializer
    pagination_class = PlaylistPagination

    def get_queryset(self):
        return (
            playlist_queryset_for_user(self.request.user)
            .filter(Q(is_public=True) | Q(owner_id=self.request.user.id))
            .order_by("-follower_count", "name")
        )


@extend_schema(summary="List tracks ranked by in-app plays")
class MostPlayedTracksView(generics.ListAPIView):
    permission_classes = [IsPlaylistUser]
    serializer_class = MostPlayedTrackSerializer
    pagination_class = PlaylistPagination

    def get_queryset(self):
        return (
            track_queryset_for_user(self.request.user)
            .filter(play_count__gt=0)
            .filter(
                Q(playlist__is_public=True)
                | Q(playlist__owner_id=self.request.user.id)
            )
            .order_by("-play_count", "title", "id")
        )

    def get_serializer_context(self):
        return {
            **super().get_serializer_context(),
            "include_media_urls": True,
        }
