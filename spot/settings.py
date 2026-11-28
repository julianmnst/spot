"""User settings in ~/.config/spot/config.toml."""

import tomllib

from spot.config import CONFIG_DIR

CONFIG_FILE = CONFIG_DIR / "config.toml"

DEFAULTS = {
    # Client ID of your Spotify app (https://developer.spotify.com/dashboard)
    "client_id": "",
    # Cover art style: halfblocks | pixels | ascii | ascii-color | braille | braille-color
    "cover_style": "halfblocks",
}

HEADER = """# spot settings
# client_id: Client ID of your Spotify app (redirect URI http://127.0.0.1:8989/login)
# cover_style: halfblocks | pixels | ascii | ascii-color | braille | braille-color
#   (press c in spot to cycle through them; the choice is saved here)
"""


def load() -> dict:
    try:
        with open(CONFIG_FILE, "rb") as f:
            return {**DEFAULTS, **tomllib.load(f)}
    except (OSError, tomllib.TOMLDecodeError):
        return dict(DEFAULTS)


def save(settings: dict) -> None:
    lines = [HEADER]
    for k, v in settings.items():
        lines.append(f'{k} = "{v}"' if isinstance(v, str) else f"{k} = {str(v).lower()}")
    CONFIG_FILE.write_text("\n".join(lines) + "\n")
