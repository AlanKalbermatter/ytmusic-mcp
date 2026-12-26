# ytmusic-mcp

Let an AI agent run your YouTube Music: search, manage playlists, build new ones from your own
taste, and control what plays. It comes with a small local web page, so you can do the same by hand.

![A playlist open in the web page, with a song playing](docs/images/playlist.png)

It has three parts, and you can use any of them alone:

- **MCP server**: 18 tools for Claude Code or any other MCP client.
- **Web page**: browse and edit playlists, and choose what plays. Its interface is in Spanish.
- **Skill**: teaches the agent to make a playlist from what you listen to, without asking you to
  pick the songs.

## Guides

- **[For people](docs/USER_GUIDE.md)**: install it, connect your account, use the page.
- **[For agents](AGENTS.md)**: which tool to use when, and what to be careful with.

## Quick start

You need macOS, Google Chrome and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/AlanKalbermatter/ytmusic-mcp.git
cd ytmusic-mcp
uv sync
claude mcp add --scope user ytmusic -- "$(which uv)" run --directory "$PWD" ytmusic-mcp
uv run ytmusic-mcp ui    # http://127.0.0.1:8765
```

Searching works right away. Your library and playback need one step each, explained in the
[user guide](docs/USER_GUIDE.md#connect-your-account).

## Screenshots

| Add songs, with suggestions | Search, light mode | Narrow panel |
| --- | --- | --- |
| ![The sheet for adding songs](docs/images/add-songs.png) | ![Search results in light mode](docs/images/search-light.png) | ![The page in a narrow window](docs/images/narrow.png) |

The library in the screenshots is invented.

## How it works

- **Library and playlists** go through [ytmusicapi](https://github.com/sigma67/ytmusicapi), which
  imitates the YouTube Music web client.
- **Playback** happens in your own music.youtube.com tab in Chrome, controlled with AppleScript.
- **Recommendations** merge the radios YouTube generates for several of your songs. What more of
  them agree on comes first, and what you already have is left out.

## Limits

- This is an unofficial project, not affiliated with YouTube or Google. It does not use an official
  API, so it can stop working when YouTube Music changes.
- Playback only works on macOS with Google Chrome.
- Your session is stored on your computer and gives access to your Google account. Read
  [Privacy and safety](docs/USER_GUIDE.md#privacy-and-safety) before you connect it.

## Development

```sh
uv run pytest
```

The tests do not use the network or an account. `scripts/screenshots.py` retakes the screenshots.

## License

[MIT](LICENSE)
