# spot

Spotify in the terminal, with the look of a classic MP3 player: the album cover
drawn with text characters, track info, progress, your library, search, queue
and synced lyrics.

Runs on **Windows**, **WSL** and **Linux**. spot is a terminal UI built with
[Textual](https://textual.textualize.io/). It does not play audio itself: it
drives the **official Spotify desktop app**, which it starts out of sight, and
shows what is playing. Browsing, search and the library go through the Spotify
Web API.

## Install

**Windows** (PowerShell):

```powershell
irm https://raw.githubusercontent.com/julianmnst/spot/master/install.ps1 | iex
```

**WSL and Linux**:

```sh
curl -fsSL https://raw.githubusercontent.com/julianmnst/spot/master/install.sh | sh
```

No admin rights or sudo, and no Python needed. spot then starts and guides you
through the rest: it finds the Spotify app, gets you a free Client ID and logs
you in. From then on:

```sh
spot
```

Something not working? `spot doctor` checks everything and says how to fix it.
To remove it: `uv tool uninstall spot`.

**Asking an AI agent to install it?** The agent runs the line above for your
system, then `spot doctor`. A missing Client ID or login is expected at that
point: open a terminal yourself, run `spot`, and follow the setup on screen. It
needs your browser and your Spotify account, so an agent cannot do it for you.
macOS is not supported.

You need Spotify Premium, the Spotify desktop app, and a terminal with true
color (Windows Terminal has it).

| Where spot runs | Spotify app it uses |
|---|---|
| Windows | the one on Windows |
| WSL | the one on Windows: nothing to install in WSL |
| Linux | the one on Linux (snap, package or flatpak) |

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
- Synced lyrics from [LRCLIB](https://lrclib.net), with a lyrics mode
- Images ready for Instagram stories, copied to the clipboard
- The whole app takes its colors from the cover
- Miniature covers in lists
- Responsive layout: from a single player panel in a small terminal to five
  panes on a full screen
- Vim keys and arrows
- Optional theme file to match your desktop colors

## Usage

If the Spotify app is not running, spot starts it and closes it again when you
quit. Quitting with `q`, or closing the terminal, pauses the music.

| Command | |
|---|---|
| `spot` | Start |
| `spot doctor` | Check what spot needs |
| `spot update` | Get the latest version (or press `u` in spot when it says there is one) |
| `spot setup` | Go through the guided setup again |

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
| `Shift+1` … `Shift+4` | Hide / show Library, Tracks, Lyrics or Queue (remembered) |
| `0` | Player only on/off |
| `c` | Next cover style |
| `v` | Lyrics mode: the player and big synced lyrics |
| `b` | Letters of lyrics mode: twice the size or normal |
| `x` | Visuals, as a pane (wide windows: tracks and queue on the left, then the player, the visuals and the lyrics): pictures made live from the sound, the cover and the lyrics. `←`/`→` scene (words, cover, currents, page; and band, pixel-art musicians on the stage of a real show from the time of the album, with every album of Arctic Monkeys, The Strokes and The Last Shadow Puppets), `e` knobs, `d` fixed or random mode (random: every song, another scene, ink and mirror), `z` shuffle, `Backspace` reset, `Esc` leave |
| `t` | Take the colors of the app from the cover, or from the theme |
| `m` | Miniature covers: albums, artists and playlists / tracks too / off |
| `y` | Share, from a short menu: an image or a video of the player (1080x1920, for stories), with or without the lyrics, or of the whole window. Videos have the sound and last 20 s, 15 s, or until `y` is pressed again (at most 60 s); the time and lyrics move on in them. The visuals go behind the player in videos, and in images while they are showing. Saved in `Pictures/spot` and copied (videos as a file, on Windows) |
| `Z` | Zine: on an album page (or the album selected, or the one playing), saves its cover drawn in the cover style (`c`; one file per style, so they can be compared) and its Spotify Code, as two 300 dpi PNGs sized for an A4 sheet folded into 8 pages. Scan the code with the camera in the Spotify app |
| `Y` | An image of the whole window, without the menu |
| `w` | What's new: what changed in every version |
| `u` | Update spot and restart it, without stopping the music |
| `?` `F1` | Help: every key, explained |
| `q` | Quit |

### Layout

| Terminal size | Panes |
|---|---|
| more than 140 columns | Library, player, tracks, lyrics and queue |
| up to 140 columns, 36 rows or more | Player on top, tracks below |
| smaller | Player only |

## Configuration

`~/.config/spot/config.toml`, on Windows `%APPDATA%\spot\config.toml`:

```toml
client_id = "your-client-id"
cover_style = "halfblocks"   # halfblocks | pixels | ascii | ascii-color | braille | braille-color
miniatures = "some"          # some (albums, artists, playlists) | all (tracks too) | off
cover_colors = true          # the app takes the colors of the cover
big_lyrics = true            # letters at twice the size in lyrics mode
player = "auto"              # auto | windows | linux: WSL can use either Spotify app
```

The setup writes the Client ID for you. Cover changes apply while spot is running.

### Colors

spot reads its colors from `theme.json` next to `config.toml` and reloads them when the
file changes, so a theme switcher script can write it. Hex colors without `#`:

```json
{"bg": "1f1f28", "fg": "dcd7ba", "muted": "727169", "inactive": "363646",
 "surface": "2a2a37", "a1": "7e9cd8", "a2": "957fb8", "green": "98bb6c",
 "yellow": "e6c384", "red": "e46876", "sel": "2d4f67"}
```

Without the file spot uses Kanagawa colors. They show when `cover_colors` is off.

Big lyrics use octant characters in Windows Terminal, kitty, Ghostty and foot, and
sextants elsewhere; miniatures use sextants. Windows Terminal, kitty, WezTerm,
foot, Ghostty and Alacritty have them; elsewhere turn them off with `b` and `m`.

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

- On Windows (and WSL), spot's terminal window gets a taskbar button of its own with spot's icon while spot runs, instead of joining the other terminal windows. Start spot in a window of its own: the whole window moves, with its other tabs.
- The visuals hear only the Spotify app on Windows and WSL (Windows 10 2004 or later), and everything the speakers play on Linux (needs `parec` or `pw-record`). No sound is recorded or stored, except the story videos you ask for with `y`. When the music plays on another device there is no sound to hear.

These come from the Spotify Web API for apps in development mode:

- The track list of playlists you do not own is not available. They still play,
  and the player shows what is playing.
- An artist's top tracks endpoint is blocked; spot finds popular tracks with a
  search instead. Artist albums can only be fetched 10 at a time.
- The Web API player state is not used: it can be stale for the desktop app.
  Everything about the current track comes from the system: MPRIS on Linux,
  Windows media controls on Windows and WSL.
- Apps in development mode only work for the accounts you add in the dashboard
  (**User Management**); your own account works out of the box.
- Windows does not report Spotify's track ids, so spot looks them up by title,
  artist, album and length. Local files have no id and cannot be liked.

## Development

```sh
uv run --extra test pytest
```

## License

[MIT](LICENSE). The fonts in `spot/fonts` (used to draw shared images) have their own licenses there.
