from django.urls import path

from .views import (
    FollowPlaylistView,
    MostFollowedPlaylistsView,
    MostPlayedTracksView,
    PlaylistArtworkView,
    PlaylistDetailView,
    PlaylistListCreateView,
    PlaylistTrackListCreateView,
    ReorderTracksView,
    TrackDetailView,
    TrackLikeView,
    TrackPlayView,
)
from .auth_views import (
    CurrentUserAvatarView,
    CurrentUserView,
    LoginView,
    RegisterView,
)


urlpatterns = [
    path("auth/register/", RegisterView.as_view(), name="auth-register"),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/me/", CurrentUserView.as_view(), name="auth-me"),
    path(
        "auth/me/avatar/",
        CurrentUserAvatarView.as_view(),
        name="auth-me-avatar",
    ),
    path("playlists/", PlaylistListCreateView.as_view(), name="playlist-list"),
    path(
        "playlists/<uuid:playlist_id>/",
        PlaylistDetailView.as_view(),
        name="playlist-detail",
    ),
    path(
        "playlists/<uuid:playlist_id>/tracks/",
        PlaylistTrackListCreateView.as_view(),
        name="playlist-tracks",
    ),
    path(
        "playlists/<uuid:playlist_id>/artwork/",
        PlaylistArtworkView.as_view(),
        name="playlist-artwork",
    ),
    path(
        "playlists/<uuid:playlist_id>/tracks/reorder/",
        ReorderTracksView.as_view(),
        name="playlist-track-reorder",
    ),
    path("tracks/<uuid:track_id>/", TrackDetailView.as_view(), name="track-detail"),
    path(
        "tracks/<uuid:track_id>/play/",
        TrackPlayView.as_view(),
        name="track-play",
    ),
    path(
        "tracks/<uuid:track_id>/like/",
        TrackLikeView.as_view(),
        name="track-like",
    ),
    path(
        "playlists/<uuid:playlist_id>/follow/",
        FollowPlaylistView.as_view(),
        name="playlist-follow",
    ),
    path(
        "analytics/most-followed/",
        MostFollowedPlaylistsView.as_view(),
        name="most-followed-playlists",
    ),
    path(
        "analytics/most-played/",
        MostPlayedTracksView.as_view(),
        name="most-played-tracks",
    ),
]
