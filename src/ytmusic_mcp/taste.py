"""What the user listens to, and recommendations built from YouTube's own radios."""

import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

from . import library

MAX_PLAYLISTS = 40
MAX_SEEDS = 10
_CACHE_SECONDS = 600
_cache: dict = {}


def _key(item: dict) -> tuple[str, str]:
    """Same song across remasters, live versions and videos."""
    title = re.sub(r"[(\[].*?[)\]]", "", item.get("title") or "").lower()
    artists = item.get("artists") or [{}]
    return " ".join(re.findall(r"\w+", title)), (artists[0].get("name") or "").lower()


def _collect() -> dict:
    """Likes, history and the tracks of the user's own playlists. Cached for ten minutes."""
    if _cache and time.monotonic() - _cache["at"] < _CACHE_SECONDS:
        return _cache["data"]

    def tracks_of(playlist: dict) -> list[dict]:
        try:
            return library.playlist(playlist["playlistId"], limit=200)["tracks"]
        except library.LibraryError:
            return []  # one unreadable playlist should not hide the rest

    with ThreadPoolExecutor(8) as pool:
        liked = pool.submit(library.liked, 300)
        history = pool.submit(library.history)
        owned = [p for p in library.playlists() if p.get("owned") and p.get("playlistId")]
        owned = owned[:MAX_PLAYLISTS]
        tracks = list(pool.map(tracks_of, owned))
        data = {
            "liked": liked.result(),
            "history": history.result(),
            "playlists": list(zip(owned, tracks)),
        }
    _cache.update(at=time.monotonic(), data=data)
    return data


def clear_cache() -> None:
    _cache.clear()


def profile() -> dict:
    data = _collect()
    sources = {
        "likes": data["liked"],
        "recent_plays": data["history"],
        "in_playlists": [t for _, tracks in data["playlists"] for t in tracks],
    }
    weights = {"likes": 2, "recent_plays": 2, "in_playlists": 1}
    counts = {name: Counter() for name in sources}
    examples: dict[str, dict] = defaultdict(dict)
    for name, tracks in sources.items():
        for item in tracks:
            for artist in (item.get("artists") or [])[:1]:
                if not artist.get("name"):
                    continue
                counts[name][artist["name"]] += 1
                if item.get("videoId") and len(examples[artist["name"]]) < 3:
                    examples[artist["name"]].setdefault(_key(item), item)
    scores = Counter()
    for name, counter in counts.items():
        for artist, amount in counter.items():
            scores[artist] += amount * weights[name]

    return {
        "top_artists": [
            {
                "artist": artist,
                **{name: counts[name][artist] for name in sources if counts[name][artist]},
                "tracks": [
                    {"video_id": t["videoId"], "title": t["title"]}
                    for t in examples[artist].values()
                ],
            }
            for artist, _ in scores.most_common(40)
        ],
        "latest_likes": [library.track(t) for t in data["liked"][:25]],
        "latest_plays": [
            {**library.track(t), "played": t.get("played")} for t in data["history"][:25]
        ],
        "playlists": [
            {
                "playlist_id": p["playlistId"],
                "title": p["title"],
                "count": len(tracks),
                "top_artists": [
                    name for name, _ in Counter(
                        t["artists"][0]["name"] for t in tracks
                        if t.get("artists") and t["artists"][0].get("name")
                    ).most_common(3)
                ],
            }
            for p, tracks in data["playlists"] if tracks
        ],
    }


def recommend(seeds: list[str], limit: int = 30, per_artist: int = 2,
              only_new: bool = True) -> list[dict]:
    """Merge the radios of several tracks. What more seeds agree on comes first."""
    seeds = list(dict.fromkeys(seeds))[:MAX_SEEDS]
    if not seeds:
        raise library.LibraryError("Give at least one seed video_id.")

    known_ids, known_keys = set(seeds), set()
    if only_new:
        data = _collect()
        everything = data["liked"] + data["history"]
        for _, tracks in data["playlists"]:
            everything += tracks
        known_ids |= {t.get("videoId") for t in everything}
        known_keys = {_key(t) for t in everything}

    def radio(seed: str) -> list[dict]:
        try:
            return library.radio(seed, 50)
        except library.LibraryError:
            return []

    with ThreadPoolExecutor(6) as pool:
        radios = list(pool.map(radio, seeds))
    if not any(radios):
        raise library.LibraryError("YouTube Music gave no recommendations for those tracks.")

    scores: Counter = Counter()
    matched: dict = defaultdict(set)
    items: dict = {}
    for seed, tracks in zip(seeds, radios):
        for rank, item in enumerate(tracks):
            key = _key(item)
            if not item.get("videoId") or item["videoId"] in known_ids or key in known_keys:
                continue
            if seed in matched[key]:
                continue
            items.setdefault(key, item)
            matched[key].add(seed)
            # Fan uploads stay, but below official releases.
            weight = 0.5 if item.get("videoType") == "MUSIC_VIDEO_TYPE_UGC" else 1
            scores[key] += weight * (1 + 1 / (rank + 5))

    chosen, by_artist = [], Counter()
    for key, _ in scores.most_common():
        if by_artist[key[1]] >= per_artist:
            continue
        by_artist[key[1]] += 1
        chosen.append({**library.track(items[key]), "matched_seeds": len(matched[key]),
                       "image": library.thumbnail(items[key], 60)})
        if len(chosen) == limit:
            break
    return chosen
