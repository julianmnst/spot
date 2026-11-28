# spot

Spotify in the terminal, with the look of a classic MP3 player: the album cover
drawn with text characters, track info, progress, your library, search, queue
and synced lyrics.

spot is a terminal UI built with [Textual](https://textual.textualize.io/). It
does not play audio itself: it drives the **official Spotify desktop app**,
which it can start hidden in the background, and reads what is playing through
MPRIS (D-Bus). Browsing, search and the library go through the Spotify Web API.

## Why not librespot?

Clients such as ncspot or spotify-player play audio with librespot. Spotify
refuses audio keys to librespot for some accounts (`error audio key 0x0001`),
and then nothing plays. spot leaves playback to the official app, so it works
for every Premium account the desktop app works for.

## Features

- Now playing panel: cover art, title, artist, album and year, play state,
  shuffle, repeat, like, volume, position in the album or list, progress bar
- Six cover styles: `halfblocks`, `pixels`, `ascii`, `ascii-color`, `braille`,
  `braille-color`
- Library (Liked Songs, playlists, albums, artists), search, queue, like
- Album, artist and playlist pages with cover art and info
- Synced lyrics from [LRCLIB](https://lrclib.net)
- Responsive layout: from a single player panel in a small terminal to five
  panes on a full screen
- Vim keys and arrows
- Optional theme file to match your desktop colors

## Requirements

- Linux with a D-Bus session (MPRIS)
- The official Spotify desktop app (`spotify` in `PATH`, e.g. the snap), logged in
- Spotify Premium
- Python 3.12 or newer
- A terminal with true color support
- Optional: [Hyprland](https://hyprland.org/), to keep the Spotify window hidden
  in a special workspace (see below)

## Install

```sh
git clone https://github.com/matiasafur/spot.git
cd spot
python3 -m venv .venv
.venv/bin/pip install -e .
ln -s "$PWD/.venv/bin/spot" ~/.local/bin/spot
```

## Set up your Spotify app

spot uses your own Spotify app to talk to the Web API (free, no client secret
needed):

1. Open the [Spotify developer dashboard](https://developer.spotify.com/dashboard)
   and click **Create app**.
2. Set the redirect URI to `http://127.0.0.1:8989/login` (exactly this) and
   select **Web API**.
3. Copy the app's **Client ID** into `~/.config/spot/config.toml`:

   ```toml
   client_id = "your-client-id"
   ```

   or set the `SPOT_CLIENT_ID` environment variable.

The first time you run `spot` it opens your browser to log in. The token is
stored in `~/.local/state/spot/token.json`.

Apps in development mode only work for the Spotify accounts you add in the
dashboard (**User Management**); your own account works out of the box.

## Usage

```sh
spot
```

If the Spotify app is not running, spot starts it and closes it again when you
quit. Quitting with `q` pauses the music.

| Key | Action |
|---|---|
| `Space` | Play / pause |
| `n` `p` | Next / previous track |
| `,` `.` | Seek -10s / +10s |
| `+` `-` | Volume |
| `s` `r` | Shuffle / repeat |
| `f` | Like / unlike the current track |
| `/` | Search |
| `Enter` | Play track / open the album, artist or playlist page (cover, info and tracks); on a track in search results: details |
| `i` | Details of the selected item: cover, info and actions |
| `o` | Go to the album of the selected track (or of the current track) |
| `Backspace` `Esc` | Back |
| `a` | Add the selected track to the queue |
| `j` `k` / `↓` `↑` | Move in a list |
| `h` `l` / `Tab` | Switch pane |
| `1` `2` `3` `4` | Library / Tracks / Lyrics / Queue (shown alone if it does not fit) |
| `0` | Player only on/off |
| `c` | Next cover style |
| `q` | Quit |

### Layout

| Terminal size | Panes |
|---|---|
| more than 140 columns | Library, player, tracks, lyrics and queue |
| up to 140 columns, 36 rows or more | Player on top, tracks below |
| smaller | Player only |

## Configuration

`~/.config/spot/config.toml`:

```toml
client_id = "your-client-id"
cover_style = "halfblocks"   # halfblocks | pixels | ascii | ascii-color | braille | braille-color
```

Changes apply while spot is running.

### Colors

spot reads its colors from `~/.config/spot/theme.json` and reloads them when the
file changes, so a theme switcher script can write it. Hex colors without `#`:

```json
{"bg": "1f1f28", "fg": "dcd7ba", "muted": "727169", "inactive": "363646",
 "surface": "2a2a37", "a1": "7e9cd8", "a2": "957fb8", "green": "98bb6c",
 "yellow": "e6c384", "red": "e46876", "sel": "2d4f67"}
```

Without the file spot uses Kanagawa colors.

### Hyprland

spot moves the Spotify window to the `special:spotify` workspace. To keep it
from ever showing up or taking the focus, add to your Hyprland config:

```ini
windowrule = match:class ^(Spotify)$, workspace special:spotify silent
windowrule = match:class ^(Spotify)$, no_initial_focus on
windowrule = match:class ^(Spotify)$, suppress_event activate activatefocus fullscreen maximize
```

On other desktops spot still works; the Spotify window just stays wherever it opens.

A script that toggles spot from a key binding can use the PID in
`~/.local/state/spot/spot.pid`: sending `SIGTERM` makes spot quit cleanly.

## Limitations

These come from the Spotify Web API for apps in development mode:

- The track list of playlists you do not own is not available. They still play,
  and the player shows what is playing.
- An artist's top tracks endpoint is blocked; spot finds popular tracks with a
  search instead. Artist albums can only be fetched 10 at a time.
- The Web API player state is not used: it can be stale for the desktop app.
  Everything about the current track comes from MPRIS.

## License

[MIT](LICENSE)
