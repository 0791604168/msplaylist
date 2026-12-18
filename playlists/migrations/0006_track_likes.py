import uuid

from django.db import migrations, models
import django.db.models.deletion


FORWARD_SQL = """
ALTER TABLE playlists_tracklike ENABLE ROW LEVEL SECURITY;
ALTER TABLE playlists_tracklike FORCE ROW LEVEL SECURITY;
CREATE POLICY tracklike_read_access ON playlists_tracklike
    FOR SELECT USING (
        user_id = public.current_playlist_user_id()
        OR EXISTS (
            SELECT 1
            FROM playlists_track AS track
            JOIN playlists_playlist AS playlist ON playlist.id = track.playlist_id
            WHERE track.id = playlists_tracklike.track_id
              AND (playlist.is_public OR playlist.owner_id = public.current_playlist_user_id())
        )
    );
CREATE POLICY tracklike_create_access ON playlists_tracklike
    FOR INSERT WITH CHECK (
        user_id = public.current_playlist_user_id()
        AND EXISTS (
            SELECT 1
            FROM playlists_track AS track
            JOIN playlists_playlist AS playlist ON playlist.id = track.playlist_id
            WHERE track.id = playlists_tracklike.track_id
              AND (playlist.is_public OR playlist.owner_id = public.current_playlist_user_id())
        )
    );
CREATE POLICY tracklike_delete_access ON playlists_tracklike
    FOR DELETE USING (user_id = public.current_playlist_user_id());
"""

REVERSE_SQL = """
DROP POLICY IF EXISTS tracklike_delete_access ON playlists_tracklike;
DROP POLICY IF EXISTS tracklike_create_access ON playlists_tracklike;
DROP POLICY IF EXISTS tracklike_read_access ON playlists_tracklike;
ALTER TABLE playlists_tracklike DISABLE ROW LEVEL SECURITY;
"""


def enable_track_like_rls(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(FORWARD_SQL)


def disable_track_like_rls(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(REVERSE_SQL)


class Migration(migrations.Migration):
    dependencies = [
        ("playlists", "0005_track_plays"),
    ]

    operations = [
        migrations.CreateModel(
            name="TrackLike",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("user_id", models.UUIDField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "track",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="likes",
                        to="playlists.track",
                    ),
                ),
            ],
        ),
        migrations.AddConstraint(
            model_name="tracklike",
            constraint=models.UniqueConstraint(
                fields=("track", "user_id"), name="unique_track_liker"
            ),
        ),
        migrations.RunPython(enable_track_like_rls, disable_track_like_rls),
    ]
