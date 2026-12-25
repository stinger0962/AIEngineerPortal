"""炼, 织 and 录 end to end as background jobs, with real ffmpeg and faked services."""
import subprocess

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.entities import PodcastEpisode, ScribeTranscript, Summary, ToolkitJob
from app.services import (
    podcast_job, podcast_service, scribe_job, summary_job, summary_service, toolkit_jobs as jobs, tts,
)


REPLY = "标题：题\n概括：一句话\n## h\n- p [0:00]"


def _video(text):
    return {"title": "Title", "source": "captions", "cues": [{"start": 0, "end": 9, "text": text}]}


@pytest.fixture
def run(monkeypatch, tmp_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (ToolkitJob, PodcastEpisode, Summary, ScribeTranscript):
        model.__table__.create(bind=engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(jobs, "SessionLocal", session)
    monkeypatch.setattr(jobs, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(jobs, "_handlers", {
        "podcast": podcast_job.run, "summary": summary_job.run, "scribe": scribe_job.run})
    monkeypatch.setattr(podcast_service, "AUDIO_DIR", tmp_path / "audio")
    monkeypatch.setattr(tts, "MIN_INTERVAL", 0)
    jobs._stop.clear()
    models = {"podcast": PodcastEpisode, "summary": Summary, "scribe": ScribeTranscript}

    def go(tool, params=None, job_id=None):
        with session() as db:
            if job_id:
                jobs.retry(db, db.get(ToolkitJob, job_id))
            else:
                job_id = jobs.enqueue(db, tool, params).id
        jobs.run_job(job_id)
        with session() as db:
            job = db.get(ToolkitJob, job_id)
            return job, db.get(models[tool], job.result_id) if job.result_id else None

    return go


def test_dialogue_episode_rewords_a_refused_line(run, monkeypatch, tmp_path):
    clip = tmp_path / "clip.mp3"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=d=2:sample_rate=32000", str(clip)], check=True)
    spoken, claude = [], []
    broken = {"第二句。"}

    def fake_tts(text, voice, *a, **k):
        spoken.append((text, voice))
        if text in broken:
            raise ValueError("MiniMax TTS error 2013: bad request")
        return clip.read_bytes()

    monkeypatch.setattr(podcast_job, "get_transcript", lambda ctx, url: _video("word " * 100))
    monkeypatch.setattr(podcast_service, "generate_script",
                        lambda *a: claude.append(1) or "主持人A：第一句。\n主持人B：第二句。\n主持人A：第三句。")
    monkeypatch.setattr(podcast_service, "get_chinese_title", lambda *a: "标题")
    monkeypatch.setattr(podcast_service, "_tts_bytes", fake_tts)

    monkeypatch.setattr(podcast_service, "reword", lambda text, *ai: "换个说法。")
    job, item = run("podcast", {"youtube_url": "u", "minutes": 5, "format": "dialogue", "voice_id": "random"})
    assert job.status == "done", job.detail
    assert sorted(text for text, _ in spoken) == ["换个说法。", "第一句。", "第三句。", "第二句。"]  # each paid once
    assert claude == [1]
    assert (item.video_title, item.duration_secs) == ("标题", 6)
    assert (tmp_path / "audio" / f"{item.id}.mp3").stat().st_size > 10_000

    # Refused whatever the wording: the retry must write a new script, not loop forever.
    broken.add("换个说法。")
    job, _ = run("podcast", {"youtube_url": "v", "minutes": 5, "format": "dialogue", "voice_id": "random"})
    assert job.status == "failed" and "重新写稿" in job.error
    broken.clear()
    job, _ = run("podcast", job_id=job.id)
    assert job.status == "done" and claude == [1, 1, 1]


def test_an_unavailable_voice_costs_nothing(run, monkeypatch):
    monkeypatch.setattr(podcast_job, "get_transcript", lambda *a: pytest.fail("fetched before the voice was checked"))
    job, _ = run("podcast", {"youtube_url": "u", "minutes": 5, "format": "single", "voice_id": "Me_01"})
    assert job.status == "failed" and "嗓音" in job.error


def test_summary_job_saves_the_result(run, monkeypatch):
    monkeypatch.setattr(summary_job, "ingest", lambda kind, value: ("", "字" * 300))
    monkeypatch.setattr(summary_service, "ask", lambda *a, **k: REPLY)
    job, item = run("summary", {"source_type": "text", "value": "字" * 300, "output_type": "summary", "title": "字"})
    assert job.status == "done", job.detail
    assert (item.title, item.tldr, item.char_count, item.source_url) == ("题", "一句话", 300, None)


def test_youtube_summary_reads_the_shared_transcript(run, monkeypatch):
    prompts = []
    monkeypatch.setattr(summary_job, "get_transcript", lambda ctx, url: _video("spoken words " * 50))
    monkeypatch.setattr(summary_service, "ask", lambda prompt, *a, **k: prompts.append(prompt) or REPLY)
    job, item = run("summary", {"source_type": "youtube", "value": "u", "output_type": "summary", "title": "u"})
    assert (job.status, item.title, item.source_url) == ("done", "Title", "u")
    assert "[0:00] spoken words" in prompts[0] and "视频时间" in prompts[0]


def test_scribe_job_keeps_the_timing(run, monkeypatch):
    monkeypatch.setattr(scribe_job, "get_transcript", lambda ctx, url: _video("Hello there."))
    job, item = run("scribe", {"youtube_url": "u"})
    assert (job.status, item.transcript, item.source) == ("done", "Hello there.", "captions")
    assert item.cues[0]["end"] == 9
