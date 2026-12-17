from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("playlists", "0003_appuser"),
    ]

    operations = [
        migrations.AddField(
            model_name="appuser",
            name="avatar_path",
            field=models.CharField(blank=True, max_length=1024),
        ),
        migrations.AddField(
            model_name="playlist",
            name="artwork_path",
            field=models.CharField(blank=True, max_length=1024),
        ),
        migrations.AddField(
            model_name="track",
            name="audio_path",
            field=models.CharField(blank=True, max_length=1024),
        ),
        migrations.AlterField(
            model_name="track",
            name="url",
            field=models.URLField(blank=True, max_length=2048, null=True),
        ),
    ]
