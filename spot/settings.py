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
    # Small covers in lists
    "miniatures": True,
}

HEADER = """# spot settings
# client_id: Client ID of your Spotify app (redirect URI http://127.0.0.1:8989/login)
# cover_style: halfblocks | pixels | ascii | ascii-color | braille | braille-color
#   (press c in spot to cycle through them; the choice is saved here)
# player: auto | windows | linux (which Spotify app WSL uses; auto is the Windows one)
# miniatures: true | false (small covers in lists; press m in spot)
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
