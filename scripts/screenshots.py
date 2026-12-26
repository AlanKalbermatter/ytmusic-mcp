"""Takes the screenshots in docs/images with an invented library. It never touches an account.

    uv run --with playwright playwright install webkit
    uv run --with playwright python scripts/screenshots.py
"""

import threading
import time
from pathlib import Path
from urllib.parse import quote, unquote

import uvicorn
from playwright.sync_api import sync_playwright

from ytmusic_mcp.web import app

PORT = 8799
OUT = Path(__file__).parent.parent / "docs" / "images"
COLORS = ["#d97757", "#5b7f95", "#8a6fae", "#c9a24b", "#4f8a6b", "#b4475f", "#3f5e8c", "#7d8f4e"]


def cover(seed: int) -> str:
    a, b = COLORS[seed % 8], COLORS[(seed + 3) % 8]
    x, y, r = 20 + seed * 37 % 60, 25 + seed * 53 % 50, 18 + seed * 11 % 22
    return "data:image/svg+xml," + quote(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" '
        f'height="100" fill="{a}"/><circle cx="{x}" cy="{y}" r="{r}" fill="{b}"/>'
        f'<path d="M0 {100 - r}L100 {y}V100H0z" fill="{b}" opacity=".55"/></svg>'
    )


def tracks(rows: str, offset: int) -> list[dict]:
    result = []
    for i, row in enumerate(rows.strip().split("\n")):
        title, artist, album, duration = (part.strip() for part in row.split("|"))
        result.append({
            "video_id": f"demo{offset + i}", "set_video_id": f"s{offset + i}", "title": title,
            "artists": [artist], "album": album, "duration": duration, "available": True,
            "image": cover(offset + i),
        })
    return result


SONGS = tracks("""
    Luces de ruta | Los Faroles | Kilómetro cero | 3:42
    Slow Harbor | Mira Voss | Tidal Letters | 4:18
    Paper Satellites | Northbound Club | Low Orbit | 3:27
    Vereda | Juana Trébol | Patio interno | 2:58
    Glass Garden | Ohm & Willow | Greenhouse | 5:06
    Después de la lluvia | Los Faroles | Kilómetro cero | 4:01
    Night Bus Home | The Quiet Hours | Last Stop | 3:35
    Copper Sky | Mira Voss | Tidal Letters | 3:49
""", 1)
FOUND = tracks("""
    Tidepool | Mira Voss | Tidal Letters | 3:12
    Window Seat | The Quiet Hours | Last Stop | 4:24
    Mapa sin nombre | Juana Trébol | Patio interno | 3:05
    Second Moon | Northbound Club | Low Orbit | 3:58
    Kites | Ohm & Willow | Greenhouse | 4:40
    Andén | Los Faroles | Kilómetro cero | 3:19
    Soft Machines | Delta Parade | Blueprints | 3:51
    Lantern | Ada Quill | Small Fires | 2:47
    Marea | Costa Norte | Marea | 4:09
""", 20)
NAMES = ["Domingo lento", "Para concentrarse", "Ruta 40", "Cooking", "Deep work", "Gym", "Acústico",
         "Viernes", "Lluvia", "Sunrise run", "Vinilos de papá", "Focus 2"]
PLAYLISTS = [{"id": "LM", "title": "Liked Music", "count": None, "owned": False, "image": None}] + [
    {"id": f"P{i}", "title": name, "count": str(8 + i * 7 % 40), "owned": True,
     "image": cover(i + 40)} for i, name in enumerate(NAMES)
]
DETAIL = {"id": "P0", "title": NAMES[0], "description": "Para no apurarse.", "privacy": "PRIVATE",
          "duration": None, "owned": True, "image": cover(40), "tracks": SONGS}
PLAYER = {"title": "Slow Harbor", "byline": "Mira Voss • Tidal Letters", "playing": True,
          "video_id": "demo2", "playlist_id": "P0", "position_seconds": 97, "duration_seconds": 258}


def answer(route) -> None:
    path = route.request.url.split("/api", 1)[1].split("?")[0]
    if path == "/playlists":
        route.fulfill(json=PLAYLISTS)
    elif path.startswith("/player"):
        route.fulfill(json=PLAYER)
    elif path == "/search" or path.endswith("/suggestions"):
        route.fulfill(json=FOUND)
    else:
        route.fulfill(json=DETAIL)


def main() -> None:
    server = uvicorn.Server(uvicorn.Config(app, port=PORT, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.webkit.launch()

        def page(width: int, height: int, scheme: str):
            context = browser.new_context(viewport={"width": width, "height": height},
                                          color_scheme=scheme, device_scale_factor=2)
            opened = context.new_page()
            opened.set_default_timeout(8000)
            # Every request, so nothing reaches YouTube.
            opened.route("**/api/**", answer)
            opened.route("https://**", lambda route: route.fulfill(
                content_type="image/svg+xml", body=unquote(cover(2).split(",", 1)[1])))
            opened.goto(f"http://127.0.0.1:{PORT}")
            opened.locator(".row", has_text=NAMES[0]).click()
            opened.locator("#page .track.current").wait_for()
            return opened

        def shoot(target, name: str) -> None:
            target.mouse.move(0, 0)
            target.wait_for_timeout(500)
            target.screenshot(path=OUT / f"{name}.png")

        dark = page(1080, 700, "dark")
        shoot(dark, "playlist")
        dark.get_by_role("button", name="Agregar temas").click()
        dark.locator("#sheet .track").first.wait_for()
        shoot(dark, "add-songs")

        light = page(1080, 700, "light")
        light.locator(".row", has_text="Buscar").click()
        light.get_by_label("Buscar en YouTube Music").fill("mira voss")
        light.locator("#page .track").first.wait_for()
        shoot(light, "search-light")

        shoot(page(390, 700, "dark"), "narrow")
        browser.close()
    server.should_exit = True


if __name__ == "__main__":
    main()
