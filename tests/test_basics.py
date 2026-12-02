import os
import stat

import pytest
from conftest import CID

from spot import auth, config, env, player, settings
from spot.api import pick_device


def test_settings_round_trip():
    tricky = 'a "quoted" \\ back\nslash ñ'
    settings.update(client_id=CID, cover_style=tricky)
    assert settings.load()["client_id"] == CID
    assert settings.load()["cover_style"] == tricky
    assert settings.load()["player"] == "auto"


@pytest.mark.parametrize("content", [b"client_id = ", b"\xff\xfe broken"])
def test_broken_settings_fall_back(content):
    settings.CONFIG_FILE.write_bytes(content)
    assert settings.load() == settings.DEFAULTS


@pytest.mark.parametrize("pasted", [CID, f"  {CID}\n", f'"{CID}"', f"Client ID: {CID}"])
def test_find_client_id(pasted):
    assert auth.find_client_id(pasted) == CID


@pytest.mark.parametrize("pasted", ["", "hello", CID[:-1], CID + "0", "z" * 32])
def test_not_a_client_id(pasted):
    assert auth.find_client_id(pasted) == ""


def test_pick_device():
    pc = {"id": "1", "name": "DESKTOP", "type": "Computer"}
    phone = {"id": "2", "name": "Phone", "type": "Smartphone"}
    other = {"id": "3", "name": "Other", "type": "Computer"}
    assert pick_device([phone, pc, other], "desktop") is pc
    assert pick_device([phone, pc], "renamed") is pc          # the only computer
    assert pick_device([pc, other], "renamed") is None        # cannot tell
    assert pick_device([phone], "desktop") is None
    assert pick_device([{**pc, "is_restricted": True}], "desktop") is None


@pytest.mark.parametrize("windows,wsl,powershell,setting,expected", [
    (True, False, "ps", "auto", "windows"),
    (True, False, "ps", "linux", "windows"),       # there is no other choice
    (False, True, "ps", "auto", "windows"),
    (False, True, None, "auto", "linux"),
    (False, True, "ps", "linux", "linux"),
    (False, False, None, "auto", "linux"),
    (False, False, None, "windows", "linux"),
])
def test_player_choice(monkeypatch, windows, wsl, powershell, setting, expected):
    monkeypatch.setattr(env, "IS_WINDOWS", windows)
    monkeypatch.setattr(env, "is_wsl", lambda: wsl)
    monkeypatch.setattr(env, "powershell", lambda: powershell)
    assert player.wanted(setting) == expected


def test_token_is_private():
    auth._save({"access_token": "x"})
    if os.name == "posix":
        assert stat.S_IMODE(config.TOKEN_FILE.stat().st_mode) == 0o600
    assert auth.load_token() is None       # incomplete: log in again instead of crashing


def test_powershell_files_are_ascii():
    from spot.smtc import BRIDGE
    from spot.share import COPY
    for f in (BRIDGE, COPY):
        f.read_bytes().decode("ascii")


def test_card_with_any_script():
    from PIL import Image
    from rich.text import Text
    from spot import shot, theme
    pal = theme.load()
    lines = [(0.0, "こんにちは世界こんにちは世界こんにちは世界こんにちは世界"), (1.0, "Привет, мир"), (2.0, "x" * 90), (3.0, ""), (4.0, "🎵 ok")]
    rows = shot.lyric_rows(lines, 2, 40, 11, pal)
    assert rows and all(r.cell_len <= 40 for r in rows)
    for style in ("halfblocks", "braille-color", "ascii", "pixels"):
        img = shot.card(Image.new("RGB", (300, 300), (90, 10, 10)), [Text("Title", style="bold #ffffff")], rows, pal, style)
        assert img.size == (1080, 1920)
    assert shot.card(None, [Text("T")], [], pal, "halfblocks").size == (1080, 1920)


def test_share_saves_without_a_clipboard(monkeypatch, tmp_path):
    from PIL import Image
    from spot import share
    monkeypatch.setattr(env, "IS_WINDOWS", False)
    monkeypatch.setattr(env, "is_wsl", lambda: False)
    monkeypatch.setattr(share, "_pictures", lambda: tmp_path)
    monkeypatch.setattr(share, "_linux_copy", lambda p: False)
    copied, where = share.share(Image.new("RGB", (4, 4)), "story")
    assert not copied and Image.open(where).size == (4, 4)


def test_taskbar_icon_and_helper(tmp_path, monkeypatch):
    from PIL import Image
    from spot import env, taskbar
    ico = taskbar.icon(tmp_path / "spot.ico")
    assert Image.open(ico).size == (256, 256)
    assert taskbar.SCRIPT.read_bytes().isascii()          # Windows PowerShell 5.1
    monkeypatch.setattr(env, "powershell", lambda: None)
    assert taskbar.own_button() is None                   # no Windows: nothing to do
