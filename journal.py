"""Daily personal music journal. Python 3.10+, standard library only."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, time as midnight, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote, urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

SG = ZoneInfo("Asia/Singapore")
LISTENBRAINZ = "https://api.listenbrainz.org/1"
PAGE_SIZE = 1000
MAX_PAGES = 10


class ServiceError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def secret(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ServiceError(f"Missing environment variable: {name}")
    return value


def request_json(service, url, *, params=None, data=None, headers=None, retries=2):
    """Never expose credential-bearing URLs or raw error responses in logs."""
    if params:
        url += "?" + urlencode(params)
    request = Request(
        url, data=data, headers={"User-Agent": "PersonalMusicJournal/1.0", **(headers or {})},
    )
    for attempt in range(retries + 1):
        try:
            with urlopen(request, timeout=25) as response:
                result = json.load(response)
            if not isinstance(result, dict):
                raise ServiceError(f"{service}: unexpected response format.")
            return result
        except HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                delay = exc.headers.get("Retry-After", "") if exc.headers else ""
                seconds = int(delay) if delay.isdigit() else 2 ** (attempt + 1)
                time.sleep(min(60, max(1, seconds)))
                continue
            raise ServiceError(f"{service}: HTTP {exc.code}. Check credentials, permissions and service status.", status=exc.code) from None
        except (URLError, TimeoutError, OSError) as exc:
            if attempt < retries:
                time.sleep(2 ** (attempt + 1))
                continue
            raise ServiceError(f"{service}: connection failed or timed out.") from None
        except (ValueError, UnicodeError):
            raise ServiceError(f"{service}: invalid response.") from None


@dataclass(frozen=True)
class Play:
    artist: str
    title: str
    timestamp: int
    track_url: str = ""
    album: str = ""
    cover_url: str = ""
    spotify_url: str = ""


def day_bounds(day: date) -> tuple[int, int]:
    start = datetime.combine(day, midnight.min, tzinfo=SG)
    end = start + timedelta(days=1)
    return int(start.timestamp()), int(end.timestamp())


def valid_mbid(value) -> str:
    return value.lower() if isinstance(value, str) and re.fullmatch(
        r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", value
    ) else ""


def spotify_url(value) -> str:
    """Normalize only direct Spotify track URLs; never require Spotify API credentials."""
    if not isinstance(value, str):
        return ""
    try:
        parsed = urlparse(value)
    except ValueError:
        return ""
    if parsed.scheme in ("http", "https") and parsed.netloc == "open.spotify.com":
        match = re.fullmatch(r"/track/([A-Za-z0-9]{22})/?", parsed.path)
        if match:
            return "https://open.spotify.com/track/" + match.group(1)
    return ""


def cover_from_metadata(mapping: dict, additional: dict) -> str:
    """Use the matched Cover Art Archive image, or a known release's front cover."""
    cover_release = valid_mbid(mapping.get("caa_release_mbid"))
    caa_id = mapping.get("caa_id")
    if cover_release and str(caa_id).isdigit() and int(caa_id) > 0:
        return f"https://coverartarchive.org/release/{cover_release}/{caa_id}-250.jpg"
    release = valid_mbid(additional.get("release_mbid")) or valid_mbid(mapping.get("release_mbid"))
    if release:
        return f"https://coverartarchive.org/release/{release}/front-250"
    return ""


def parse_play(item: dict, start: int, end: int) -> Play | None:
    if "listened_at" not in item:
        return None
    timestamp = int(item["listened_at"])
    if not start <= timestamp < end:
        return None
    meta = item.get("track_metadata", {})
    artist, title = meta.get("artist_name"), meta.get("track_name")
    if not isinstance(artist, str) or not artist.strip() or not isinstance(title, str) or not title.strip():
        raise ValueError("Missing track or artist metadata")
    additional = meta.get("additional_info") or {}
    mapping = meta.get("mbid_mapping") or {}
    album = meta.get("release_name") or ""
    recording = valid_mbid(additional.get("recording_mbid")) or valid_mbid(mapping.get("recording_mbid"))
    track_url = f"https://musicbrainz.org/recording/{recording}" if recording else ""
    link = spotify_url(additional.get("spotify_id")) or spotify_url(additional.get("origin_url"))
    if not link:
        for rel in mapping.get("url_rels") or []:
            if isinstance(rel, dict):
                link = spotify_url(rel.get("url"))
                if link:
                    break
    return Play(artist, title, timestamp, track_url, str(album),
                cover_from_metadata(mapping, additional), link)


