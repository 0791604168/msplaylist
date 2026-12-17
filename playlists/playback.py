from urllib.parse import quote, unquote, urlsplit


DIRECT_AUDIO_EXTENSIONS = {".aac", ".m4a", ".mp3", ".ogg", ".wav", ".webm"}


def is_direct_audio_url(value):
    if not value:
        return False
    parsed = urlsplit(value)
    return (
        parsed.scheme.lower() in {"http", "https"}
        and parsed.path.lower().rsplit(".", 1)[-1]
        in {extension[1:] for extension in DIRECT_AUDIO_EXTENSIONS}
    )


def audiomack_embed_url(value):
    if not value:
        return None
    parsed = urlsplit(value)
    if parsed.scheme.lower() != "https" or parsed.hostname not in {
        "audiomack.com",
        "www.audiomack.com",
    }:
        return None
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) != 3 or parts[1].lower() != "song":
        return None
    artist, _, title = parts
    if not artist or not title:
        return None
    artist = quote(unquote(artist), safe="")
    title = quote(unquote(title), safe="")
    return f"https://audiomack.com/embed/{artist}/song/{title}"


def track_playback_type(track):
    if track.audio_path:
        return "upload"
    if is_direct_audio_url(track.url):
        return "direct"
    if audiomack_embed_url(track.url):
        return "audiomack"
    return "external"


def can_count_track_play(track):
    return bool(track.audio_path or is_direct_audio_url(track.url))
