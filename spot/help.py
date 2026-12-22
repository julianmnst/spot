"""Help: every key, in words. ? opens it."""

from rich.table import Table
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Static

from spot import changelog

# section -> [(keys as shown, what they do, keys as Textual calls them)]
SECTIONS: list[tuple[str, list[tuple[str, str, str]]]] = [
    ("Start here", [
        ("/", "Search: type, then Enter. Enter again plays or opens what is selected", "slash"),
        ("↑ ↓  j k", "Move in a list  (g first, G last, Ctrl+d Ctrl+u a page)", "up down j k g G ctrl+d ctrl+u"),
        ("Enter", "Play the track, or open the album, artist or playlist", "enter"),
        ("Esc", "Back. Backspace does it too in lists", "escape"),
        ("Tab  h l", "Go to the next or previous pane", "tab shift+tab h l"),
        ("?  F1", "This help", "question_mark f1"),
        ("q", "Quit, and pause the music", "q"),
    ]),
    ("Music", [
        ("Space", "Play / pause", "space"),
        ("n  p", "Next / previous track", "n p"),
        (",  .", "10 seconds back / forward", "comma full_stop period"),
        ("+  -", "Volume", "plus equals_sign minus"),
        ("s  r", "Shuffle / repeat", "s r"),
        ("f", "Like or unlike what is playing", "f"),
    ]),
    ("On what is selected", [
        ("i", "Details: cover, info and what can be done with it", "i"),
        ("o", "Go to its album (from the player: the album of what is playing)", "o"),
        ("a", "Add the track to the queue", "a"),
    ]),
    ("What is shown", [
        ("1 2 3 4", "Library, tracks, lyrics, queue", "1 2 3 4"),
        ("Shift+1…4", "Hide one of them for good, or show it again",
         "exclamation_mark at quotation_mark number_sign middle_dot section_sign pound_sign dollar_sign"),
        ("0", "Only the player", "0"),
        ("v", "Lyrics mode: the player and big lyrics that follow the song", "v"),
        ("b", "Lyrics mode: big or normal letters", "b"),
        ("x", "Visuals: a pane of live pictures that move with the music (x again or Esc hides it)", "x"),
        ("X", "Visuals on the whole screen (X again or Esc: back to the pane)", "X"),
        ("Z", "Zine: the album's cover in the cover style (c) and its Spotify Code, two images to print", "Z"),
        ("c", "How covers are drawn: blocks, pixels, ascii, dots", "c"),
        ("t", "Colors from the cover, or the usual ones", "t"),
        ("m", "Small covers in lists: some, all or none", "m"),
    ]),
    ("In the visuals", [
        ("← →", "Scene: words, cover, currents, page (and band, on a real stage for each album of Arctic Monkeys, The Strokes and The Last Shadow Puppets)", "left right"),
        ("e", "Knobs: open or close them", "e"),
        ("↑ ↓  ← →", "With the knobs open: choose one, and change it", "up down left right"),
        ("d", "Fixed mode: one scene, as you set it, for every song. "
              "Random mode: every song gets another scene, ink and mirror", "d"),
        ("z", "Fixed mode: shuffle the knobs. Random mode: pick again now", "z"),
        ("Backspace", "Knobs as they were at first", "backspace"),
        ("Esc", "Leave", "escape"),
    ]),
    ("What the knobs do", [
        ("speed", "How fast everything moves", ""),
        ("chaos", "Smooth and orderly, or wild", ""),
        ("density", "How much there is of it", ""),
        ("punch", "How hard kicks, snares and drops hit", ""),
        ("trail", "How long things linger", ""),
        ("glow", "How bright it is", ""),
        ("color", "How much the colors wander", ""),
        ("mirror", "Reflect it: no, sides, four", ""),
        ("ink", "What it is drawn with: ascii, letters of the song, dots, blocks", ""),
    ]),
    ("Sharing and spot itself", [
        ("y", "Share: an image or a video (with the sound) of the player, with or without the lyrics, or of the whole window. Videos last 20 s, 15 s, or until y is pressed again. Saved in Pictures/spot and copied; the visuals go behind the player while they are showing, and always in videos", "y"),
        ("Shift+y", "Image of the whole window", "Y"),
        ("u", "Update spot. The music keeps playing", "u"),
        ("w", "What's new: what changed in every version", "w"),
        ("spot doctor", "In the terminal: checks what is wrong and how to fix it", ""),
        ("spot setup", "In the terminal: the guided setup again", ""),
    ]),
]


class Help(ModalScreen):
    DEFAULT_CSS = """
    Help { align: center middle; background: $background 60%; }
    Help > VerticalScroll { width: 84; max-width: 100%; height: auto; max-height: 100%; border: solid $primary;
        border-title-color: $primary; border-title-style: bold; border-subtitle-color: $muted;
        background: $background; padding: 1 2; scrollbar-size-vertical: 1; }
    Help Static { height: auto; width: 100%; }
    """
    BINDINGS = [
        Binding("escape,q,question_mark,f1", "dismiss", show=False),
        Binding("j,down", "scroll(1)", show=False),
        Binding("k,up", "scroll(-1)", show=False),
        Binding("space,pagedown,ctrl+d", "scroll(12)", show=False),
        Binding("pageup,ctrl+u", "scroll(-12)", show=False),
    ]

    def compose(self) -> ComposeResult:
        with VerticalScroll() as box:
            box.can_focus = False
            box.border_title, box.border_subtitle = "Help", "↑↓ more · Esc close"
            yield Static(self.text())

    def text(self) -> Table:
        pal = self.app.np.pal
        table = Table.grid(padding=(0, 2), expand=True)
        table.add_column(width=11, no_wrap=True)
        table.add_column(ratio=1)
        for i, (title, rows) in enumerate(SECTIONS):
            if i:
                table.add_row("", "")
            table.add_row("", Text(title, f"bold underline #{pal['a2']}"))
            for keys, words, _ in rows:
                table.add_row(Text(keys, f"bold #{pal['a1']}"), Text(words, f"#{pal['fg']}"))
        return table

    def action_scroll(self, rows: int) -> None:
        self.query_one(VerticalScroll).scroll_relative(y=rows, animate=False)


class News(Help):
    """What changed in every version. w opens it."""

    BINDINGS = [Binding("w", "dismiss", show=False)]

    def compose(self) -> ComposeResult:
        with VerticalScroll() as box:
            box.can_focus = False
            box.border_title, box.border_subtitle = "What's new", "↑↓ more · Esc close"
            yield Static(self.text())

    def text(self) -> Table:
        pal = self.app.np.pal
        table = Table.grid(padding=(0, 2), expand=True)
        table.add_column(width=11, no_wrap=True)
        table.add_column(ratio=1)
        for i, (version, date, changes) in enumerate(changelog.CHANGES):
            if i:
                table.add_row("", "")
            table.add_row(Text(version, f"bold #{pal['a1']}"), Text(date, f"#{pal['muted']}"))
            for change in changes:
                table.add_row("", Text("· " + change, f"#{pal['fg']}"))
        return table