def get_plays(day: date, username: str) -> list[Play]:
    """Bounded previous-day history, using the public ListenBrainz endpoint."""
    start, end = day_bounds(day)
    cutoff = end
    plays = []
    endpoint = f"{LISTENBRAINZ}/user/{quote(username, safe='')}/listens"
    for _ in range(MAX_PAGES):
        result = request_json("ListenBrainz", endpoint, params={"max_ts": cutoff, "count": PAGE_SIZE})
        try:
            rows = result["payload"]["listens"]
            if not isinstance(rows, list):
                raise ValueError("listens must be a list")
            if not rows:
                return plays
            times = [int(row["listened_at"]) for row in rows]
            if any(ts >= cutoff for ts in times) or times != sorted(times, reverse=True):
                raise ValueError("Unexpected cursor ordering")
            for row in rows:
                play = parse_play(row, start, end)
                if play:
                    plays.append(play)
        except (KeyError, TypeError, ValueError, AttributeError):
            raise ServiceError("ListenBrainz: unexpected history format; no partial report published.") from None
        oldest = times[-1]
        if oldest < start or len(rows) < PAGE_SIZE:
            return plays
        # max_ts is exclusive. Refuse suspect pages with an ambiguous boundary
        # rather than risk silently losing many identical-timestamp records.
        if len(times) > 1 and times[-2] == oldest:
            raise ServiceError("ListenBrainz: multiple listens share a page-boundary timestamp; cannot guarantee a complete report.")
        cutoff = oldest
    raise ServiceError("ListenBrainz: too many pages for one day; no partial report published.")


def normal(value: str) -> str:
    return " ".join(value.casefold().split())


def track_key(play: Play) -> tuple[str, str]:
    return normal(play.artist), normal(play.title)


def rank_plays(plays: list[Play]):
    tracks = Counter(track_key(play) for play in plays)
    artists = Counter(normal(play.artist) for play in plays)
    representatives = {}
    artist_names = {}
    for play in sorted(plays, key=lambda p: p.timestamp):
        representatives[track_key(play)] = play
        artist_names[normal(play.artist)] = play.artist
    ordered_tracks = sorted(tracks, key=lambda key: (-tracks[key], key))
    ordered_artists = sorted(artists, key=lambda key: (-artists[key], key))
    return tracks, artists, representatives, artist_names, ordered_tracks, ordered_artists


def cover_for_winner(winner: Play, plays: list[Play]) -> str:
    if winner.cover_url:
        return winner.cover_url
    for play in sorted(plays, key=lambda p: p.timestamp, reverse=True):
        if (track_key(play) == track_key(winner)
                and normal(play.album) == normal(winner.album) and play.cover_url):
            return play.cover_url
    return ""


def link_for_winner(winner: Play, plays: list[Play]) -> str:
    if winner.spotify_url:
        return winner.spotify_url
    for play in sorted(plays, key=lambda p: p.timestamp, reverse=True):
        if track_key(play) == track_key(winner) and play.spotify_url:
            return play.spotify_url
    return ""


def short(value: str, max_length=100) -> str:
    flat = " ".join(value.split())
    return flat if len(flat) <= max_length else flat[:max_length-1] + "…"


def make_message(day: date, plays: list[Play], top_n=5, link=None) -> str:
    header = f"🎧 Daily Music Journal | {day.strftime('%d %b %Y')}"
    if not plays:
        return header + "\n\nNo listening activity was recorded by ListenBrainz for this day."
    tracks, artists, reps, artist_names, ordered, artist_order = rank_plays(plays)
    top = ordered[0]
    winner = reps[top]
    max_plays = tracks[top]
    ties = sum(tracks[key] == max_plays for key in ordered)
    artist_top = artist_order[0]
    artist_ties = sum(artists[key] == artists[artist_top] for key in artist_order)
    lines = [
        header,
        "",
        "🏆 Most played song" + (f" (tied with {ties - 1} other track(s))" if ties > 1 else ""),
        f"{short(winner.title)} — {short(winner.artist)}",
        f"{max_plays} recorded play{'s' if max_plays != 1 else ''}",
        "",
        "🎵 Top tracks",
    ]
    for index, key in enumerate(ordered[:top_n], 1):
        p = reps[key]
        lines.append(f"{index}. {short(p.title)} — {short(p.artist)} · {tracks[key]}")
    lines += [
        "",
        "👤 Most played artist" + (f" (tied with {artist_ties - 1} other artist(s))" if artist_ties > 1 else ""),
        f"{short(artist_names[artist_top])} · {artists[artist_top]} plays",
        "",
        f"📊 Total recorded plays: {len(plays)}",
        f"🎶 Unique tracks: {len(tracks)}",
        f"🎤 Unique artists: {len(artists)}",
    ]
    if winner.track_url.startswith("https://musicbrainz.org/recording/"):
        lines += ["", "Track on MusicBrainz: " + winner.track_url]
    if link:
        lines += ["", "Listen on Spotify: " + link]
    lines += ["", "Source: ListenBrainz • Singapore time"]
    return "\n".join(lines)


