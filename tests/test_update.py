import json

import httpx
import pytest
from conftest import CID, TOKEN, FakeApi, FakePlayer

from spot import app as app_module
from spot import settings, update

real_check = update.check          # conftest replaces it: tests do not look for updates


def installed_from(monkeypatch, url):
    class Dist:
        def read_text(self, name):
            return json.dumps({"url": url}) if url else None

    monkeypatch.setattr(update.metadata, "distribution", lambda name: Dist())


@pytest.mark.parametrize("url,expected", [
    ("https://github.com/julianmnst/spot/archive/master.zip", ("julianmnst/spot", "master")),
    ("https://github.com/a/b/archive/refs/heads/x/y.zip", ("a/b", "x/y")),
    ("file:///home/someone/spot", None),
    ("https://example.com/a/b/archive/master.zip", None),
    ("", None),
])
def test_source(monkeypatch, url, expected):
    installed_from(monkeypatch, url)
    assert update.source() == expected


def test_newer():
    line = '__version__ = "{}"'
    assert update.newer(line.format("0.10.0"), "0.9.9") == "0.10.0"
    assert update.newer(line.format("0.9.9"), "0.9.9") == ""
    assert update.newer(line.format("0.9.8"), "0.9.9") == ""
    assert update.newer("404", "0.1") == ""


@pytest.mark.parametrize("status,found", [(200, "99.0"), (404, "")])
async def test_check(monkeypatch, status, found):
    installed_from(monkeypatch, "https://github.com/a/b/archive/master.zip")
    monkeypatch.setattr(update, "uv", lambda: "uv")
    asked = []

    def answer(request):
        asked.append(str(request.url))
        return httpx.Response(status, text='__version__ = "99.0"')

    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as http:
        assert await real_check(http) == found
    api = "https://api.github.com/repos/a/b/contents/spot/__init__.py?ref=master"
    assert asked == ([api] if status == 200 else [api, "https://raw.githubusercontent.com/a/b/master/spot/__init__.py"])


async def test_u_leaves_the_music_alone(monkeypatch):
    async def check(http):
        return "99.0"

    monkeypatch.setattr(update, "check", check)
    settings.update(client_id=CID)
    player = FakePlayer()
    detached = []

    async def detach():
        detached.append(True)

    player.detach = detach
    app = app_module.SpotApp(FakeApi(dict(TOKEN)), player)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause(0.5)
        assert app.new_version == "99.0"
        await pilot.press("u")
        await pilot.pause(0.2)
    assert app.return_value == app_module.UPDATE
    assert detached and "close" not in player.calls
