---
name: music
description: Make YouTube Music playlists for the user from their own taste and YouTube's recommendations, and open the local playlist UI. Use when the user asks for a playlist, a mix, music for a moment or mood ("armame una playlist", "poneme algo para laburar", "recomendame música", "algo parecido a X"), asks what they listen to, or wants to see or manage their playlists ("abrí la música", "mostrame mis playlists").
---

# Music

Uses the `ytmusic` MCP tools. If they are missing, the session started before the server was
registered: say so and stop. If a tool answers "Not signed in", relay its instructions; never ask
for cookies or headers in the chat.

## Make a playlist

The user wants the finished playlist, not a proposal. Do not ask which songs or confirm the list.
Creating a private playlist when they asked for one needs no confirmation.

1. Read `~/.config/ytmusic-mcp/taste.md` if it exists. What the user said there beats the data.
2. Call `taste_profile`. Weigh `latest_likes` and `latest_plays` as current taste, and playlist
   counts as long-term taste. Playlist titles tell you which music they use for what.
3. Choose 5 to 8 seeds **that belong together** for this request (same mood, energy or scene).
   The user's taste spans unrelated genres; mixing them gives an incoherent list. With no theme in
   the request, pick one current cluster from the profile and say which one. For an artist or song
   that is not in the profile, get the id with `search`.
4. Call `recommend` with those seeds, asking for about 1.5 times the tracks you need. By default it
   leaves out what they already have. Use `only_new=false` when they want familiar music. For a
   half-familiar list, mix in tracks from the profile. `get_home` has YouTube's ready-made mixes
   (Discover Mix, My Supermix); read one with `get_playlist` when the user asks for discoveries.
5. Curate to about 25 tracks: drop what does not fit the request, fan uploads and near-duplicates;
   avoid the same artist twice in a row; order by energy. Only use video ids the tools returned.
6. Call `create_playlist` (private) with a short, specific title in the user's language, and a
   description naming the seeds. Pass all the ids in that call.
7. Answer briefly: the title and link, what it is based on, and three or four tracks worth noticing.
   Start playback only if they asked to listen; then use `play_playlist` and check `playing`.

To refresh a playlist, only touch one this skill made or one the user named. Never delete or
empty the user's own playlists.

## Learn

When the user states a lasting preference ("no me gusta el reggaetón", "para laburar, sin voces"),
add one line to `~/.config/ytmusic-mcp/taste.md`. Save only what they said, not guesses from
the data, and mention that you saved it.

## Open the UI

1. If `curl -s -o /dev/null http://127.0.0.1:8765/` fails, start it in the background. The
   repository is two folders above this file, once its symlink is resolved:
   `uv run --directory "$(dirname "$(readlink -f ~/.claude/skills/music/SKILL.md)")/../.." ytmusic-mcp ui`
2. Show `http://127.0.0.1:8765` in the session's browser panel if it has one, or with `open`.
