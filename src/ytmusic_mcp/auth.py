"""Stores and loads the browser headers that ytmusicapi uses to act as the user.

The file holds session cookies, so it lives outside the repo with 0600 permissions,
and nothing in this module prints header values.
"""

import os
import re
from functools import lru_cache
from pathlib import Path

import ytmusicapi
from ytmusicapi import YTMusic

_CURL_OPTION = re.compile(
    r"(?:^|\s)(-H|--header|-b|--cookie)\s+(\$?)'((?:'\\''|\\.|[^'\\])*)'", re.DOTALL
)


class AuthError(Exception):
    """Credentials are missing or unusable."""


def auth_path() -> Path:
    override = os.environ.get("YTMUSIC_AUTH_FILE")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / "ytmusic-mcp" / "browser.json"


def curl_to_headers(text: str) -> str:
    """Turn Chrome's "Copy as cURL (bash)" into "name: value" lines."""
    lines = []
    for option, ansi, value in _CURL_OPTION.findall(text):
        value = value.replace("'\\''", "'")
        if ansi:
            value = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), value)
            value = value.replace("\\'", "'").replace("\\\\", "\\")
        lines.append(f"cookie: {value}" if option in ("-b", "--cookie") else value)
    return "\n".join(lines)


def save(raw: str) -> Path:
    """Validate copied headers (raw or cURL) and write them for ytmusicapi."""
    raw = raw.strip()
    headers = curl_to_headers(raw) if raw.startswith("curl ") else raw
    if "cookie" not in headers.lower():
        raise AuthError("There are no YouTube Music headers with a cookie in that text.")
    content = ytmusicapi.setup(headers_raw=headers)
    YTMusic(content)  # raises when the cookie or authorization is incomplete

    path = auth_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as file:
        os.fchmod(file.fileno(), 0o600)
        file.write(content)
    return path


def public_client() -> YTMusic:
    return YTMusic()


def user_client() -> YTMusic:
    path = auth_path()
    if not path.exists():
        raise AuthError(
            "Not signed in. In Chrome open music.youtube.com, DevTools > Network, filter "
            "'browse', right-click a POST request > Copy > Copy as cURL, then run "
            "`ytmusic-mcp auth`, which reads the clipboard. Do not paste the headers in the chat."
        )
    return _cached_client(str(path), path.stat().st_mtime_ns)


@lru_cache(maxsize=1)
def _cached_client(path: str, _modified: int) -> YTMusic:
    # A new client costs an extra request, so keep it until the file changes.
    return YTMusic(path)
