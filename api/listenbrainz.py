"""
ListenBrainz integration module.

ListenBrainz (https://listenbrainz.org) is a free, open-source listening-history service run by
the non-profit MetaBrainz Foundation. Reading a user's public "playing now" and recent listens
needs NO API key and NO token — only the username — so there is nothing secret to configure
and nothing to pay for.

Requires one environment variable:
    - LISTENBRAINZ_USERNAME: the ListenBrainz username (the profile must be public, the default)

Listens get into ListenBrainz from any free scrobbler (browser extension, desktop player,
Spotify import, ...), independent of any music subscription.
"""

from __future__ import annotations

from typing import Any, Optional
from urllib.parse import quote

import requests

from .config import listenbrainz_config
from .exceptions import APIError, NoTracksError
from .lastfm import DEFAULT_AUDIO_FEATURES


def is_configured() -> bool:
    """True when LISTENBRAINZ_USERNAME is set."""
    return listenbrainz_config.is_configured()


def _api_get(path: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """GET a ListenBrainz API endpoint (public data, no authentication)."""
    url = f"{listenbrainz_config.api_url}{path}"
    try:
        response = requests.get(url, params=params, timeout=10)
    except requests.RequestException as e:
        raise APIError("ListenBrainz", 0, str(e)) from e

    if response.status_code == 404:
        raise APIError("ListenBrainz", 404, f"user '{listenbrainz_config.username}' not found")
    if not response.ok:
        raise APIError("ListenBrainz", response.status_code, response.text[:200])
    return response.json()


def _fetch_album_art_from_deezer(artist_name: str, track_name: str) -> str:
    """Free, key-less cover-art fallback when MusicBrainz has no artwork for the release."""
    if not artist_name or not track_name:
        return ""
    for query in (f'artist:"{artist_name}" track:"{track_name}"', f"{artist_name} {track_name}"):
        try:
            response = requests.get(
                listenbrainz_config.deezer_search_url,
                params={"q": query, "limit": 1},
                timeout=5,
            )
            if response.ok:
                tracks = response.json().get("data", [])
                if tracks:
                    cover = tracks[0].get("album", {}).get("cover_big")
                    if cover:
                        return cover
        except requests.RequestException:
            return ""
    return ""


def _cover_art_url(mapping: dict[str, Any], additional: dict[str, Any]) -> str:
    """Cover Art Archive URL for the listen's release, if MusicBrainz knows it."""
    base = listenbrainz_config.cover_art_url
    release_mbid = mapping.get("caa_release_mbid")
    caa_id = mapping.get("caa_id")
    if release_mbid and caa_id:
        return f"{base}/release/{release_mbid}/{caa_id}-500.jpg"
    release_mbid = mapping.get("release_mbid") or additional.get("release_mbid")
    if release_mbid:
        return f"{base}/release/{release_mbid}/front-500"
    return ""


def _extract_track(listen: dict[str, Any], is_playing: bool) -> dict[str, Any]:
    """Normalise one ListenBrainz listen into the widget's track dictionary."""
    meta = listen.get("track_metadata", {}) or {}
    additional = meta.get("additional_info", {}) or {}
    mapping = meta.get("mbid_mapping", {}) or {}

    artist_name = meta.get("artist_name") or "Unknown Artist"
    track_name = meta.get("track_name") or "Unknown Track"
    album_name = meta.get("release_name") or "Unknown Album"

    album_art_url = _cover_art_url(mapping, additional) or _fetch_album_art_from_deezer(artist_name, track_name)

    # Prefer a direct link to where it was played, then MusicBrainz, then the listener's profile.
    recording_mbid = mapping.get("recording_mbid") or additional.get("recording_mbid")
    track_url = (
        additional.get("origin_url")
        or (f"https://musicbrainz.org/recording/{recording_mbid}" if recording_mbid else "")
        or f"https://listenbrainz.org/user/{quote(listenbrainz_config.username)}/"
    )
    artist_mbids = mapping.get("artist_mbids") or additional.get("artist_mbids") or []
    artist_url = f"https://musicbrainz.org/artist/{artist_mbids[0]}" if artist_mbids else ""

    return {
        "is_playing": is_playing,
        "track_name": track_name,
        "artist_name": artist_name,
        "album_name": album_name,
        "album_art_url": album_art_url,
        "track_url": track_url,
        "artist_url": artist_url,
        "audio_features": DEFAULT_AUDIO_FEATURES.copy(),
    }


def get_now_playing() -> dict[str, Any]:
    """
    Get the currently playing track from ListenBrainz, or the most recent listen if nothing
    is playing right now.

    Raises:
        NoTracksError: if the user has no listens at all
        APIError: if the API request fails or the user does not exist
    """
    user = quote(listenbrainz_config.username)

    playing = _api_get(f"/user/{user}/playing-now").get("payload", {}).get("listens", [])
    if playing:
        return _extract_track(playing[0], is_playing=True)

    recent = _api_get(f"/user/{user}/listens", {"count": 1}).get("payload", {}).get("listens", [])
    if not recent:
        raise NoTracksError("ListenBrainz")
    return _extract_track(recent[0], is_playing=False)
