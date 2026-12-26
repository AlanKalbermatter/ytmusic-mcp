# User guide

For the person who listens to the music. If you are setting up an agent, also see
[AGENTS.md](../AGENTS.md).

- [Install](#install)
- [Connect your account](#connect-your-account)
- [Allow playback](#allow-playback)
- [Use the web page](#use-the-web-page)
- [Ask your agent](#ask-your-agent)
- [Privacy and safety](#privacy-and-safety)
- [When something fails](#when-something-fails)

## Install

You need macOS, Google Chrome and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/AlanKalbermatter/ytmusic-mcp.git
cd ytmusic-mcp
uv sync
```

To use it from Claude Code, register the server and install the skill. Run both from the
`ytmusic-mcp` folder, then start a new session:

```sh
claude mcp add --scope user ytmusic -- "$(which uv)" run --directory "$PWD" ytmusic-mcp
mkdir -p ~/.claude/skills && ln -s "$PWD/skills/music" ~/.claude/skills/music
```

## Connect your account

Searching works without this. Your playlists, likes and history need it.

1. Type this in a terminal, in the `ytmusic-mcp` folder, but **do not press Enter yet**:

   ```sh
   uv run ytmusic-mcp auth
   ```

2. In Chrome, open [music.youtube.com](https://music.youtube.com) signed in, then open
   **View > Developer > Developer Tools** and its **Network** tab.
3. Type `browse` in the filter. If the list is empty, reload the page.
4. Right-click a **POST** request and choose **Copy > Copy as cURL**.
5. Go back to the terminal and press Enter.

The command reads the clipboard, checks that the session works, saves it and clears the clipboard.
Copying anything else after step 4 replaces the request, which is why the command goes first.

> **Never paste that request in a chat, an issue or a message.** It contains the cookies of your
> Google account.

## Allow playback

Music plays in your YouTube Music tab in Chrome. Chrome has to allow it once:

1. Click the Chrome window that has YouTube Music.
2. In the macOS menu bar, at the top of the screen, choose
   **View > Developer > Allow JavaScript from Apple Events**. It is not in Chrome's ⋮ menu.

If you cannot find it, open **Help** in the same menu bar and search for `Apple Events`. The first
time, macOS may also ask whether your terminal can control Chrome.

This setting also applies to any other app that macOS lets control Chrome.

## Use the web page

```sh
uv run ytmusic-mcp ui
```

Open <http://127.0.0.1:8765>. It works while that command is running.

![A playlist open in the web page](images/playlist.png)

The interface is in Spanish. This is what each control does:

| To | Do this |
| --- | --- |
| Play a playlist | Open it and choose **Reproducir** |
| Play one song | Click it |
| Create a playlist | **+** next to **Playlists** |
| Add songs to a playlist | **Agregar temas**: suggestions show first, or type to search |
| Remove a song, or add it to another playlist | **…** at the end of its row |
| Rename, describe, change who can see it, or delete it | **…** next to **Agregar temas** |
| Find any song | **Buscar** in the sidebar |

![Adding songs, with suggestions for the playlist](images/add-songs.png)

**Keyboard:** the up and down arrows move through the sidebar, `/` filters playlists, and the space
bar pauses and resumes.

A song you removed can be added back from the notice that appears, but it goes to the end of the
playlist. Deleting a playlist cannot be undone.

## Ask your agent

In a new Claude Code session, ask in your own words:

- "Make me a playlist for working, no vocals."
- "Something like Babasónicos, but that I don't have yet."
- "What have I been listening to lately?"
- "Play my Friday playlist."
- "Open my music." This starts the web page.

The agent looks at your likes, history and playlists, picks songs of yours that fit the request, and
asks YouTube what goes with them. It creates the playlist as private and does not ask you to approve
the list. If you tell it a lasting preference, such as "no reggaetón", it keeps it in
`~/.config/ytmusic-mcp/taste.md`, which you can edit.

## Privacy and safety

- **Your session** is saved in `~/.config/ytmusic-mcp/browser.json`, readable only by your macOS
  user. Anyone with that file can act as you on YouTube Music, and maybe on other Google services.
  Do not share it, sync it or commit it.
- **To disconnect**, sign out of that browser session in your Google account and delete the file.
- **The web page** only listens on your computer, and refuses changes that other sites request.
- **What your agent reads**, such as your likes and playlists, goes to the AI provider you use, like
  the rest of the conversation.
- **It is unofficial.** Automating an account this way may go against YouTube's terms. Use it at your
  own risk.

## When something fails

| You see | Do this |
| --- | --- |
| "There are no YouTube Music headers with a cookie in that text" | The clipboard had something else. Copy the request again and run `auth` without copying anything in between |
| "Not signed in", or your library stops loading | Repeat [Connect your account](#connect-your-account) |
| "Falta un permiso de Chrome" | Follow [Allow playback](#allow-playback) |
| "Chrome está cerrado" | Open Chrome |
| A song opens but does not start | Press play once in the Chrome tab |
| A playlist you just created does not load | Wait a few seconds: YouTube takes a moment to publish it |
| Everything fails at once | YouTube Music may have changed. Run `uv lock --upgrade-package ytmusicapi && uv sync` |
