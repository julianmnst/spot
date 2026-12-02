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
- **Playback state comes from the system**, behind `spot/player.py`: MPRIS on Linux
  (`spot/mpris.py`), Windows media controls on Windows **and WSL** (`spot/smtc.py`
  talks JSON lines to `spot/bridge.ps1`). Never read it from the
  Web API `/me/player`: it can be frozen for the desktop device.
- Spotify Web API limits for development-mode apps: `/playlists/{id}/items` only
  works for playlists the user owns (`/tracks` is 403); liking uses `/me/library`;
  `/artists/{id}/top-tracks` and `related-artists` are 403 (top tracks come from
  search); `/artists/{id}/albums` rejects `limit` above 10.
  Some endpoints answer 200 with a non-JSON body (`Api.request` handles it).
- **Text must measure the same in Rich and the terminal**: pass every displayed
  name through `textfit.clean()` (joined emoji break borders in Alacritty).
- `bridge.ps1` runs on Windows PowerShell 5.1: ASCII only, and mind its overloads
  (`[Math]::Max(0, 0.4)` is 0). When its stdin closes it stops the music; that is
  how crashes and closed terminals are handled on Windows.
- Windows reports no track id (`spot/resolve.py` finds it) and no volume (Web API).
- `[spotify] <defunct>` is not a running app: see `app_linux.pids`.
- Every problem the user can hit needs words and a fix on screen (`player.Problem`,
  `spot/setup.py`, `spot/doctor.py`), never a traceback.
- `q`, SIGTERM, SIGHUP and crashes must pause the music and close the hidden app if spot
  started it.

## Testing

- `uv run --extra test pytest`, on Linux/WSL and on Windows. The tests use fakes and
  temporary folders; the one that runs the real bridge only reads.
- Check layouts with `app.run_test(size=(w, h))` (e.g. 90x23, 90x48, 183x48, 183x23).
  Keep screenshots out of the repo.
- Trying it for real plays, likes or queues on a real account: say so and keep it minimal.

## Install / dev

`install.sh` / `install.ps1` install with uv. `SPOT_SOURCE=file:///path` installs a checkout.

Raise `__version__` with every push to master: installed copies compare it to offer the update.
Add what changed, in the user's words, to `spot/changelog.py` (shown with `w`; a test checks it).

Commit messages in English, no Co-Authored-By trailers.
