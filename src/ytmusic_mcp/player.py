"""Controls the music.youtube.com tab in Chrome through AppleScript."""

import json
import re
import subprocess
import time
from urllib.parse import urlencode

BASE = "https://music.youtube.com"
_ID = re.compile(r"^[A-Za-z0-9_-]+$")

# argv: action ("js", "open" or "open_new"), payload (JavaScript or URL).
# Everything variable goes in argv, so nothing is interpolated into the script.
_SCRIPT = """
on run argv
  set theAction to item 1 of argv
  set payload to item 2 of argv
  if application "Google Chrome" is not running then return "NO_CHROME"
  tell application "Google Chrome"
    repeat with w in windows
      repeat with t in tabs of w
        if URL of t starts with "https://music.youtube.com" then
          if theAction is "js" then return (execute t javascript payload)
          if theAction is "open" then
            set URL of t to payload
            return "OK"
          end if
        end if
      end repeat
    end repeat
    if theAction is "open_new" then
      if (count of windows) is 0 then make new window
      tell window 1 to make new tab with properties {URL:payload}
      return "OK"
    end if
  end tell
  return "NO_TAB"
end run
"""

_STATE_JS = """
(() => {
  const text = s => document.querySelector(s)?.textContent.trim().replace(/\\s+/g, ' ') || null;
  const v = document.querySelector('video');
  const q = new URLSearchParams(location.search);
  return JSON.stringify({
    title: text('ytmusic-player-bar .title'),
    byline: text('ytmusic-player-bar .byline'),
    playing: !!v && !v.paused && !v.ended,
    clock: text('ytmusic-player-bar .time-info'),
    video_id: q.get('v'),
    playlist_id: q.get('list')
  });
})()
"""

_CLICK_JS = """
(() => {
  const b = document.querySelector('ytmusic-player-bar %s');
  if (!b) return 'NO_BUTTON';
  b.click();
  return 'OK';
})()
"""

# YouTube Music can ask "Leave site?" while something plays, which would block the tab.
_ALLOW_LEAVING_JS = """
(() => {
  window.addEventListener('beforeunload', e => e.stopImmediatePropagation(), true);
  return 'OK';
})()
"""


class PlayerError(Exception):
    """The Chrome tab could not be controlled."""


def _chrome(action: str, payload: str) -> str:
    try:
        result = subprocess.run(
            ["osascript", "-", action, payload],
            input=_SCRIPT, capture_output=True, text=True, timeout=20,
        )
    except subprocess.TimeoutExpired as error:
        raise PlayerError(
            "Chrome did not answer. Check for an open dialog in the tab or a pending macOS "
            "permission prompt."
        ) from error
    if result.returncode != 0:
        message = result.stderr.strip()
        if "JavaScript through AppleScript is turned off" in message:
            raise PlayerError(
                "Enable it in Chrome: View > Developer > Allow JavaScript from Apple Events."
            )
        if "-1743" in message:
            raise PlayerError(
                "macOS blocked the control of Chrome. Allow it in System Settings > Privacy & "
                "Security > Automation."
            )
        raise PlayerError(message or "osascript failed")
    output = result.stdout.strip()
    if output == "NO_CHROME":
        raise PlayerError("Chrome is not running.")
    return output


def _js(code: str) -> str:
    output = _chrome("js", code)
    if output == "NO_TAB":
        raise PlayerError("There is no YouTube Music tab open. Play something first.")
    return output


def _times(clock: str | None) -> tuple[int | None, int | None]:
    """Position and duration from the page's "1:23 / 4:56".

    The video element cannot be used: songs that follow each other share one stream, so its
    time keeps adding up."""
    parts = [part.strip() for part in (clock or "").split("/")]
    if len(parts) != 2 or not all(re.fullmatch(r"\d+(:\d\d){1,2}", part) for part in parts):
        return None, None
    position, duration = (
        sum(int(n) * 60**i for i, n in enumerate(reversed(part.split(":")))) for part in parts
    )
    return position, duration


def state() -> dict:
    output = _js(_STATE_JS)
    try:
        current = json.loads(output)
    except json.JSONDecodeError as error:
        raise PlayerError("The YouTube Music tab is still loading.") from error
    current["position_seconds"], current["duration_seconds"] = _times(current.pop("clock", None))
    return current


def _wait(done, seconds: float = 5) -> dict:
    """Poll until done(state) holds. Returns the last state either way."""
    deadline = time.monotonic() + seconds
    current: dict = {}
    while True:
        try:
            current = state()
            if done(current):
                return current
        except PlayerError:
            if time.monotonic() >= deadline:
                raise
        if time.monotonic() >= deadline:
            return current
        time.sleep(0.4)


def _click(selector: str) -> None:
    if _js(_CLICK_JS % selector) != "OK":
        raise PlayerError("The player controls are not there. Play something first.")


def set_playing(playing: bool) -> dict:
    if state()["playing"] != playing:
        _click("#play-pause-button")
    return _wait(lambda s: s["playing"] == playing)


def skip(forward: bool) -> dict:
    before = state()
    _click(".next-button" if forward else ".previous-button")
    # "Previous" may restart the same track instead of changing it.
    return _wait(
        lambda s: s["title"] != before["title"]
        or (not forward and (s["position_seconds"] or 0) < (before["position_seconds"] or 0))
    )


def watch_url(video_id: str | None = None, playlist_id: str | None = None) -> str:
    params = {}
    if video_id:
        params["v"] = video_id
    if playlist_id:
        params["list"] = playlist_id.removeprefix("VL")
    if not params or not all(_ID.match(value) for value in params.values()):
        raise PlayerError("Invalid video or playlist id.")
    return f"{BASE}/watch?{urlencode(params)}"


def open_and_play(video_id: str | None = None, playlist_id: str | None = None) -> dict:
    url = watch_url(video_id, playlist_id)
    before = None
    if _chrome("js", _ALLOW_LEAVING_JS) == "NO_TAB":
        _chrome("open_new", url)
    else:
        before = state()
        _chrome("open", url)

    def started(s: dict) -> bool:
        if not (s["playing"] and s["title"]):
            return False
        if video_id:
            return s["video_id"] == video_id
        return s["playlist_id"] == playlist_id.removeprefix("VL") and (
            before is None or s["position_seconds"] != before["position_seconds"]
        )

    return _wait(started, seconds=15)
