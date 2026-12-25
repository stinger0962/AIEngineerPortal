from pathlib import Path
from tempfile import mkdtemp
from shutil import rmtree

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.session import get_db
from app.main import app
from app.models.entities import DubVideo, ToolkitHealth, ToolkitJob
from app.services import toolkit_jobs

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
    ToolkitJob.__table__.create(bind=engine, checkfirst=True)
    ToolkitHealth.__table__.create(bind=engine, checkfirst=True)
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


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    monkeypatch.setattr(toolkit_jobs, "WORK_DIR", tmp_path / "work")
    yield
    with TestingSessionLocal() as db:
        db.query(ToolkitJob).delete()
        db.commit()


def test_dub_upload_rejects_oversize(monkeypatch, tmp_path):
    # Shrink the cap so a tiny test file trips the server-side byte counter.
    import app.services.dub_service as dub
    monkeypatch.setattr(dub, "MAX_UPLOAD_BYTES", 4)

    files = {"file": ("clip.mp4", b"way more than four bytes", "video/mp4")}
    r = client.post("/api/v1/dub/generate-upload", files=files, data={"voice_id": "random"})
    assert r.status_code == 413
    assert "95MB" in r.json()["detail"]
    assert list((tmp_path / "work").iterdir()) == []  # nothing left behind


def test_dub_upload_rejects_a_file_that_is_not_a_video(tmp_path):
    files = {"file": ("notes.mp4", b"hello", "video/mp4")}
    r = client.post("/api/v1/dub/generate-upload", files=files)
    assert r.status_code == 422
    assert "无法识别" in r.json()["detail"]
    assert list((tmp_path / "work").iterdir()) == []


def test_dub_upload_is_stored_and_queued(monkeypatch, tmp_path):
    from app.services import dub_service
    monkeypatch.setattr(dub_service, "probe_local_duration", lambda path: 30)
    monkeypatch.setattr(dub_service, "require_picture_and_sound", lambda path: None)

    files = {"file": ("我的视频.MOV", b"video bytes", "video/quicktime")}
    r = client.post("/api/v1/dub/generate-upload", files=files, data={"voice_id": "random"})
    assert r.status_code == 202
    job = r.json()
    assert (job["status"], job["source"]) == ("queued", "我的视频")
    [stored] = (tmp_path / "work").glob("incoming-*/upload.mov")
    assert stored.read_bytes() == b"video bytes"

    client.post(f"/api/v1/toolkit-jobs/{job['id']}/cancel")
    assert not stored.exists()


def test_dub_upload_without_a_picture_is_refused_before_paying(tmp_path):
    import subprocess
    sound = tmp_path / "sound.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=d=2", str(sound)], check=True)
    r = client.post("/api/v1/dub/generate-upload", files={"file": ("a.mp4", sound.read_bytes(), "video/mp4")})
    assert r.status_code == 422 and "没有画面" in r.json()["detail"]


def test_uploading_the_same_file_again_does_not_pay_twice(monkeypatch, tmp_path):
    """A phone that loses the answer says "failed"; the second try must find the first."""
    from app.services import dub_service
    monkeypatch.setattr(dub_service, "probe_local_duration", lambda path: 30)
    monkeypatch.setattr(dub_service, "require_picture_and_sound", lambda path: None)

    def send(voice):
        files = {"file": ("a.mp4", b"video bytes", "video/mp4")}
        return client.post("/api/v1/dub/generate-upload", files=files, data={"voice_id": voice}).json()["id"]

    first = send("random")
    assert send("random") == first
    assert len(list((tmp_path / "work").iterdir())) == 1
    assert send("Arrogant_Miss") != first


def test_every_failed_job_stays_until_it_is_put_away(tmp_path):
    with TestingSessionLocal() as db:
        db.add_all([ToolkitJob(tool="dub", params={"youtube_url": str(n)}, status=status, error="x")
                    for n, status in enumerate(["failed", "failed", "done", "cancelled", "running"])])
        db.commit()
    jobs = client.get("/api/v1/toolkit-jobs", params={"tool": "dub"}).json()
    assert [j["status"] for j in jobs] == ["running", "failed", "failed"]
    client.post(f"/api/v1/toolkit-jobs/{jobs[-1]['id']}/cancel")
    assert len(client.get("/api/v1/toolkit-jobs", params={"tool": "dub"}).json()) == 2


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/shorts/aB1cD2eF3g4?si=fixture",
    "https://www.youtube.com/watch?v=aB1cD2eF3g4&t=30s",
    "https://youtu.be/aB1cD2eF3g4?si=fixture",
])
def test_dub_generate_queues_one_job_per_video(url):
    first = client.post("/api/v1/dub/generate", json={"youtube_url": url, "voice_id": "random"})
    again = client.post("/api/v1/dub/generate", json={"youtube_url": url, "voice_id": "random"})
    assert first.status_code == 202
    assert first.json()["source"] == "https://www.youtube.com/watch?v=aB1cD2eF3g4"
    assert again.json()["id"] == first.json()["id"]  # a double tap doesn't pay twice

    listed = client.get("/api/v1/toolkit-jobs", params={"tool": "dub"}).json()
    assert [j["id"] for j in listed] == [first.json()["id"]]


