"""Guided setup: shown the first time, and whenever something spot needs is missing."""

import asyncio

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Input, Static

from spot import auth, env, settings
from spot.config import DASHBOARD_URL, REDIRECT_URI
from spot.player import Player, Problem

STEPS = {"player": "Spotify app", "client": "Connect to Spotify", "login": "Log in"}


class SetupScreen(Screen[dict]):
    """Dismissed with a valid token."""

    CSS = """
    SetupScreen { align: center middle; background: $background; }
    #box { width: 76; max-width: 100%; height: auto; max-height: 100%; border: solid $primary; padding: 1 2;
           border-title-color: $primary; border-title-style: bold; background: $background; }
    #steps { height: 3; margin-bottom: 1; }
    #body, #link { height: auto; margin-bottom: 1; }
    #link { color: $muted; display: none; }
    #error { height: auto; color: $error; margin-bottom: 1; display: none; }
    #entry { margin-bottom: 1; display: none; border: solid $inactive; background: $background; }
    #entry:focus { border: solid $primary; }
    #buttons { height: auto; }
    #buttons Button { margin-right: 2; min-width: 12; height: 3; display: none; }
    #buttons Button.on, #entry.on, #error.on, #link.on { display: block; }
    #keys { color: $muted; height: 1; }
    """

    def __init__(self, player: Player, only_login: bool = False, reason: str = "") -> None:
        super().__init__()
        self.player = player
        self.only_login = only_login
        self.reason = reason              # why we are back here
        self.step = "login" if only_login else "player"
        self.notes: dict[str, str] = {}
        self.problem: Problem | None = None
        self.login: auth.Login | None = None

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="box", can_focus=False):
            yield Static(id="steps")
            yield Static(id="body")
            yield Static(id="error")
            yield Static(id="link")
            yield Input(id="entry")
            with Horizontal(id="buttons"):
                yield Button("", id="primary", variant="primary")
                yield Button("", id="secondary")
            yield Static("Tab moves · Enter selects · Ctrl+Q quits", id="keys")

    def on_mount(self) -> None:
        self.query_one("#box").border_title = "Welcome to spot"
        if self.only_login:
            self.notes["player"] = "ready"
            self.notes["client"] = "ready"
            self.begin_login()
        else:
            self.check_player()

    def on_unmount(self) -> None:
        self.end_login()

    # ── Drawing ────────────────────────────────────────────────
    def draw(self, body: str, primary: str = "", secondary: str = "", entry: str = "", error: str = "",
             link: str = "") -> None:
        names = list(STEPS)
        t = Text()
        for i, (key, title) in enumerate(STEPS.items()):
            if i < names.index(self.step):
                t.append("✓ ", "bold green")
                t.append(f"{title}  ")
                t.append(self.notes.get(key, ""), "dim")
            else:
                t.append("● " if key == self.step else "○ ", "bold" if key == self.step else "dim")
                t.append(title, "bold" if key == self.step else "dim")
            t.append("\n")
        self.query_one("#steps", Static).update(t)
        self.query_one("#body", Static).update(Text(body))
        for wid, text in (("error", error), ("link", link)):
            w = self.query_one(f"#{wid}", Static)
            w.update(Text(text))
            w.set_class(bool(text), "on")
        for wid, text in (("primary", primary), ("secondary", secondary)):
            b = self.query_one(f"#{wid}", Button)
            b.label = text
            b.set_class(bool(text), "on")
        box = self.query_one("#entry", Input)
        box.set_class(bool(entry), "on")
        with self.prevent(Input.Changed):
            box.value = ""
        box.placeholder = entry

    def focus_on(self, wid: str) -> None:
        self.query_one(f"#{wid}").focus()

    # ── 1. Spotify app ─────────────────────────────────────────
    @work(exclusive=True, group="setup")
    async def check_player(self, error: str = "") -> None:
        self.step = "player"
        self.draw("Looking for the Spotify app…")
        self.problem = p = await self.player.preflight()
        if not p:
            self.notes["player"] = f"found: {self.player.label}"
            await self.have_player()
            return
        self.draw(f"{p.summary}\n\n{p.fix}",
                  primary="Install Spotify" if p.install else "Check again",
                  secondary="Check again" if p.install else "Open download page" if p.url else "", error=error)
        self.focus_on("primary")

    @work(exclusive=True, group="setup")
    async def install_app(self) -> None:
        p = self.problem
        self.draw("Installing Spotify. This takes a minute or two…")
        try:
            proc = await asyncio.create_subprocess_exec(
                *p.install, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT)
            await asyncio.wait_for(proc.communicate(), 600)
            failed = proc.returncode != 0
        except (OSError, asyncio.TimeoutError):
            failed = True
        if failed and p.url:
            env.open_url(p.url)
        self.check_player(f"The automatic install did not work. Install Spotify from {p.url} and check again."
                          if failed else "")

    async def have_player(self) -> None:
        if auth.client_id():
            self.ready_client("ready")
            return
        shared = await self.player.shared_client_id()
        if shared:
            settings.update(client_id=shared)
            self.ready_client("same as on Windows")
            return
        self.ask_client()

    # ── 2. Client ID ───────────────────────────────────────────
    def ask_client(self, error: str = "") -> None:
        self.step = "client"
        self.draw("Spotify wants everyone to bring their own key for apps like this one. It is free, and you only "
                  "do it once:\n\n"
                  "  1. Open the dashboard (the button below) and log in.\n"
                  "  2. Any name and description will do. Fill in:\n"
                  f"       Redirect URI   {REDIRECT_URI}   (copied for you)\n"
                  "       Which API      Web API\n"
                  "  3. Save, copy the Client ID it shows, and paste it here.",
                  primary="Open dashboard", entry="Paste the Client ID here", error=error, link=DASHBOARD_URL)
        self.focus_on("entry" if error else "primary")

    @on(Input.Changed, "#entry")
    def entry_changed(self, event: Input.Changed) -> None:
        if self.step == "client" and (cid := auth.find_client_id(event.value)):
            self.try_client(cid)
        elif self.step == "login" and self.login and "code=" in event.value:
            self.login.submit(event.value)

    @on(Input.Submitted, "#entry")
    def entry_submitted(self, event: Input.Submitted) -> None:
        if self.step == "client" and event.value.strip() and not auth.find_client_id(event.value):
            self.ask_client("That is not a Client ID: it has 32 characters, digits and the letters a to f.")

    @work(exclusive=True, group="setup")
    async def try_client(self, cid: str) -> None:
        self.draw("Checking the Client ID…")
        try:
            ok = await asyncio.to_thread(auth.check_client_id, cid)
        except auth.AuthError as e:
            self.ask_client(str(e))
            return
        if not ok:
            self.ask_client("Spotify does not know that Client ID. Copy it again (and not the client secret).")
            return
        settings.update(client_id=cid)
        self.ready_client("ready")

    def ready_client(self, note: str) -> None:
        self.notes["client"] = note
        self.begin_login()

    # ── 3. Login ───────────────────────────────────────────────
    def begin_login(self) -> None:
        self.step = "login"
        self.run_login(self.reason)
        self.reason = ""

    def end_login(self) -> None:
        login, self.login = self.login, None
        if login:
            login.done.set()
            login.close()

    @work(exclusive=True, group="login")
    async def run_login(self, notice: str = "", fresh: bool = False) -> None:
        self.end_login()
        token = None if self.only_login or fresh else await asyncio.to_thread(self._usable_token)
        if token:
            await self.complete(token)
            return
        self.login = login = auth.Login()
        try:
            login.start()
        except auth.AuthError as e:
            self.login = None
            self.login_failed(str(e))
            return
        env.open_url(login.url)
        self.draw("Your browser opened a Spotify page: log in and press Agree.\n\n"
                  "Does it say INVALID_CLIENT or redirect_uri? Then the Redirect URI of your app in the dashboard is "
                  f"not exactly {REDIRECT_URI}. Fix it there and open the page again.\n\n"
                  "If the browser is on another computer, or the page does not load after you agree, paste the "
                  "address it ends up at here.",
                  primary="Open the page again", secondary="Use another Client ID",
                  entry="Only if needed: paste the address here", error=notice, link=login.url)
        self.focus_on("primary")
        while not login.done.is_set():
            await asyncio.sleep(0.1)
        if self.login is not login:          # started over
            return
        self.draw("Logging in…")
        try:
            token = await asyncio.to_thread(login.finish)
        except auth.AuthError as e:
            self.login_failed(str(e))
            return
        finally:
            await asyncio.to_thread(login.close)
        await self.complete(token)

    @staticmethod
    def _usable_token() -> dict | None:
        token = auth.load_token()
        try:
            return auth.refresh(token) if token else None
        except auth.AuthError:
            return None

    async def complete(self, token: dict) -> None:
        try:
            me = await asyncio.to_thread(auth.fetch_me, token)
        except auth.AuthError as e:
            self.login_failed(str(e))
            return
        if me.get("product") in ("free", "open"):
            self.login_failed("This account is not Premium. Spotify only lets Premium accounts be controlled "
                              "from other apps.")
            return
        await self.player.share_client_id(auth.client_id())
        self.dismiss(token)

    def login_failed(self, error: str) -> None:
        self.end_login()
        self.draw("", primary="Try again", secondary="Use another Client ID", error=error)
        self.focus_on("primary")

    # ── Buttons ────────────────────────────────────────────────
    @on(Button.Pressed)
    def pressed(self, event: Button.Pressed) -> None:
        primary = event.button.id == "primary"
        if self.step == "player":
            p = self.problem
            if p and p.install:
                self.install_app() if primary else self.check_player()
            elif primary:
                self.check_player()
            elif p and p.url:
                env.open_url(p.url)
        elif self.step == "client":
            self.app.copy_to_clipboard(REDIRECT_URI)
            env.open_url(DASHBOARD_URL)
            self.notify("Redirect URI copied")
            self.focus_on("entry")
        elif primary and self.login:
            env.open_url(self.login.url)
        elif primary:
            self.run_login(fresh=True)        # not the token that just failed
        else:
            self.workers.cancel_group(self, "login")
            self.end_login()
            self.only_login = False
            self.ask_client()
