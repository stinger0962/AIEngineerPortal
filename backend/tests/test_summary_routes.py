from pathlib import Path
from tempfile import mkdtemp
from shutil import rmtree

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.session import get_db
from app.main import app
from app.models.entities import Summary, ToolkitJob
from app.services import toolkit_jobs

TEST_DB_DIR = Path(mkdtemp(prefix="ai-engineer-summary-tests-"))
TEST_DB_PATH = TEST_DB_DIR / "test_summary.db"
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
    # Only create the summaries table — other tables use JSONB which SQLite cannot compile.
    Summary.__table__.create(bind=engine, checkfirst=True)
    ToolkitJob.__table__.create(bind=engine, checkfirst=True)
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



def test_generate_rejects_bad_source_type():
    r = client.post("/api/v1/summary/generate", json={"source_type": "pdf", "value": "x"})
    assert r.status_code == 422


def test_generate_rejects_empty_value():
    r = client.post("/api/v1/summary/generate", json={"source_type": "text", "value": "  "})
    assert r.status_code == 422


def test_list_summaries_returns_list():
    r = client.get("/api/v1/summary/list")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_delete_missing_summary_404():
    r = client.delete("/api/v1/summary/99999999")
    assert r.status_code == 404


def test_generate_rejects_bad_output_type():
    r = client.post("/api/v1/summary/generate", json={"source_type": "text", "value": "x", "output_type": "podcast"})
    assert r.status_code == 422


def test_generate_queues_and_shows_only_the_start_of_pasted_text():
    text = "一段私人笔记。" * 50
    r = client.post("/api/v1/summary/generate", json={"source_type": "text", "value": text})
    assert r.status_code == 202
    assert r.json()["source"] == text[:30] + "…"


def test_generate_rejects_a_youtube_source_that_is_not_a_video():
    r = client.post("/api/v1/summary/generate", json={"source_type": "youtube", "value": "https://vimeo.com/1"})
    assert r.status_code == 422


LONG = "这是一段正文。" * 40


@pytest.mark.parametrize(("source_type", "value", "expected"), [
    ("web", "看看这篇 https://example.com/a?b=1，写得好", ("web", "https://example.com/a?b=1")),
    ("web", "example.com/a", ("web", "https://example.com/a")),
    ("web", "https://youtu.be/aB1cD2eF3g4", ("youtube", "https://www.youtube.com/watch?v=aB1cD2eF3g4")),
    ("text", " https://youtu.be/aB1cD2eF3g4 ", ("youtube", "https://www.youtube.com/watch?v=aB1cD2eF3g4")),
    ("text", "标题\nhttps://mp.weixin.qq.com/s/abc", ("web", "https://mp.weixin.qq.com/s/abc")),
    ("text", LONG + "https://example.com/a", ("text", LONG + "https://example.com/a")),
    ("text", "字" * 190 + " https://t.co/abcdef", ("text", "字" * 190 + " https://t.co/abcdef")),
    ("text", "字" * 120 + " https://example.com/a", ("web", "https://example.com/a")),
    ("web", LONG + "参考 https://example.com/a", ("text", LONG + "参考 https://example.com/a")),
    ("web", "正文 https://example.com/a 视频 https://youtu.be/aB1cD2eF3g4", ("web", "https://example.com/a")),
])
def test_what_was_pasted_decides_how_it_is_read(source_type, value, expected):
    job = client.post("/api/v1/summary/generate", json={"source_type": source_type, "value": value})
    assert job.status_code == 202, job.text
    with TestingSessionLocal() as db:
        params = db.get(ToolkitJob, job.json()["id"]).params
    assert (params["source_type"], params["value"]) == expected


@pytest.mark.parametrize(("source_type", "value", "message"), [
    ("text", "太短了", "太短"), ("web", "不是链接", "网页链接"), ("youtube", "https://example.com/a", "YouTube 链接")])
def test_what_cannot_work_is_refused_at_once(source_type, value, message):
    r = client.post("/api/v1/summary/generate", json={"source_type": source_type, "value": value})
    assert r.status_code == 422 and message in r.json()["detail"]