def telegram_call(token: str, method: str, payload: dict, *, retries=0):
    url = f"https://api.telegram.org/bot{token}/{method}"
    result = request_json("Telegram", url, data=json.dumps(payload).encode(),
                          headers={"Content-Type": "application/json"}, retries=retries)
    if not result.get("ok"):
        raise ServiceError("Telegram rejected the request. Check the bot token and channel permissions.")
    return result.get("result")


def telegram_length(message: str) -> int:
    return len(message.encode("utf-16-le")) // 2


def publish_journal(token: str, chat_id: str, message: str, cover_url: str = "",
                    cover_caption: str = "") -> list[int]:
    """Post a photo + caption where possible, falling back safely to text."""
    ids = []
    if cover_url:
        photo_message = message + "\nArtwork: Cover Art Archive"
        fits = telegram_length(photo_message) <= 1024
        caption = photo_message if fits else cover_caption
        if telegram_length(caption) > 1024:
            raise ServiceError("Album cover caption exceeds Telegram's limit.")
        try:
            result = telegram_call(token, "sendPhoto", {
                "chat_id": chat_id, "photo": cover_url, "caption": caption,
            })
        except ServiceError as exc:
            # A definite bad request means no photo was delivered; a timeout may
            # already have delivered it, so do not automatically send a duplicate.
            if exc.status != 400:
                raise
            print("Telegram rejected the cover image; posting the journal as text.", file=sys.stderr)
        else:
            ids.append(result["message_id"])
            if fits:
                return ids
            print(f"Cover posted as message {ids[-1]}; posting the full report next.")
    result = telegram_call(token, "sendMessage", {
        "chat_id": chat_id, "text": message,
        "link_preview_options": {"is_disabled": True},
    })
    ids.append(result["message_id"])
    return ids


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, help="Report day YYYY-MM-DD (Singapore time); defaults to yesterday.")
    parser.add_argument("--dry-run", action="store_true", help="Print the journal without posting to Telegram.")
    args = parser.parse_args()
    today = datetime.now(SG).date()
    day = args.date or today - timedelta(days=1)
    if day >= today:
        parser.error("Choose a completed day, before today's Singapore date.")
    try:
        try:
            top_n = int(os.getenv("TOP_N") or "5")
        except ValueError:
            raise ServiceError("TOP_N must be a whole number from 1 to 10.") from None
        if not 1 <= top_n <= 10:
            raise ServiceError("TOP_N must be between 1 and 10.")
        plays = get_plays(day, secret("LISTENBRAINZ_USERNAME"))
        link = None
        cover_url = ""
        cover_caption = ""
        if plays:
            tracks, _, reps, _, ordered, _ = rank_plays(plays)
            winner = reps[ordered[0]]
            cover_url = cover_for_winner(winner, plays)
            cover_caption = (
                f"🎧 Daily Music Journal | {day.strftime('%d %b %Y')}\n"
                f"🏆 {short(winner.title)} — {short(winner.artist)}\n"
                f"{tracks[ordered[0]]} recorded plays\nAlbum artwork: Cover Art Archive"
            )
            link = link_for_winner(winner, plays)
        message = make_message(day, plays, top_n, link)
        # No Markdown parse mode: song titles containing punctuation are safe.
        if telegram_length(message) > 4096:
            raise ServiceError("Telegram message exceeds its length limit.")
        if args.dry_run:
            print(message)
            print("\nAlbum cover: " + (cover_url or "Unavailable (text-only report)"))
        else:
            token, chat_id = secret("TELEGRAM_BOT_TOKEN"), secret("TELEGRAM_CHAT_ID")
            ids = publish_journal(token, chat_id, message, cover_url, cover_caption)
            print(f"Posted report for {day.isoformat()}; Telegram message ID(s): {', '.join(map(str, ids))}.")
        return 0
    except ServiceError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
