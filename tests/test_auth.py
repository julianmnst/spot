import httpx
import pytest
from conftest import CID, TOKEN

from spot import auth
from spot.config import REDIRECT_URI


@pytest.fixture
def port(monkeypatch):
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        free = s.getsockname()[1]
    uri = REDIRECT_URI.replace("8989", str(free))
    monkeypatch.setattr(auth, "REDIRECT_URI", uri)
    return uri


def answer(monkeypatch, status, body):
    sent = {}

    def post(url, data=None, timeout=0):
        sent.update(data)
        return httpx.Response(status, json=body)

    monkeypatch.setattr(auth.httpx, "post", post)
    return sent


def test_login_through_the_browser(monkeypatch, port):
    login = auth.Login(CID)
    login.start()
    try:
        assert "working" not in httpx.get(port + "?code=x&state=forged").text
        assert not login.done.is_set()
        assert httpx.get(port.replace("/login", "/favicon.ico")).status_code == 404
        page = httpx.get(port, params={"code": "abc", "state": login.state})
        assert "Logged in" in page.text
        assert login.wait(1)
    finally:
        login.close()
    sent = answer(monkeypatch, 200, {"access_token": "A", "refresh_token": "R", "expires_in": 3600})
    token = login.finish()
    assert sent["code"] == "abc" and sent["code_verifier"] == login.verifier
    assert token["access_token"] == "A" and auth.load_token() == token


def test_login_with_pasted_address():
    login = auth.Login(CID)
    assert not login.submit("nonsense")
    assert not login.submit(f"{REDIRECT_URI}?code=abc&state=wrong")
    assert login.submit(f"  {REDIRECT_URI}?code=abc&state={login.state}\n")
    assert login.done.is_set()


def test_login_denied():
    login = auth.Login(CID)
    assert not login.submit(f"{REDIRECT_URI}?error=access_denied&state={login.state}")
    with pytest.raises(auth.AuthError, match="did not give spot access"):
        login.finish()


def test_port_in_use(port):
    one, two = auth.Login(CID), auth.Login(CID)
    one.start()
    try:
        with pytest.raises(auth.AuthError, match="in use"):
            two.start()
    finally:
        one.close()
    two.start()           # free again
    two.close()


def test_refresh_keeps_the_old_refresh_token(monkeypatch):
    answer(monkeypatch, 200, {"access_token": "B", "expires_in": 3600})
    assert auth.refresh(TOKEN)["refresh_token"] == "r"


def test_refresh_revoked(monkeypatch):
    answer(monkeypatch, 400, {"error": "invalid_grant", "error_description": "Refresh token revoked"})
    with pytest.raises(auth.LoginExpired, match="revoked"):
        auth.refresh(TOKEN)


def test_refresh_offline_is_not_a_logout(monkeypatch):
    def post(*a, **k):
        raise httpx.ConnectError("no network")

    monkeypatch.setattr(auth.httpx, "post", post)
    with pytest.raises(auth.AuthError) as e:
        auth.refresh(TOKEN)
    assert not isinstance(e.value, auth.LoginExpired)


@pytest.mark.parametrize("error,ok", [("invalid_client", False), ("invalid_grant", True)])
def test_check_client_id(monkeypatch, error, ok):
    answer(monkeypatch, 400, {"error": error})
    assert auth.check_client_id(CID) is ok
