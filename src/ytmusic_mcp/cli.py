"""Entry point: no arguments runs the MCP server, `ui` the web page, `auth` signs in."""

import subprocess
import sys

from ytmusicapi.exceptions import YTMusicError

from . import auth


def _auth() -> int:
    raw = subprocess.run(["pbpaste"], capture_output=True, text=True, check=True).stdout
    try:
        path = auth.save(raw)
        auth.user_client().get_library_playlists(limit=1)
    except (auth.AuthError, YTMusicError) as error:
        print(f"Sign-in failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:  # the message could carry header values
        print(f"Sign-in failed: {type(error).__name__}", file=sys.stderr)
        return 1
    subprocess.run(["pbcopy"], input="", text=True, check=True)
    print(f"Signed in. Saved to {path}, and the clipboard was cleared.")
    return 0


def main() -> None:
    if sys.argv[1:] == ["auth"]:
        sys.exit(_auth())
    if sys.argv[1:] == ["ui"]:
        from .web import serve

        return serve()
    if sys.argv[1:]:
        sys.exit("Usage: ytmusic-mcp [auth | ui]")
    from .server import mcp

    mcp.run(show_banner=False)
