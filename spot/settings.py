"""User settings in config.toml (see CONFIG_FILE)."""

import json
import tomllib

from spot.config import CONFIG_DIR

CONFIG_FILE = CONFIG_DIR / "config.toml"

DEFAULTS = {
    # Client ID of your Spotify app (https://developer.spotify.com/dashboard)
    "client_id": "",
    # Cover art style: halfblocks | pixels | ascii | ascii-color | braille | braille-color
    "cover_style": "halfblocks",
    # Which Spotify app to use: auto | windows | linux (only matters in WSL)
    "player": "auto",
    # Small covers in lists: some (albums, artists, playlists) | all (tracks too) | off
    "miniatures": "some",
    # Colors of the app from the cover of what is playing
    "cover_colors": True,
    # Letters at twice the size in lyrics mode
    "big_lyrics": True,
    # Panes hidden with Shift+1..4: library | items | lyrics | queue
    "hidden_panes": [],
    # Visuals (x): the scene, and the knobs of each that were changed
    "visual": "words",
    "visual_random": False,
    "visual_special": False,
    # The version whose news were shown (w shows them again)
    "seen_version": "",
}

HEADER = """# spot settings
# client_id: Client ID of your Spotify app (redirect URI http://127.0.0.1:8989/login)
# cover_style: halfblocks | pixels | ascii | ascii-color | braille | braille-color
#   (press c in spot to cycle through them; the choice is saved here)
# player: auto | windows | linux (which Spotify app WSL uses; auto is the Windows one)
# miniatures: some | all | off (small covers in lists; press m in spot)
# cover_colors: true | false (the app takes the colors of the cover; press t in spot)
# big_lyrics: true | false (letters at twice the size in lyrics mode; press b in spot)
# hidden_panes: panes hidden with Shift+1..4, e.g. ["lyrics", "queue"]
# visual_random: true | false (every song, another scene, ink and mirror; d in the visuals)
# visual: words | cover | currents | page (press x in spot; visual_words and so on
#   are what was changed in each with e)
# visual_special: true | false (songs with a scene of their own, like lounge, show it instead)
"""


def load() -> dict:
    try:
        with open(CONFIG_FILE, "rb") as f:
            return {**DEFAULTS, **tomllib.load(f)}
    except (OSError, ValueError):     # missing, or a typo in it
        return dict(DEFAULTS)


def save(settings: dict) -> None:
    lines = [HEADER]
    for k, v in settings.items():
        # JSON strings, numbers and booleans are valid TOML
        lines.append(f"{k} = {json.dumps(v, ensure_ascii=False)}")
    CONFIG_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def update(**changes) -> dict:
    new = {**load(), **changes}
    save(new)
    return new
