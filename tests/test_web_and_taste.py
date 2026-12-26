import pytest
from starlette.testclient import TestClient

from ytmusic_mcp import library, player, taste, web

GUARD = {web.GUARD: "1"}


@pytest.fixture
def client():
    return TestClient(web.app, base_url="http://127.0.0.1:8765")


@pytest.fixture(autouse=True)
def clean_cache():
    taste.clear_cache()
    yield
    taste.clear_cache()


def song(video_id, title, artist, **extra):
    return {"videoId": video_id, "title": title, "artists": [{"name": artist}], **extra}


def test_page_and_assets_load(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200


def test_other_hosts_are_refused():
    assert TestClient(web.app, base_url="http://evil.example").get("/").status_code == 403


@pytest.mark.parametrize("method,path", [
    ("DELETE", "/api/playlists/PL1"), ("POST", "/api/playlists"), ("POST", "/api/player/next"),
])
def test_changes_from_other_sites_are_refused(client, monkeypatch, method, path):
    def never(*args, **kwargs):
        raise AssertionError("should not run")

    for module, name in ((library, "delete"), (library, "create"), (player, "skip")):
        monkeypatch.setattr(module, name, never)
    assert client.request(method, path).status_code == 403


def test_delete_and_remove_reach_the_right_item(client, monkeypatch):
    calls = []
    monkeypatch.setattr(library, "delete", lambda i: calls.append(("delete", i)))
    monkeypatch.setattr(library, "remove_items", lambda i, items: calls.append((i, items)))
    assert client.delete("/api/playlists/PL1", headers=GUARD).status_code == 200
    body = {"video_id": "a", "set_video_id": "s2"}
    assert client.post("/api/playlists/PL2/remove", json=body, headers=GUARD).status_code == 200
    assert calls == [("delete", "PL1"), ("PL2", [{"videoId": "a", "setVideoId": "s2"}])]


def test_bad_input_is_rejected(client):
    assert client.post("/api/playlists", json={"title": " "}, headers=GUARD).status_code == 400
    assert client.post("/api/playlists", content="x", headers=GUARD).status_code == 400
    bad = {"title": "a", "privacy": "OTHER"}
    assert client.patch("/api/playlists/PL1", json=bad, headers=GUARD).status_code == 400


def test_player_problem_is_reported(client, monkeypatch):
    def fail():
        raise player.PlayerError("Chrome is not running.")

    monkeypatch.setattr(player, "state", fail)
    response = client.get("/api/player")
    assert response.status_code == 409
    assert response.json()["code"] == "player"


@pytest.fixture
def listening(monkeypatch):
    radios = {
        "s1": [song("k1", "Known (Remastered)", "A"), song("n1", "One", "B"), song("n2", "Two", "C")],
        "s2": [song("n2b", "Two (Live)", "C"), song("n3", "Three", "C"), song("n4", "Four", "C")],
    }
    monkeypatch.setattr(library, "liked", lambda limit: [song("k0", "Known", "A")])
    monkeypatch.setattr(library, "history", lambda: [song("h1", "Heard", "A", played="Today")])
    monkeypatch.setattr(library, "playlists", lambda: [
        {"playlistId": "PL1", "title": "Mine", "owned": True},
        {"playlistId": "PL2", "title": "Broken", "owned": True},
        {"playlistId": "PL3", "title": "Followed"},
    ])

    def playlist(playlist_id, limit=None):
        if playlist_id == "PL2":
            raise library.LibraryError("nope")
        assert playlist_id == "PL1"
        return {"tracks": [song("p1", "Mine", "Z")]}

    monkeypatch.setattr(library, "playlist", playlist)
    monkeypatch.setattr(library, "radio", lambda seed, limit: radios[seed])


def test_recommend_ranks_agreement_and_skips_known(listening):
    found = taste.recommend(["s1", "s2"], per_artist=2)
    assert [t["title"] for t in found] == ["Two", "One", "Three"]
    assert found[0]["matched_seeds"] == 2


def test_recommend_can_include_known(listening):
    titles = [t["title"] for t in taste.recommend(["s1"], only_new=False)]
    assert "Known (Remastered)" in titles


def test_profile_survives_an_unreadable_playlist(listening):
    result = taste.profile()
    top = result["top_artists"][0]
    assert (top["artist"], top["likes"], top["recent_plays"]) == ("A", 1, 1)
    assert [p["title"] for p in result["playlists"]] == ["Mine"]
