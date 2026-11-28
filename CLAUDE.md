# spot — notes for Claude

Terminal Spotify client (Python + Textual). README.md is for users, SPEC.md has
the design decisions. This repo is PUBLIC.

## Critical rules

- **No personal data in the repo, ever.** The Spotify client ID comes from
  `~/.config/spot/config.toml` (`client_id`) or `SPOT_CLIENT_ID`; tokens live in
  `~/.local/state/spot/`. Never hardcode IDs, tokens, emails, hostnames or home
  paths, and never commit them in tests, docs or examples (use placeholders).
- **Audio comes from the official Spotify app**, started hidden. librespot-based
  playback is refused by Spotify for some accounts (`audio key 0x0001`), so do
  not add a librespot backend.
- **Playback state comes from MPRIS** (`spot/mpris.py`). Never read it from the
  Web API `/me/player`: it can be frozen for the desktop device.
- Spotify Web API limits for development-mode apps: `/playlists/{id}/items` only
  works for playlists the user owns (`/tracks` is 403); liking uses `/me/library`;
  `/artists/{id}/top-tracks` and `related-artists` are 403 (top tracks come from
  search); `/artists/{id}/albums` rejects `limit` above 10.
  Some endpoints answer 200 with a non-JSON body (`Api.request` handles it).
- **Text must measure the same in Rich and the terminal**: pass every displayed
  name through `textfit.clean()` (joined emoji break borders in Alacritty).
- `q`, SIGTERM and crashes must pause the music and close the hidden app if spot
  started it.

## Testing

- Run headless with Textual's `app.run_test(size=(w, h))` + pilot; check panes,
  focus and layout at several sizes (e.g. 90x23, 90x48, 183x48, 183x23).
- `app.save_screenshot()` gives an SVG; render it to PNG (headless Chrome) to look
  at it. Put test scripts and screenshots outside the repo.
- Set `app.started_backend = False` before exiting a test so it does not close
  the user's Spotify app. Tests that play, like or queue touch the real account:
  say so and keep them minimal.

## Install / dev

```sh
python3 -m venv .venv && .venv/bin/pip install -e .
```

Commit messages in English, no Co-Authored-By trailers.
