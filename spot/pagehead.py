"""Header of an album / artist / playlist page: cover art next to its info."""

from rich.text import Text
from textual.widget import Widget

from spot import cover
from spot.textfit import clean


class PageHeader(Widget):
    DEFAULT_CSS = """
    PageHeader { height: auto; padding: 1 1 1 1; display: none; }
    """

    def __init__(self, **kw) -> None:
        super().__init__(**kw)
        self.image = None
        self.title = ""
        self.lines: list[tuple[str, str]] = []   # (text, palette key)
        self.show_cover = True                   # off while the player (with its own cover) is visible

    def set_page(self, image, title: str, lines: list[tuple[str, str]]) -> None:
        self.image, self.title, self.lines = image, title, lines
        self.display = True
        self.refresh(layout=True)

    def clear(self) -> None:
        self.display = False

    def render(self) -> Text:
        app = self.app
        pal = app.np.pal
        c = lambda k: "#" + pal[k]
        w = self.size.width or 40
        parent_h = self.parent.size.height if self.parent else 40
        if self.show_cover:
            # cover: up to a third of the width, and at most a third of the pane height
            cols = max(6, min(24, w // 3, (parent_h // 3) * 2))
            cols -= cols % 2
            art = cover.render(self.image, cols, cols // 2, c("inactive"), app.np.cover_style, c("a1")).split("\n")
            gap = 3
        else:
            cols, art, gap = 0, [], 0
        info_w = max(10, w - cols - gap)
        info: list[Text] = []
        for i, (text, key) in enumerate([(self.title, "fg")] + self.lines):
            t = Text(clean(text), style=f"bold {c(key)}" if i == 0 else c(key), no_wrap=True, overflow="ellipsis")
            t.truncate(info_w, overflow="ellipsis")
            info.append(t)
        top = max(0, (len(art) - len(info)) // 2)
        out = Text(no_wrap=True, overflow="crop")
        for i in range(max(len(art), len(info) + top)):
            out.append_text(art[i] if i < len(art) else Text(" " * cols))
            out.append(" " * gap)
            j = i - top
            if 0 <= j < len(info):
                out.append_text(info[j])
            if i < max(len(art), len(info) + top) - 1:
                out.append("\n")
        return out
