"""Share links: one video for whoever has the link, and nothing else."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import owner
from app.core.config import get_settings
from app.db.session import get_db
from app.main import app
from app.models.entities import DubVideo


@pytest.fixture
def world(monkeypatch, tmp_path):
    """(owner's browser, visitor's browser, ids of two dubs), with the passcode on."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    DubVideo.__table__.create(bind=engine)
    session = sessionmaker(bind=engine)
    with session() as db:
        for name in ("a", "b"):
            path = tmp_path / f"{name}.mp4"
            path.write_bytes(name.encode() * 1000)
            db.add(DubVideo(title=f"视频 {name}", voice_id="v", video_path=str(path), youtube_url="https://www.youtube.com/watch?v=x",
                            cues=[{"start": 0, "end": 2, "text": "你好"}] if name == "a" else None))
        db.commit()
        ids = [d.id for d in db.query(DubVideo).order_by(DubVideo.id)]

    def override():
        with session() as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, override)
    monkeypatch.setattr(get_settings(), "tools_passcode", "abc123")
    monkeypatch.setattr(owner, "_wrong", {})
    signed_in = TestClient(app, base_url="https://testserver")
    signed_in.post("/api/v1/owner/sign-in", json={"passcode": "abc123"})
    return signed_in, TestClient(app, base_url="https://testserver"), ids


def _share(client, item_id):
    return client.post(f"/api/v1/dub/{item_id}/share").json()["share_token"]


def test_a_visitor_sees_the_shared_video_and_only_that(world):
    mine, visitor, (a, b) = world
    token = _share(mine, a)
    assert len(token) >= 20 and _share(mine, a) == token != _share(mine, b)
    base = f"/api/v1/shared/{token}"
    assert visitor.get(base).json() == {
        "title": "视频 a", "youtube_url": "https://www.youtube.com/watch?v=x", "has_subtitles": True}
    part = visitor.get(f"{base}/video", headers={"Range": "bytes=0-3"})  # phones ask for pieces
    assert (part.status_code, part.content, part.headers["content-type"]) == (206, b"aaaa", "video/mp4")
    assert "no-cache" in part.headers["cache-control"] and "attachment" not in part.headers.get("content-disposition", "")
    assert "你好" in visitor.get(f"{base}/subtitles").text
    for path in ("/api/v1/dub/list", f"/api/v1/dub/{a}/video", "/api/v1/toolkit-jobs?tool=dub"):
        assert visitor.get(path).status_code == 401
    assert visitor.post(f"/api/v1/dub/{b}/share").status_code == 401
    assert visitor.delete(f"/api/v1/dub/{a}/share").status_code == 401
    listed = {d["id"]: d["share_token"] for d in mine.get("/api/v1/dub/list").json()}
    assert listed[a] == token


def test_a_link_that_was_switched_off_stays_off(world):
    mine, visitor, (a, _) = world
    old = _share(mine, a)
    assert mine.delete(f"/api/v1/dub/{a}/share").status_code == 204
    new = _share(mine, a)
    assert new != old
    for path in ("", "/video", "/subtitles"):
        assert visitor.get(f"/api/v1/shared/{old}{path}").status_code == 404
        assert visitor.get(f"/api/v1/shared/{new}{path}").status_code == 200


def test_the_link_ends_with_the_video(world):
    mine, visitor, (a, _) = world
    token = _share(mine, a)
    assert mine.delete(f"/api/v1/dub/{a}").status_code == 204
    assert visitor.get(f"/api/v1/shared/{token}/video").status_code == 404


@pytest.mark.parametrize("token", ["None", "null", "1", "%20", "x" * 5000])
def test_guesses_find_nothing(world, token):
    _, visitor, _ = world  # neither video is shared
    assert visitor.get(f"/api/v1/shared/{token}/video").status_code == 404
