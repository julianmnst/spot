"""Colors from theme-set (~/.config/spot/theme.json), as a Textual theme."""

import json

from textual.theme import Theme

from spot.config import COLORS_FILE, THEME_FILE

# Kanagawa, used until theme-set writes theme.json
DEFAULT = {
    "name": "Kanagawa", "bg": "1f1f28", "fg": "dcd7ba", "muted": "727169",
    "inactive": "363646", "surface": "2a2a37", "a1": "7e9cd8", "a2": "957fb8",
    "green": "98bb6c", "yellow": "e6c384", "red": "e46876", "sel": "2d4f67",
}


def load() -> dict:
    try:
        return {**DEFAULT, **json.loads(THEME_FILE.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return dict(DEFAULT)


def publish(colors: dict) -> None:
    """Write the colors on screen to COLORS_FILE, so a status bar or a prompt can match spot.
    Only when they change; a reader never sees half a file."""
    text = json.dumps({k: v for k, v in colors.items() if k != "name"}, sort_keys=True)
    try:
        if COLORS_FILE.exists() and COLORS_FILE.read_text(encoding="utf-8") == text:
            return
        tmp = COLORS_FILE.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(COLORS_FILE)
    except OSError:
        pass


def mtime() -> float:
    try:
        return THEME_FILE.stat().st_mtime
    except OSError:
        return 0.0


def to_textual(c: dict) -> Theme:
    h = lambda k: "#" + c[k].lstrip("#")
    return Theme(
        name="spot",
        primary=h("a1"),
        secondary=h("a2"),
        accent=h("a1"),
        foreground=h("fg"),
        background=h("bg"),
        surface=h("bg"),
        panel=h("surface"),
        success=h("green"),
        warning=h("yellow"),
        error=h("red"),
        dark=True,
        variables={
            "muted": h("muted"),
            "inactive": h("inactive"),
            "selection": h("sel"),
            "block-cursor-background": h("sel"),
            "block-cursor-foreground": h("fg"),
            "block-cursor-text-style": "bold",
            "footer-key-foreground": h("a1"),
            "border": h("a1"),
            "border-blurred": h("inactive"),
            "scrollbar": h("inactive"),
            "scrollbar-hover": h("muted"),
            "scrollbar-background": h("bg"),
        },
    )
