"""Local web UI. It acts on the user's account, so it only answers to this computer."""

import random
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import auth, library, player, taste

HOST, PORT = "127.0.0.1", 8765
STATIC = Path(__file__).parent / "static"
PRIVACY = ("PRIVATE", "UNLISTED", "PUBLIC")
# A custom header forces a CORS preflight, which is never granted: other sites cannot send it.
GUARD = "x-ytmusic-ui"


class BadRequest(Exception):
    pass


class LocalOnly:
    """Refuse other hosts (DNS rebinding) and changes that do not come from this page."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope["headers"]}
        host = headers.get("host", "").rsplit(":", 1)[0]
        safe = scope["method"] in ("GET", "HEAD") or headers.get(GUARD) == "1"
        if host not in ("127.0.0.1", "localhost") or not safe:
            return await JSONResponse({"error": "Forbidden"}, 403)(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                message["headers"] = [
                    *message["headers"],
                    (b"content-security-policy", b"default-src 'self'; img-src 'self' https: data:; "
                     b"frame-ancestors 'none'; base-uri 'none'; form-action 'none'"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"cache-control", b"no-store"),
                ]
            await send(message)

        await self.app(scope, receive, send_with_headers)


def _track(item: dict) -> dict:
    return {
        **library.track(item),
        "set_video_id": item.get("setVideoId"),
        "image": library.thumbnail(item, 60),
        "available": item.get("isAvailable", True),
    }


def _text(body: dict, name: str, limit: int, required: bool = False) -> str:
    value = body.get(name) or ""
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise BadRequest(f"Invalid {name}")
    return value.strip()


def _ids(body: dict) -> list[str]:
    ids = body.get("video_ids") or []
    if not isinstance(ids, list) or not all(isinstance(i, str) and i for i in ids):
        raise BadRequest("Invalid video_ids")
    return ids


def list_playlists(request, body):
    return [
        {
            "id": p["playlistId"], "title": p["title"], "count": p.get("count"),
            "owned": bool(p.get("owned")), "image": library.thumbnail(p, 60),
        }
        for p in library.playlists() if p.get("playlistId")
    ]


def get_playlist(request, body):
    playlist_id = request.path_params["id"]
    found = library.playlist(playlist_id)
    return {
        "id": playlist_id,
        "title": found.get("title"),
        "description": found.get("description") or "",
        "privacy": found.get("privacy"),
        "duration": found.get("duration"),
        "owned": bool(found.get("owned")),
        "image": library.thumbnail(found, 300),
        "tracks": [_track(t) for t in found["tracks"]],
    }


def create_playlist(request, body):
    created = library.create(_text(body, "title", 150, True), video_ids=_ids(body) or None)
    taste.clear_cache()
    return {"id": created}


def edit_playlist(request, body):
    if body.get("privacy") not in PRIVACY:
        raise BadRequest("Invalid privacy")
    library.edit(
        request.path_params["id"], _text(body, "title", 150, True),
        _text(body, "description", 5000), body["privacy"],
    )
    return {}


def delete_playlist(request, body):
    library.delete(request.path_params["id"])
    taste.clear_cache()
    return {}


def add_tracks(request, body):
    library.add(request.path_params["id"], _ids(body), duplicates=True)
    taste.clear_cache()
    return {}


def remove_track(request, body):
    item = {
        "videoId": _text(body, "video_id", 64, True),
        "setVideoId": _text(body, "set_video_id", 64, True),
    }
    library.remove_items(request.path_params["id"], [item])
    taste.clear_cache()
    return {}


def suggestions(request, body):
    tracks = library.playlist(request.path_params["id"], limit=200)["tracks"]
    ids = [t["videoId"] for t in tracks if t.get("videoId")]
    return taste.recommend(random.sample(ids, min(6, len(ids))), limit=20)


def search(request, body):
    query = request.query_params.get("q", "").strip()
    if not query:
        return []
    return [_track(t) for t in library.search(query, "songs", 15) if t.get("videoId")]


def player_state(request, body):
    return player.state()


def player_action(request, body):
    action = request.path_params["action"]
    if action == "open":
        return player.open_and_play(body.get("video_id"), body.get("playlist_id"))
    if action in ("play", "pause"):
        return player.set_playing(action == "play")
    if action in ("next", "previous"):
        return player.skip(action == "next")
    raise BadRequest("Unknown action")


def _api(function):
    async def endpoint(request):
        try:
            body = {}
            if request.method in ("POST", "PATCH"):
                try:
                    body = await request.json()
                except ValueError as error:
                    raise BadRequest("Invalid JSON") from error
                if not isinstance(body, dict):
                    raise BadRequest("Invalid JSON")
            return JSONResponse(await run_in_threadpool(function, request, body))
        except BadRequest as error:
            return JSONResponse({"error": str(error)}, 400)
        except auth.AuthError as error:
            return JSONResponse({"error": str(error), "code": "auth"}, 401)
        except player.PlayerError as error:
            return JSONResponse({"error": str(error), "code": "player"}, 409)
        except library.LibraryError as error:
            return JSONResponse({"error": str(error)}, 502)

    return endpoint


def _route(path, function, method="GET"):
    return Route(path, _api(function), methods=[method])


async def index(request):
    return FileResponse(STATIC / "index.html")


app = LocalOnly(Starlette(routes=[
    Route("/", index),
    _route("/api/playlists", list_playlists),
    _route("/api/playlists", create_playlist, "POST"),
    _route("/api/playlists/{id}", get_playlist),
    _route("/api/playlists/{id}", edit_playlist, "PATCH"),
    _route("/api/playlists/{id}", delete_playlist, "DELETE"),
    _route("/api/playlists/{id}/tracks", add_tracks, "POST"),
    _route("/api/playlists/{id}/remove", remove_track, "POST"),
    _route("/api/playlists/{id}/suggestions", suggestions),
    _route("/api/search", search),
    _route("/api/player", player_state),
    _route("/api/player/{action}", player_action, "POST"),
    Mount("/static", StaticFiles(directory=STATIC)),
]))


def serve(port: int = PORT) -> None:
    import uvicorn

    print(f"YouTube Music UI: http://{HOST}:{port}", flush=True)
    uvicorn.run(app, host=HOST, port=port, log_level="warning")
