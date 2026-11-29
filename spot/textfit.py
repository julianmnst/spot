"""Make text measure the same in Rich/Textual and in Alacritty.

Alacritty draws every code point on its own, while Rich measures emoji
sequences as one glyph. Joined emoji (ZWJ sequences, skin tones, variation
selectors, keycaps, flags) then take more or fewer columns than Textual expects and
push borders and scrollbars sideways. Drop those joiners and keep the base emoji; flags become their country code.
"""

import re

from rich.cells import cell_len

_JOINERS = re.compile(
    "[‍"            # zero width joiner
    "︎️"       # text / emoji variation selectors
    "⃣"             # combining enclosing keycap
    "\U0001f3fb-\U0001f3ff"  # skin tone modifiers
    "\U000e0020-\U000e007f"  # tag characters (subdivision flags)
    "]"
)


_FLAG = re.compile("[\U0001f1e6-\U0001f1ff]{2}")


def _flag_letters(m: re.Match) -> str:
    # regional indicators: terminals disagree on their width, show the country code
    return "".join(chr(ord(c) - 0x1F1E6 + ord("A")) for c in m.group())


def clean(s: str) -> str:
    return _FLAG.sub(_flag_letters, _JOINERS.sub("", s or ""))


def wrap(text: str, width: int, measure=cell_len) -> list[str]:
    """By words, measuring cells (Japanese takes two per character and has no spaces)."""
    lines, line = [], ""
    for word in clean(text).split():
        while True:
            joined = f"{line} {word}" if line else word
            if measure(joined) <= width:
                line = joined
                break
            if line:
                lines.append(line)
                line = ""
                continue
            n = 0
            while n < len(word) and measure(word[:n + 1]) <= width:
                n += 1
            n = max(n, 1)
            lines.append(word[:n])
            word = word[n:]
            if not word:
                break
    return lines + ([line] if line else [])
