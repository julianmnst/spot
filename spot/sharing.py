"""What y offers: images and videos of the player, with or without lyrics, or of the whole window."""

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import ModalScreen
from textual.widgets import OptionList
from textual.widgets.option_list import Option

from spot import reel

# (id, words). The ids say what: "video" or not, "lyrics" or not, "window" or the player's card
WHAT = [
    ("image", "Image of the player"),
    ("image lyrics", "Image of the player and the lyrics"),
    ("video", "Video of the player"),
    ("video lyrics", "Video of the player and the lyrics"),
    ("image window", "Image of the whole window"),
    ("video window", "Video of the whole window"),
]
LONG = [*((str(s), f"{s} seconds") for s in reel.LENGTHS),
        ("0", f"Until I press y again (at most {reel.LONGEST} s)")]


class Choose(ModalScreen):
    """A short list; numbers pick at once. Dismisses with the id, or None."""

    DEFAULT_CSS = """
    Choose { align: center middle; background: $background 60%; }
    Choose > OptionList { width: 52; max-width: 100%; height: auto; border: solid $primary;
        border-title-color: $primary; border-title-style: bold; border-subtitle-color: $muted;
        background: $background; padding: 0 1; }
    """
    BINDINGS = [Binding("escape,q", "dismiss(None)", show=False)] + \
        [Binding(str(n), f"pick({n - 1})", show=False) for n in range(1, 10)]

    def __init__(self, title: str, options: list[tuple[str, str]], start: str = "") -> None:
        super().__init__()
        self.title_text, self.options = title, options
        self.start = next((i for i, (key, _) in enumerate(options) if key == start), 0)

    def compose(self) -> ComposeResult:
        items = [Option(Text.assemble((f"{i + 1}  ", "bold"), words), id=key)
                 for i, (key, words) in enumerate(self.options)]
        box = OptionList(*items)
        box.border_title, box.border_subtitle = self.title_text, "↑↓ Enter · 1-9 · Esc"
        yield box

    def on_mount(self) -> None:
        box = self.query_one(OptionList)
        box.highlighted = self.start
        box.focus()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(event.option.id)

    def action_pick(self, i: int) -> None:
        if i < len(self.options):
            self.dismiss(self.options[i][0])
