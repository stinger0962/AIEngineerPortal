"""The whole dub pipeline with real ffmpeg; YouTube, Whisper, Claude and MiniMax are faked."""
import shutil
import subprocess

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.entities import DubVideo, ToolkitJob
from app.services import dub_job, dub_service as dub, podcast_service, toolkit_jobs as jobs

SEGMENTS = [
    {"start": 0.0, "end": 2.0, "text": "First sentence."},
    {"start": 4.0, "end": 6.0, "text": "Second sentence."},
    {"start": 8.0, "end": 10.0, "text": "Third sentence."},
]


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)


def _level(path, start, length):
    """Mean volume in dB of one stretch of the file."""
    err = subprocess.run(
        ["ffmpeg", "-hide_banner", "-ss", str(start), "-t", str(length), "-i", str(path),
         "-af", "volumedetect", "-vn", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(err.split("mean_volume:")[1].split("dB")[0])


@pytest.fixture
def world(monkeypatch, tmp_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    ToolkitJob.__table__.create(bind=engine)
    DubVideo.__table__.create(bind=engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(jobs, "SessionLocal", session)
    monkeypatch.setattr(jobs, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(dub_job, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(jobs, "_handlers", {"dub": dub_job.run})
    monkeypatch.setattr(dub, "DUB_DIR", tmp_path / "videos")
    monkeypatch.setattr(dub, "_TTS_MIN_INTERVAL", 0)
    monkeypatch.setattr(dub_job, "MIN_FREE_BYTES", 0)
    jobs._stop.clear()

    source = tmp_path / "source.mp4"
    _ffmpeg("-f", "lavfi", "-i", "testsrc=d=12:s=320x240:r=10", "-f", "lavfi", "-i", "sine=f=200:d=12",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(source))
    clip = tmp_path / "clip.mp3"
    _ffmpeg("-f", "lavfi", "-i", "sine=f=800:d=2:sample_rate=32000", "-af", "volume=10dB", str(clip))

    class World:
        calls = {"download": 0, "whisper": 0, "claude": 0, "tts": []}
        zh = ["第一句", "第二句", "第三句"]
        tts_error = {}

    w = World()
    w.calls = {"download": 0, "whisper": 0, "claude": 0, "tts": []}
    w.session, w.tmp, w.source = session, tmp_path, source

    def download(url, out, progress=None):
        w.calls["download"] += 1
        progress(5_000_000, 10_000_000)
        return "标题", shutil.copy(source, f"{out}/dub.mp4")

    def whisper(path, key):
        w.calls["whisper"] += 1
        return SEGMENTS

    def claude(segments, key, model, on_progress, partial):
        w.calls["claude"] += 1
        return list(w.zh)

    def tts(text, *a, **k):
        w.calls["tts"].append(text)
        if text in w.tts_error:
            raise ValueError(w.tts_error[text])
        return clip.read_bytes()

    monkeypatch.setattr(dub, "probe_duration", lambda url: 12)
    monkeypatch.setattr(dub, "download_video", download)
    monkeypatch.setattr(dub, "extract_segments", whisper)
    monkeypatch.setattr(dub, "translate_segments", claude)
    monkeypatch.setattr(podcast_service, "_tts_bytes", tts)

    def start(**params):
        with session() as db:
            return jobs.enqueue(db, "dub", {"voice_id": "random", **params}).id

    def result(job_id):
        with session() as db:
            job = db.get(ToolkitJob, job_id)
            return job, db.get(DubVideo, job.result_id) if job.result_id else None

    w.start, w.result = start, result
    return w


def test_link_becomes_a_dubbed_video(world):
    job_id = world.start(youtube_url="https://www.youtube.com/watch?v=aB1cD2eF3g4")
    jobs.run_job(job_id)
    job, item = world.result(job_id)
    assert job.status == "done", job.detail
    assert (item.title, item.duration_secs) == ("标题", 12)
    assert item.notes["missing"] == []
    path = world.tmp / "videos" / f"{item.id}.mp4"
    assert item.video_path == str(path) and dub._video_codec(str(path)) == "h264"
    # The voice sits where the sentences are; in the gaps only the lowered original is left.
    assert _level(path, 4.2, 1.5) > _level(path, 6.5, 1.0) + 10
    assert not jobs.work_dir(job_id).exists()


def test_retry_only_pays_for_what_is_missing(world):
    world.tts_error = {"第三句": "MiniMax TTS error 1008: insufficient balance"}
    job_id = world.start(youtube_url="u")
    jobs.run_job(job_id)
    job, _ = world.result(job_id)
    assert job.status == "failed" and "余额不足" in job.error

    world.tts_error = {}
    world.calls["tts"].clear()
    with world.session() as db:
        jobs.retry(db, db.get(ToolkitJob, job_id))
    jobs.run_job(job_id)
    job, item = world.result(job_id)
    assert job.status == "done", job.detail
    assert "第三句" in world.calls["tts"] and "你好" not in world.calls["tts"]
    assert (world.calls["download"], world.calls["whisper"], world.calls["claude"]) == (1, 1, 1)


def test_missing_lines_are_listed_by_time(world):
    world.zh = ["第一句", "", "第三句"]
    world.tts_error = {"第三句": "MiniMax TTS error 1026: sensitive"}
    job_id = world.start(youtube_url="u")
    jobs.run_job(job_id)
    job, item = world.result(job_id)
    assert job.status == "done", job.detail
    assert item.notes["missing"] == [{"start": 4, "reason": "translate"}, {"start": 8, "reason": "voice"}]


def test_uploaded_file_in_an_old_format_is_converted(world):
    folder = jobs.WORK_DIR / "incoming-1"
    folder.mkdir(parents=True)
    _ffmpeg("-i", str(world.source), "-c:v", "mpeg4", "-c:a", "aac", str(folder / "upload.mkv"))
    job_id = world.start(upload="incoming-1/upload.mkv", title="手机视频")
    jobs.run_job(job_id)
    job, item = world.result(job_id)
    assert job.status == "done", job.detail
    assert (item.title, item.youtube_url, world.calls["download"]) == ("手机视频", None, 0)
    assert dub._video_codec(item.video_path) == "h264"
    assert not folder.exists()


def test_refuses_to_start_when_the_disk_is_nearly_full(world, monkeypatch):
    monkeypatch.setattr(dub_job, "MIN_FREE_BYTES", 10 ** 18)
    job_id = world.start(youtube_url="u")
    jobs.run_job(job_id)
    assert "空间不够" in world.result(job_id)[0].error
    assert world.calls["download"] == 0
