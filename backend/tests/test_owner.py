"""The passcode in front of the tools that spend money."""
import pytest
from fastapi.testclient import TestClient

from app.core import owner
from app.core.config import get_settings
from app.main import app
from app.services import podcast_service

PROTECTED = ["/api/v1/podcast/voices", "/api/v1/dub/list", "/api/v1/summary/list", "/api/v1/scribe/list",
             "/api/v1/toolkit-jobs?tool=dub", "/api/v1/dub/1", "/api/v1/dub/1/video",
             "/api/v1/podcast/episodes/1/download"]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(get_settings(), "tools_passcode", "abc123")
    monkeypatch.setattr(podcast_service, "my_voices", lambda: [])
    monkeypatch.setattr(owner, "_wrong", {})
    return TestClient(app, base_url="https://testserver")


@pytest.mark.parametrize("path", PROTECTED)
def test_everything_is_closed_without_the_passcode(client, path):
    assert client.get(path).status_code == 401


def test_other_pages_stay_public(client):
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/billing/balance").status_code != 401


def test_signing_in_opens_the_tools(client):
    assert client.get("/api/v1/owner").json() == {"protected": True, "signed_in": False}
    r = client.post("/api/v1/owner/sign-in", json={"passcode": " abc123 "})
    cookie = r.headers["set-cookie"]
    assert r.status_code == 200 and "abc123" not in cookie
    assert all(flag in cookie for flag in ("HttpOnly", "Secure", "SameSite=lax"))
    assert client.get("/api/v1/podcast/voices").status_code == 200
    assert client.get("/api/v1/owner").json()["signed_in"] is True


def test_changing_the_passcode_signs_everyone_out(client, monkeypatch):
    client.post("/api/v1/owner/sign-in", json={"passcode": "abc123"})
    monkeypatch.setattr(get_settings(), "tools_passcode", "new")
    assert client.get("/api/v1/podcast/voices").status_code == 401


def test_guessing_is_limited(client):
    codes = [client.post("/api/v1/owner/sign-in", json={"passcode": f"x{n}"}).status_code for n in range(10)]
    assert codes == [401] * 8 + [429] * 2
    assert client.post("/api/v1/owner/sign-in", json={"passcode": "abc123"}).status_code == 429


def test_no_passcode_means_open(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "tools_passcode", "")
    assert client.get("/api/v1/podcast/voices").status_code == 200
    assert client.get("/api/v1/owner").json() == {"protected": False, "signed_in": True}


def test_cloned_voices_are_offered_only_behind_the_passcode(monkeypatch):
    import httpx

    settings = get_settings()
    monkeypatch.setattr(settings, "minimax_api_key", "k")
    monkeypatch.setattr(podcast_service, "_my_voices", (0.0, []))
    asked = []

    def post(url, **k):
        asked.append(url)
        return httpx.Response(200, json={"voice_cloning": [{"voice_id": "Me_01"}]}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(settings, "tools_passcode", "")
    assert podcast_service.my_voices() == [] and podcast_service.resolve_voice("Me_01") != "Me_01"
    monkeypatch.setattr(settings, "tools_passcode", "abc123")
    assert podcast_service.resolve_voice("Me_01") == "Me_01"
    assert podcast_service.my_voices()[0]["voice_id"] == "Me_01"
    assert len(asked) == 1


def test_the_cookie_cannot_be_computed_from_a_guess(client):
    import hashlib
    import hmac

    forged = hmac.new(b"abc123", b"portal-tools-owner-v1", hashlib.sha256).hexdigest()
    assert client.get("/api/v1/owner", cookies={owner.COOKIE: forged}).json()["signed_in"] is False


def test_a_failed_voice_lookup_is_not_remembered(monkeypatch):
    import httpx

    settings = get_settings()
    monkeypatch.setattr(settings, "minimax_api_key", "k")
    monkeypatch.setattr(settings, "tools_passcode", "abc123")
    monkeypatch.setattr(podcast_service, "_my_voices", (0.0, []))
    replies = [{"base_resp": {"status_code": 1002}}, {"voice_cloning": [{"voice_id": "Me_01"}]}]
    monkeypatch.setattr(httpx, "post", lambda url, **k: httpx.Response(200, json=replies.pop(0), request=httpx.Request("POST", url)))
    assert podcast_service.my_voices() == []
    assert podcast_service.my_voices()[0]["voice_id"] == "Me_01"
