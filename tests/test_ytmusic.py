import asyncio
import json
import stat

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from ytmusic_mcp import auth, player, server

CURL = r"""curl 'https://music.youtube.com/youtubei/v1/browse?prettyPrint=false' \
  -H 'accept: */*' \
  -H 'authorization: SAPISIDHASH 1_abc' \
  -b 'SID=x; __Secure-3PAPISID=fake/value; NAME=it'\''s' \
  -H 'origin: https://music.youtube.com' \
  -H $'x-note: a\u0021b' \
  -H 'x-goog-authuser: 0' \
  --data-raw $'{"q":"it\'s -H \'evil: 1\'"}'"""


@pytest.fixture(autouse=True)
def auth_file(tmp_path, monkeypatch):
    path = tmp_path / "conf" / "browser.json"
    monkeypatch.setenv("YTMUSIC_AUTH_FILE", str(path))
    return path


def call(name, **args):
    async def run():
        async with Client(server.mcp) as client:
            return (await client.call_tool(name, args)).structured_content

    return asyncio.run(run())


def test_curl_to_headers():
    lines = auth.curl_to_headers(CURL).split("\n")
    assert "cookie: SID=x; __Secure-3PAPISID=fake/value; NAME=it's" in lines
    assert "x-note: a!b" in lines
    assert "x-goog-authuser: 0" in lines


def test_save_writes_private_file(auth_file, monkeypatch):
    monkeypatch.setattr(auth, "YTMusic", lambda content: None)
    auth.save(CURL)
    assert stat.S_IMODE(auth_file.stat().st_mode) == 0o600
    assert "__Secure-3PAPISID" in json.loads(auth_file.read_text())["cookie"]


def test_save_rejects_other_clipboard_text(auth_file):
    with pytest.raises(auth.AuthError):
        auth.save("hello")
    assert not auth_file.exists()


def test_library_without_auth_explains_how():
    with pytest.raises(ToolError, match="Not signed in"):
        call("list_playlists")


class FakeClient:
    def __init__(self):
        self.removed = None
        self.status = "STATUS_SUCCEEDED"

    def get_playlist(self, playlist_id, limit):
        ids = ["a", "b", "a", "c"]
        return {"tracks": [{"videoId": v, "setVideoId": f"s{i}"} for i, v in enumerate(ids)]}

    def remove_playlist_items(self, playlist_id, videos):
        self.removed = [v["setVideoId"] for v in videos]
        return self.status

    def get_library_playlists(self, limit):
        return [{"playlistId": f"PL{i}", "title": str(i)} for i in range(25)]  # ignores limit

    def add_playlist_items(self, playlist_id, video_ids, duplicates):
        return {"status": self.status}


@pytest.fixture
def fake(monkeypatch):
    client = FakeClient()
    monkeypatch.setattr(auth, "user_client", lambda: client)
    return client


def test_remove_tracks_only_removes_matches(fake):
    result = call("remove_tracks", playlist_id="PL1", video_ids=["a", "zzz"])
    assert fake.removed == ["s0", "s2"]
    assert result["not_found"] == ["zzz"]


def test_remove_tracks_without_matches_changes_nothing(fake):
    with pytest.raises(ToolError, match="None of those"):
        call("remove_tracks", playlist_id="PL1", video_ids=["zzz"])
    assert fake.removed is None


def test_list_playlists_respects_limit(fake):
    assert len(call("list_playlists", limit=2)["result"]) == 2


def test_unexpected_page_does_not_leak_the_response(fake, monkeypatch):
    def broken(*args, **kwargs):
        raise KeyError("raw response")

    monkeypatch.setattr(fake, "get_library_playlists", broken)
    with pytest.raises(ToolError, match="unexpected page") as error:
        call("list_playlists")
    assert "raw response" not in str(error.value)


def test_rejected_change_is_an_error(fake):
    fake.status = "STATUS_FAILED"
    with pytest.raises(ToolError, match="STATUS_FAILED"):
        call("add_tracks", playlist_id="PL1", video_ids=["a"])


def test_watch_url():
    assert player.watch_url("abc-_1") == "https://music.youtube.com/watch?v=abc-_1"
    assert player.watch_url(playlist_id="VLPL1").endswith("watch?list=PL1")
    for bad in ("a b", "a&x=1", "javascript:alert(1)"):
        with pytest.raises(player.PlayerError):
            player.watch_url(bad)


def test_times_come_from_the_page_clock():
    assert player._times("0:08 / 4:30") == (8, 270)
    assert player._times("1:02:03 / 2:06:34") == (3723, 7594)
    assert player._times("") == player._times(None) == player._times("Live") == (None, None)