def test_dub_queue_is_limited():
    for n in range(toolkit_jobs.MAX_ACTIVE_PER_TOOL):
        assert client.post("/api/v1/dub/generate", json={"youtube_url": f"https://youtu.be/aB1cD2eF3g{n}"}).status_code == 202
    r = client.post("/api/v1/dub/generate", json={"youtube_url": "https://youtu.be/aB1cD2eF3gX"})
    assert r.status_code == 429
    assert "排队" in r.json()["detail"]


def test_missing_job_is_404():
    assert client.get("/api/v1/toolkit-jobs/999").status_code == 404


def test_script_review_over_http(tmp_path):
    from app.services import dub_job
    with TestingSessionLocal() as db:
        job = ToolkitJob(tool="dub", params={"youtube_url": "u", "review": True}, status="review")
        db.add(job)
        db.commit()
        job_id = job.id
    folder = toolkit_jobs.work_dir(job_id)
    folder.mkdir(parents=True)
    (folder / "script.json").write_text('[{"start":0,"end":2,"source":"Hi","zh":"你好","limit":9}]')
    script = client.get(f"/api/v1/dub/jobs/{job_id}/script").json()
    assert script["lines"] == [{"start": 0, "source": "Hi", "zh": "你好", "limit": 9}]
    assert client.post(f"/api/v1/dub/jobs/{job_id}/script", json={"lines": []}).status_code == 409
    done = client.post(f"/api/v1/dub/jobs/{job_id}/script", json={"lines": ["您好"]})
    assert done.json()["status"] == "queued" and dub_job.read_script(job_id)[0]["zh"] == "您好"
    assert client.get(f"/api/v1/dub/jobs/{job_id}/script").status_code == 404


def test_subtitles_as_srt_and_vtt():
    with TestingSessionLocal() as db:
        item = DubVideo(title="t", voice_id="v", video_path="/x", cues=[{"start": 1, "end": 3, "text": "先打开设置。再选模型。"}])
        old = DubVideo(title="t", voice_id="v", video_path="/x")
        db.add_all([item, old])
        db.commit()
        ids = item.id, old.id
    srt = client.get(f"/api/v1/dub/{ids[0]}/subtitles").text
    assert "00:00:01,000 --> 00:00:02,090\n先打开设置。" in srt
    vtt = client.get(f"/api/v1/dub/{ids[0]}/subtitles", params={"format": "vtt"})
    assert vtt.text.startswith("WEBVTT\n\n1\n00:00:01.000 -->") and vtt.headers["content-type"].startswith("text/vtt")
    assert client.get(f"/api/v1/dub/{ids[1]}/subtitles").status_code == 404
    with TestingSessionLocal() as db:
        db.query(DubVideo).delete()
        db.commit()


def test_health_of_the_daily_check():
    path = "/api/v1/toolkit-jobs/health"
    assert client.get(path).json() == {"checked_at": None, "failures_in_a_row": 0, "error": None}
    with TestingSessionLocal() as db:
        db.add(ToolkitHealth(name="youtube_download", failures=2, error="403"))
        db.commit()
    assert client.get(path).json()["failures_in_a_row"] == 2


def test_the_list_says_when_a_video_will_be_deleted():
    from datetime import datetime, timedelta

    with TestingSessionLocal() as db:
        db.add(DubVideo(title="t", voice_id="v", video_path="/nowhere",
                        created_at=datetime.utcnow() - timedelta(days=80, hours=-1)))
        db.commit()
    assert client.get("/api/v1/dub/list").json()[0]["days_left"] == 10


def test_one_dub_by_id():
    with TestingSessionLocal() as db:
        item = DubVideo(title="单独一条", voice_id="v", video_path="/x")
        db.add(item)
        db.commit()
        item_id = item.id
    found = client.get(f"/api/v1/dub/{item_id}")
    assert found.status_code == 200
    assert found.json() in client.get("/api/v1/dub/list").json()
    assert client.get("/api/v1/dub/999999").status_code == 404


def test_an_expired_dub_has_no_page():
    from datetime import datetime, timedelta

    with TestingSessionLocal() as db:
        expired = DubVideo(title="过期", voice_id="v", video_path="/x", created_at=datetime.utcnow() - timedelta(days=91))
        db.add(expired)
        db.commit()
        expired_id = expired.id
    assert client.get(f"/api/v1/dub/{expired_id}").status_code == 404
