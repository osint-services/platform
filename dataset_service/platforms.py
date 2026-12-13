"""Normalize imported profile platforms to stable platform ids.

The ids for platforms with a live provider (``x``, ``instagram``) match the
provider ids in profile_search's social provider contract, so dataset records
and live lookups can be matched and filtered by the same value.
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

# id: (display name, label aliases, hosts). Aliases and hosts are lowercase.
KNOWN_PLATFORMS: dict[str, tuple[str, frozenset[str], frozenset[str]]] = {
    "x": (
        "X",
        frozenset({"x", "x.com", "twitter", "twitter.com", "x (twitter)", "twitter/x", "x/twitter"}),
        frozenset({"x.com", "www.x.com", "mobile.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"}),
    ),
    "instagram": (
        "Instagram",
        frozenset({"instagram", "instagram.com", "ig", "insta"}),
        frozenset({"instagram.com", "www.instagram.com", "m.instagram.com"}),
    ),
    "facebook": (
        "Facebook",
        frozenset({"facebook", "facebook.com", "fb"}),
        frozenset({"facebook.com", "www.facebook.com", "m.facebook.com"}),
    ),
    "threads": (
        "Threads",
        frozenset({"threads", "threads.net", "threads.com"}),
        frozenset({"threads.net", "www.threads.net", "threads.com", "www.threads.com"}),
    ),
    "tiktok": (
        "TikTok",
        frozenset({"tiktok", "tiktok.com"}),
        frozenset({"tiktok.com", "www.tiktok.com", "m.tiktok.com"}),
    ),
    "youtube": (
        "YouTube",
        frozenset({"youtube", "youtube.com", "yt"}),
        frozenset({"youtube.com", "www.youtube.com", "m.youtube.com"}),
    ),
    "linkedin": (
        "LinkedIn",
        frozenset({"linkedin", "linkedin.com"}),
        frozenset({"linkedin.com", "www.linkedin.com"}),
    ),
    "github": (
        "GitHub",
        frozenset({"github", "github.com"}),
        frozenset({"github.com", "www.github.com"}),
    ),
    "reddit": (
        "Reddit",
        frozenset({"reddit", "reddit.com"}),
        frozenset({"reddit.com", "www.reddit.com", "old.reddit.com"}),
    ),
    "bluesky": (
        "Bluesky",
        frozenset({"bluesky", "bsky", "bsky.app"}),
        frozenset({"bsky.app"}),
    ),
}

# Labels that say only that the platform is unknown.
PLACEHOLDER_LABELS = frozenset({"imported", "unknown", "other", "n/a", "none"})

ALIASES = {alias: platform_id for platform_id, (_, aliases, _) in KNOWN_PLATFORMS.items() for alias in aliases}
HOSTS = {host: platform_id for platform_id, (_, _, hosts) in KNOWN_PLATFORMS.items() for host in hosts}
MAX_PLATFORM_ID_LENGTH = 64


def platform_from_label(label: Any) -> str | None:
    """Return the platform id for a label, or None when it names no platform.

    Known names and aliases map to their id. Any other label becomes a
    lowercase slug, so unfamiliar platforms can still be filtered on.
    """
    if label is None:
        return None
    text = " ".join(str(label).split()).casefold()
    if not text or text in PLACEHOLDER_LABELS:
        return None
    if text in ALIASES:
        return ALIASES[text]
    slug = re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:MAX_PLATFORM_ID_LENGTH].strip("-")
    return slug or None


def platform_from_url(url: Any) -> str | None:
    """Return the id of a known platform that owns the URL's host."""
    if url is None:
        return None
    try:
        host = (urlparse(str(url).strip()).hostname or "").lower()
    except ValueError:
        return None
    return HOSTS.get(host)


def normalize_platform(label: Any, profile_url: Any = None) -> str | None:
    """Pick the platform id for an imported profile.

    A label that names a known platform wins. Otherwise a known profile URL
    host decides, and an unfamiliar label falls back to its slug.
    """
    from_label = platform_from_label(label)
    if from_label in KNOWN_PLATFORMS:
        return from_label
    return platform_from_url(profile_url) or from_label

