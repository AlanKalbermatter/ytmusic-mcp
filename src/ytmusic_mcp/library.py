"""Library, playlists and search, shared by the MCP tools and the web UI."""

from functools import wraps

import requests
from ytmusicapi.exceptions import YTMusicError

from . import auth


class LibraryError(Exception):
    """A request failed, with a message that is safe to show."""


def friendly(function):
    """Turn ytmusicapi's failures into LibraryError, without the raw response."""

    @wraps(function)
    def wrapper(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except YTMusicError as error:
            raise LibraryError(str(error)) from error
        except requests.RequestException as error:
            raise LibraryError("Could not reach YouTube Music.") from error
        except (KeyError, IndexError, TypeError) as error:
            # ytmusicapi fails like this, with the raw response in the message, on odd pages.
            raise LibraryError(
                "YouTube Music returned an unexpected page. The item may not exist or was "
                "created seconds ago (retry shortly); if it keeps failing, ytmusicapi may need "
                "an update."
            ) from error

    return wrapper


def any_client():
    return auth.user_client() if auth.auth_path().exists() else auth.public_client()


def track(item: dict) -> dict:
    album = item.get("album")
    result = {
        "video_id": item.get("videoId"),
        "title": item.get("title"),
        "artists": [a["name"] for a in item.get("artists") or [] if a.get("name")],
        "album": album.get("name") if isinstance(album, dict) else album,
        "duration": item.get("duration") or item.get("length"),
    }
    return {key: value for key, value in result.items() if value}


def thumbnail(item: dict, width: int) -> str | None:
    """The smallest image that is at least `width` wide, or the largest there is."""
    images = item.get("thumbnails") or item.get("thumbnail") or []
    if not isinstance(images, list) or not images:
        return None
    images = sorted(images, key=lambda image: image.get("width", 0))
    return next((i["url"] for i in images if i.get("width", 0) >= width), images[-1]["url"])


def check_status(response) -> None:
    status = response.get("status") if isinstance(response, dict) else response
    if "SUCCEEDED" not in str(status):
        raise LibraryError(f"YouTube Music did not accept the change: {status}")


@friendly
def search(query: str, kind: str = "songs", limit: int = 10) -> list[dict]:
    return auth.public_client().search(query, filter=kind, limit=limit)[:limit]


@friendly
def playlists(limit: int | None = None) -> list[dict]:
    found = auth.user_client().get_library_playlists(limit=limit)
    return found if limit is None else found[:limit]


@friendly
def playlist(playlist_id: str, limit: int | None = None) -> dict:
    found = any_client().get_playlist(playlist_id, limit=limit)
    if limit is not None:
        found["tracks"] = found["tracks"][:limit]
    return found


@friendly
def create(title: str, description: str = "", video_ids: list[str] | None = None,
           privacy: str = "PRIVATE") -> str:
    created = auth.user_client().create_playlist(
        title, description, privacy_status=privacy, video_ids=video_ids
    )
    if not isinstance(created, str):
        raise LibraryError("YouTube Music did not create the playlist.")
    return created


@friendly
def edit(playlist_id: str, title: str, description: str, privacy: str) -> None:
    check_status(auth.user_client().edit_playlist(
        playlist_id, title=title, description=description, privacyStatus=privacy
    ))


@friendly
def delete(playlist_id: str) -> None:
    response = auth.user_client().delete_playlist(playlist_id)
    # This endpoint answers with no status when it works.
    if isinstance(response, dict) and "status" not in response and "error" not in response:
        return
    check_status(response)


@friendly
def add(playlist_id: str, video_ids: list[str], duplicates: bool = False) -> None:
    if not video_ids:
        raise LibraryError("video_ids is empty.")
    check_status(
        auth.user_client().add_playlist_items(playlist_id, video_ids, duplicates=duplicates)
    )


@friendly
def remove_items(playlist_id: str, items: list[dict]) -> None:
    """Remove exact entries, each with videoId and setVideoId."""
    check_status(auth.user_client().remove_playlist_items(playlist_id, items))


@friendly
def remove_all_copies(playlist_id: str, video_ids: list[str]) -> list[dict]:
    tracks = auth.user_client().get_playlist(playlist_id, limit=None)["tracks"]
    matches = [t for t in tracks if t.get("videoId") in set(video_ids)]
    if not matches:
        raise LibraryError("None of those tracks are in the playlist.")
    remove_items(playlist_id, matches)
    return matches


@friendly
def liked(limit: int) -> list[dict]:
    return auth.user_client().get_liked_songs(limit=limit)["tracks"][:limit]


@friendly
def history() -> list[dict]:
    return auth.user_client().get_history()


@friendly
def radio(video_id: str, limit: int = 25) -> list[dict]:
    """YouTube's recommendations for one track, without the track itself."""
    found = any_client().get_watch_playlist(videoId=video_id, limit=limit + 1, radio=True)
    return [t for t in found["tracks"] if t.get("videoId") != video_id][:limit]


@friendly
def home() -> list[dict]:
    return auth.user_client().get_home(limit=8)
