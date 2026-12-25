"""The passcode in front of the tools that spend money."""
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core import owner
from app.core.config import get_settings
from app.db.session import get_db
from app.main import app
from app.models.entities import DubVideo, PodcastEpisode, ScribeTranscript, Summary
from app.services import podcast_service

PUBLIC = ["/api/v1/podcast/episodes", "/api/v1/dub/list", "/api/v1/summary/list", "/api/v1/scribe/list"]
FILES = ["/api/v1/podcast/episodes/0/download", "/api/v1/dub/0/video", "/api/v1/dub/0/subtitles", "/api/v1/scribe/0/download"]
# Unfinished work and the owner's own voices are nobody else's business.
PRIVATE = ["/api/v1/podcast/voices", "/api/v1/toolkit-jobs?tool=dub", "/api/v1/toolkit-jobs/health",
           "/api/v1/toolkit-jobs/0", "/api/v1/dub/jobs/0/script"]
TOOLS = ("/api/v1/podcast/", "/api/v1/dub/", "/api/v1/summary/", "/api/v1/scribe/", "/api/v1/toolkit-jobs")


def _changes():
    """Every route of the tools that is not a plain read, so a new one cannot be forgotten."""
    return sorted(
        (method.upper(), re.sub(r"{\w+}", "0", path))
        for path, methods in app.openapi()["paths"].items() if path.startswith(TOOLS)
        for method in methods if method != "get"
    )


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(get_settings(), "tools_passcode", "abc123")
    monkeypatch.setattr(podcast_service, "my_voices", lambda: [])
    monkeypatch.setattr(owner, "_wrong", {})
    return TestClient(app, base_url="https://testserver")


def test_the_tools_have_routes_that_change_things():
    assert {("POST", "/api/v1/dub/generate"), ("POST", "/api/v1/dub/generate-upload"), ("POST", "/api/v1/dub/jobs/0/script"),
            ("POST", "/api/v1/podcast/generate"), ("POST", "/api/v1/summary/generate"), ("POST", "/api/v1/scribe/generate"),
            ("POST", "/api/v1/toolkit-jobs/0/retry"), ("DELETE", "/api/v1/dub/0")} <= set(_changes())


@pytest.mark.parametrize("method,path", _changes())
def test_spending_and_deleting_need_the_passcode(client, method, path):
    assert client.request(method, path).status_code == 401


@pytest.mark.parametrize("path", PRIVATE)
def test_unfinished_work_needs_the_passcode(client, path):
    assert client.get(path).status_code == 401


@pytest.fixture
def empty_library():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (DubVideo, PodcastEpisode, ScribeTranscript, Summary):
        model.__table__.create(bind=engine)

    def db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = db
    yield
    app.dependency_overrides.pop(get_db)
    engine.dispose()


@pytest.mark.parametrize("path", PUBLIC)
def test_finished_items_are_public(client, empty_library, path):
    assert client.get(path).status_code == 200


@pytest.mark.parametrize("path", FILES)
def test_finished_files_are_public(client, empty_library, path):
    assert client.get(path).status_code == 404  # no such item, but not locked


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
