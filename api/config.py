"""
Centralized configuration module.

Contains all constants, default values, and configuration settings.
Uses dataclasses for type safety and organization.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Tuple

from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv())


# Type aliases
RGBColor = Tuple[int, int, int]
ColorPalette = list[RGBColor]


@dataclass(frozen=True)
class SpotifyConfig:
    """Spotify API configuration."""

    client_id: str = field(default_factory=lambda: os.getenv("SPOTIFY_CLIENT_ID", "").strip())
    client_secret: str = field(default_factory=lambda: os.getenv("SPOTIFY_SECRET_ID", "").strip())
    refresh_token: str = field(default_factory=lambda: os.getenv("SPOTIFY_REFRESH_TOKEN", "").strip())

    # API URLs
    token_url: str = "https://accounts.spotify.com/api/token"
    now_playing_url: str = "https://api.spotify.com/v1/me/player/currently-playing"
    recently_played_url: str = "https://api.spotify.com/v1/me/player/recently-played"

    def is_configured(self) -> bool:
        """Check if all required Spotify credentials are set."""
        return bool(self.client_id and self.client_secret and self.refresh_token)


@dataclass(frozen=True)
class LastFmConfig:
    """Last.fm API configuration."""

    api_key: str = field(default_factory=lambda: os.getenv("LAST_FM_API_KEY", ""))
    username: str = field(default_factory=lambda: os.getenv("LAST_FM_USERNAME", ""))

    # API URLs
    api_url: str = "https://ws.audioscrobbler.com/2.0/"
    deezer_search_url: str = "https://api.deezer.com/search"

    # Last.fm uses this hash for placeholder images (no real album art)
    placeholder_hash: str = "2a96cbd8b46e442fc41c2b86b821562f"

    def is_configured(self) -> bool:
        """Check if all required Last.fm credentials are set."""
        return bool(self.api_key and self.username)


@dataclass(frozen=True)
class ListenBrainzConfig:
    """ListenBrainz configuration. Reading a public profile needs only the username."""

    username: str = field(default_factory=lambda: os.getenv("LISTENBRAINZ_USERNAME", "").strip())

    # API URLs
    api_url: str = "https://api.listenbrainz.org/1"
    cover_art_url: str = "https://coverartarchive.org"
    deezer_search_url: str = "https://api.deezer.com/search"

    def is_configured(self) -> bool:
        """Check if the ListenBrainz username is set."""
        return bool(self.username)


# Valid background types
BACKGROUND_TYPES = frozenset({"color", "blur_dark", "blur_light"})


@dataclass(frozen=True)
class SVGConfig:
    """SVG widget configuration and defaults."""

    # Dimensions
    width: int = 540
    height: int = 135
    album_art_size: int = 121
    border_radius: int = 5

    # Widget container layout (injected into CSS via template variables)
    widget_padding_top: int = 7
    widget_padding_right: int = 8
    widget_padding_bottom: int = 7
    widget_padding_left: int = 7
    widget_border_width: int = 1
    art_content_gap: int = 7       # gap between album art and text/bars column

    # Equalizer bar area (spacer div that reserves space for SVG bar overlay)
    eq_spacer_height: int = 45
    eq_spacer_margin_top: int = 15

    # Spacing between song and artist
    artist_margin_top: int = 4

    # Equalizer bars (SVG rects)
    eq_bar_count: int = 80
    eq_bar_max_height: int = 45
    eq_bar_gap: int = 1

    # Estimated height of the content column (song + artist + eq spacer)
    # used to vertically centre the SVG bar rects.
    # song ~26 + artist_margin 4 + artist ~19 + eq_spacer_margin 6 + eq_spacer 25 = 80
    content_column_height: int = 95

    # Font sizes
    song_font_size: int = 22
    artist_font_size: int = 16

    # Default colors (hex without #)
    default_background: str = "181414"
    default_border: str = "181414"

    # Default background type: "color", "blur_dark", or "blur_light"
    default_background_type: str = "color"

    # Blur settings
    blur_amount: int = 20
    blur_dark_opacity: float = 0.7
    blur_light_opacity: float = 0.5

    # Default audio features (when not available from API)
    default_tempo: float = 120.0  # BPM
    default_energy: float = 0.6

    # Default color palettes (RGB tuples)
    default_bar_palette: ColorPalette = field(
        default_factory=lambda: [
            (75, 75, 75),
            (100, 100, 100),
            (125, 125, 125),
            (150, 150, 150),
        ]
    )
    default_song_palette: ColorPalette = field(
        default_factory=lambda: [
            (200, 200, 200),
            (150, 150, 150),
        ]
    )


@dataclass(frozen=True)
class CompactSVGConfig:
    """Configuration for compact widget mode."""

    # Dimensions
    width: int = 400
    height: int = 80
    album_art_size: int = 64
    border_radius: int = 5

    # Widget container layout
    widget_padding_top: int = 5
    widget_padding_right: int = 5
    widget_padding_bottom: int = 5
    widget_padding_left: int = 5
    widget_border_width: int = 1
    art_content_gap: int = 10

    # Equalizer bar area
    eq_spacer_height: int = 14
    eq_spacer_margin_top: int = 5

    # Spacing between song and artist
    artist_margin_top: int = -3

    # Equalizer bars
    eq_bar_count: int = 50
    eq_bar_max_height: int = 14
    eq_bar_gap: int = 1

    # Content column height (centering)
    # song ~19 + artist ~15 + margin 5 + spacer 14 = ~53
    content_column_height: int = 54

    # Font sizes
    song_font_size: int = 16
    artist_font_size: int = 13

    # Default colors (same as standard)
    default_background: str = "181414"
    default_border: str = "181414"
    default_background_type: str = "color"

    # Blur settings
    blur_amount: int = 10
    blur_dark_opacity: float = 0.7
    blur_light_opacity: float = 0.5

    # Audio features
    default_tempo: float = 120.0
    default_energy: float = 0.6

    # Palettes (same defaults)
    default_bar_palette: ColorPalette = field(
        default_factory=lambda: [
            (75, 75, 75),
            (100, 100, 100),
            (125, 125, 125),
            (150, 150, 150),
        ]
    )
    default_song_palette: ColorPalette = field(
        default_factory=lambda: [
            (200, 200, 200),
            (150, 150, 150),
        ]
    )

    # Placeholder image (base64 encoded PNG)
    placeholder_image: str = (
        "iVBORw0KGgoAAAANSUhEUgAAAGQAAABkCAIAAAD/gAIDAAAFvklEQVR42u3cP2/TWhQAcN+bm+v4"
        "un/kxHGJxNKJDPwRUjvxCbp2RGKu+mm6dOzQsQsDI98AMYBAVZBgqBA0rVxTO2rqxM71NcN5+OWF"
        "x1Pg2U2cnjtEapVUyi/3nHPtc1LSbrc1XNMtigSIhViIhViIhVhIgFiIhViIhViIhQSIhViIhViI"
        "hVhIgFiINevFFu8tEULGf0zTFLF+uZIkmbCb4Lu9WOMWaZoqpYQQhBDYUISQKIqUUrcRC1zgEWik"
        "lEmSKKXgl7Zt7+zs1Go1AOKcHx4efvz40TCM/0/GykKjaVpGkyRJmqaMMSGEZVmWZTmOY9t2s9m0"
        "bduyLNhWaZrqul6pVBYwZ/1MkyQJ6GiaRimt1Wqrq6uWZdm2bdv2nTt3HMcxTVMIASKgKaXMohJY"
        "FwFrPN1kNEoppRSllHMOG6fVajUajbW1NcuyVldXhRCMMUpp8mNFUZSJTKTzvFL7jLFABx4JIbqu"
        "A029Xnccx3Gcer1uWZYQQtd1Qkj25NFoFMfxOE2O9W4esQghWUytra01Go1WqwU0nHNKKewv2GjX"
        "19czoZk9FuwRIcTu7m69Xq9Wq5BushgMw3AihVFKb/sJ3jRNSulgMBjP63NFM0dYUKcopbOKqTJd"
        "SJfIaHEud7Lz518ffpFRzMpOwxirVCrZoXQ4HEJ03zqsn2kqlQqcSAkhQNPr9Xzf9zzP87yzs7Ph"
        "cPjs2TPTNCfuPSwgVpqm42fxjAZOXnEch2Ho+77v+91u9+zsLAiCXq8XhqGUEl67srJSXDZk88ME"
        "0QTbB06k19fX3759833fdV3XdS8vL33fD8MwjmOINXhytVrlnMMJrlqtLn7OYowNBgOIKdd1Ly4u"
        "PM+7vLy8uroajUZJkgANbDQhxPhOhAWBmeNl8zxipWnKOX/x4sWbN2+klIPBAG48VX4swzAmUlhe"
        "N/NKubMIIV+/fg2CYGlpaX5o5jcMOeeMMSj/eIL/jTqIWBo2WRELF2IhFmIhFmJpOHKklXrGCLF+"
        "2c2G5ivcGoSFWP/MHZRKKaMoIoRAyxrUer0e7qzJiOv3+41GY2Nj4969e81mc3l5OU3TOI5d1/3y"
        "5Qti/d3NTpJka2vryZMnMFoEfWxN00zTdBzn/v37w+EQxrVyvzJnJZKSUhqG8fTp0wcPHgwGA5iB"
        "GM/uo9Go0G4YK1HNUkptb28/evTI9324W3/DZZEWDQQVCubKspb97374lNIwDDc2NjY3N4MgYIzN"
        "pKHNSlGzoPfz8OFDKeUM+/5s/msW5PXl5eW7d++ORqOFwiqoZv3ZgTPfyTc2/zUL0ly/37+4uFhf"
        "X58yErNXeZ7HGMvlGEGLGBaFmtXr9bLm6PiE458l+CiKOp2OrutTvm2lVK1W+/z5s+u684hVXM1K"
        "09QwjFevXp2cnEwz9KGU4pyHYfjy5csc5+Bp7vMKRdQs+MthGB4dHQVBYJomTOhO7BfoyCqldF2n"
        "lD5//vzk5GT6zXhzWEXXLAirbre7t7d3fHxcq9VM04S+bNZzhF6/aZrn5+f7+/uvX79eWlrKsWvL"
        "cj9bFVezYMv0+/2Dg4N2u/348eP19fWVlRU4wUkp+/3+6enp+/fv3717F8exECLf/jbLMVJuoGYp"
        "pRhjjLEPHz50Oh3TNBuNBpzgoijyPO/q6ipJEsMwdF3PfRKA5Z7gO51Ou90eDodTBpcQ4tOnT67r"
        "GoYxTXKB58D8iJTy9PQUUAghjDH4OkZBs0c5J/gbq1mQyAkhnHPDMGArwUVocaMltOw1K/trNzBX"
        "UrFtO1+varUaBMHbt2+bzWar1QKFrGDBpKiu67qud7vdw8PD4+NjYC3BPbUi/l0wpRRmG8drFuf8"
        "X2tW9q3TW4qVXQzCVPp/1Kwibv6W737WDGtWWRsWGRCMXk/MF2sadqRLOwWJsw6IhViIhViIhQux"
        "EAuxEAuxEAsXYiEWYiEWYiEWLsRCrBmt741yRNQXnqhSAAAAAElFTkSuQmCC"
    )

    # Placeholder URL for random color palettes
    placeholder_url: str = "https://picsum.photos/300/300"


@dataclass(frozen=True)
class TemplateConfig:
    """Template configuration."""

    config_path: str = "api/templates.json"
    fallback_theme: str = "base.html.j2"
    default_theme: str = "dark"


# Validation utilities
HEX_COLOR_PATTERN = re.compile(r"^[0-9a-fA-F]{6}$")


def validate_hex_color(color: str, default: str) -> str:
    """
    Validate a hex color string (without #).

    Args:
        color: The color string to validate
        default: Default color to return if validation fails

    Returns:
        Valid hex color string (6 characters, 0-9 and a-f)
    """
    if color and HEX_COLOR_PATTERN.match(color):
        return color.lower()
    return default


def validate_background_type(bg_type: str, default: str) -> str:
    """
    Validate background type parameter.

    Args:
        bg_type: The background type to validate
        default: Default type to return if validation fails

    Returns:
        Valid background type string
    """
    if bg_type and bg_type.lower() in BACKGROUND_TYPES:
        return bg_type.lower()
    return default


# Global config instances (immutable)
spotify_config = SpotifyConfig()
lastfm_config = LastFmConfig()
listenbrainz_config = ListenBrainzConfig()
svg_config = SVGConfig()
compact_svg_config = CompactSVGConfig()
template_config = TemplateConfig()
