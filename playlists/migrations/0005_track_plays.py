import uuid

from django.db import migrations, models


FORWARD_SQL = """
ALTER TABLE playlists_trackplay ENABLE ROW LEVEL SECURITY;
ALTER TABLE playlists_trackplay FORCE ROW LEVEL SECURITY;
CREATE POLICY trackplay_read_access ON playlists_trackplay
    FOR SELECT USING (
        EXISTS (
            SELECT 1
            FROM playlists_track AS track
            JOIN playlists_playlist AS playlist ON playlist.id = track.playlist_id
            WHERE track.id = playlists_trackplay.track_id
              AND (playlist.is_public OR playlist.owner_id = public.current_playlist_user_id())
        )
    );
CREATE POLICY trackplay_create_access ON playlists_trackplay
    FOR INSERT WITH CHECK (
        EXISTS (
            SELECT 1
            FROM playlists_track AS track
            JOIN playlists_playlist AS playlist ON playlist.id = track.playlist_id
            WHERE track.id = playlists_trackplay.track_id
              AND (playlist.is_public OR playlist.owner_id = public.current_playlist_user_id())
        )
    );
"""

REVERSE_SQL = """
DROP POLICY IF EXISTS trackplay_create_access ON playlists_trackplay;
DROP POLICY IF EXISTS trackplay_read_access ON playlists_trackplay;
ALTER TABLE playlists_trackplay DISABLE ROW LEVEL SECURITY;
"""


def enable_track_play_rls(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(FORWARD_SQL)


def disable_track_play_rls(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(REVERSE_SQL)


class Migration(migrations.Migration):
    dependencies = [
        ("playlists", "0004_supabase_media"),
    ]

    operations = [
        migrations.CreateModel(
            name="TrackPlay",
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
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "track",
                    models.ForeignKey(
                        on_delete=models.deletion.CASCADE,
                        related_name="plays",
                        to="playlists.track",
                    ),
                ),
            ],
        ),
        migrations.RunPython(enable_track_play_rls, disable_track_play_rls),
    ]
