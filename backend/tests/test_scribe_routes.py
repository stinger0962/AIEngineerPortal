from pathlib import Path
from shutil import rmtree
from tempfile import mkdtemp

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.session import get_db
from app.main import app
from app.models.entities import ScribeTranscript, ToolkitJob, VideoTranscript
from app.services import toolkit_jobs

TEST_DB_DIR = Path(mkdtemp(prefix="ai-engineer-scribe-tests-"))
TEST_DB_PATH = TEST_DB_DIR / "test_scribe.db"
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
    ScribeTranscript.__table__.create(bind=engine, checkfirst=True)
    ToolkitJob.__table__.create(bind=engine, checkfirst=True)
    VideoTranscript.__table__.create(bind=engine, checkfirst=True)
    app.dependency_overrides[get_db] = override_get_db


def teardown_module():
    app.dependency_overrides.clear()
    engine.dispose()
    if TEST_DB_DIR.exists():
        rmtree(TEST_DB_DIR, ignore_errors=True)


client = TestClient(app)


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    monkeypatch.setattr(toolkit_jobs, "WORK_DIR", tmp_path / "work")
    yield
    with TestingSessionLocal() as db:
        db.query(ToolkitJob).delete()
        db.commit()



def test_scribe_generate_rejects_bad_url():
    r = client.post("/api/v1/scribe/generate", json={"youtube_url": "https://vimeo.com/1"})
    assert r.status_code == 422


def test_scribe_list_returns_list():
    r = client.get("/api/v1/scribe/list")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_scribe_delete_missing_404():
    r = client.delete("/api/v1/scribe/99999999")
    assert r.status_code == 404


def test_scribe_generate_accepts_raw_shorts_share():
    r = client.post("/api/v1/scribe/generate", json={
        "youtube_url": "https://m.youtube.com/shorts/aB1cD2eF3g4?si=fixture",
    })
    assert r.status_code == 202
    assert (r.json()["tool"], r.json()["source"]) == ("scribe", "https://www.youtube.com/watch?v=aB1cD2eF3g4")


def test_scribe_download_as_subtitles():
    with TestingSessionLocal() as db:
        timed = ScribeTranscript(youtube_url="u", title="t", transcript="Hi.", char_count=3,
                                 cues=[{"start": 1, "end": 2, "text": "Hi."}], source="captions")
        old = ScribeTranscript(youtube_url="u", title="t", transcript="Old.", char_count=4)
        db.add_all([timed, old])
        db.commit()
        ids = (timed.id, old.id)
    srt = client.get(f"/api/v1/scribe/{ids[0]}/download", params={"format": "srt"})
    assert "00:00:01,000 --> 00:00:02,000\nHi." in srt.text
    assert "scribe-" in srt.headers["content-disposition"] and ".srt" in srt.headers["content-disposition"]
    assert client.get(f"/api/v1/scribe/{ids[1]}/download", params={"format": "srt"}).status_code == 404
    assert client.get(f"/api/v1/scribe/{ids[1]}/download").text == "Old."
    listed = {row["id"]: row for row in client.get("/api/v1/scribe/list").json()}
    assert listed[ids[0]]["paragraphs"] == [{"start": 1, "text": "Hi."}]
    assert listed[ids[1]]["paragraphs"] is None


@pytest.mark.parametrize(("source", "left"), [("captions", 0), ("audio", 1)])
def test_deleting_a_transcript_forgets_captions_but_not_paid_work(source, left):
    url = "https://www.youtube.com/watch?v=aB1cD2eF3g4"
    with TestingSessionLocal() as db:
        item = ScribeTranscript(youtube_url=url, title="t", transcript="wrong", char_count=5)
        db.add_all([item, VideoTranscript(video_id="aB1cD2eF3g4", title="t", source=source, cues=[])])
        db.commit()
        item_id = item.id
    assert client.delete(f"/api/v1/scribe/{item_id}").status_code == 204
    with TestingSessionLocal() as db:
        assert db.query(VideoTranscript).delete() == left
        db.commit()
