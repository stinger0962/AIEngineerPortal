from pathlib import Path
from tempfile import mkdtemp
from shutil import rmtree

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.session import get_db
from app.main import app
from app.models.entities import DubVideo

TEST_DB_DIR = Path(mkdtemp(prefix="ai-engineer-dub-tests-"))
TEST_DB_PATH = TEST_DB_DIR / "test_dub.db"
TEST_DATABASE_URL = f"sqlite:///{TEST_DB_PATH.as_posix()}"

engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


def setup_module():
    # Only create the dub_videos table — other tables use JSONB which SQLite cannot compile.
    DubVideo.__table__.create(bind=engine, checkfirst=True)
    app.dependency_overrides[get_db] = override_get_db


def teardown_module():
    app.dependency_overrides.clear()
    engine.dispose()
    if TEST_DB_DIR.exists():
        rmtree(TEST_DB_DIR, ignore_errors=True)


client = TestClient(app)


def test_dub_generate_rejects_bad_url():
    r = client.post("/api/v1/dub/generate", json={"youtube_url": "https://vimeo.com/1", "voice_id": "random"})
    assert r.status_code == 422


def test_dub_list_returns_list():
    r = client.get("/api/v1/dub/list")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_dub_delete_missing_404():
    r = client.delete("/api/v1/dub/99999999")
    assert r.status_code == 404


def test_dub_upload_rejects_oversize(monkeypatch):
    # Shrink the cap so a tiny test file trips the server-side byte counter.
    import app.services.dub_service as dub
    monkeypatch.setattr(dub, "MAX_UPLOAD_BYTES", 4)

    files = {"file": ("clip.mp4", b"way more than four bytes", "video/mp4")}
    r = client.post("/api/v1/dub/generate-upload", files=files, data={"voice_id": "random"})
    assert r.status_code == 200  # SSE stream opens, error is carried inside it
    assert "error" in r.text
    assert "100MB" in r.text  # the user-facing oversize message


@pytest.mark.parametrize(("url", "canonical"), [
    ("https://www.youtube.com/shorts/aB1cD2eF3g4?si=fixture", "https://www.youtube.com/watch?v=aB1cD2eF3g4"),
    ("https://www.youtube.com/watch?v=aB1cD2eF3g4&t=30s", "https://www.youtube.com/watch?v=aB1cD2eF3g4&t=30s"),
    ("https://youtu.be/aB1cD2eF3g4?si=fixture", "https://youtu.be/aB1cD2eF3g4?si=fixture"),
])
def test_dub_generate_accepts_video_link(monkeypatch, url, canonical):
    from app.api.v1.routes import dub as route
    calls = []

    def probe(url):
        calls.append(("probe", url))
        return 12

    def download(url, tmp):
        calls.append(("download", url))
        return "Synthetic", str(Path(tmp) / "dummy.mp4")

    async def finish(*args, **kwargs):
        calls.append(("process", kwargs["source_url"]))
        yield {"data": '{"status":"done"}'}

    monkeypatch.setattr(route.dub_service, "purge_expired", lambda db: None)
    monkeypatch.setattr(route, "probe_duration", probe)
    monkeypatch.setattr(route, "download_video", download)
    monkeypatch.setattr(route, "_process_video", finish)

    r = client.post("/api/v1/dub/generate", json={
        "youtube_url": url,
        "voice_id": "random",
    })
    assert r.status_code == 200
    assert '"status":"done"' in r.text
    assert calls == [("probe", canonical), ("download", canonical), ("process", canonical)]
