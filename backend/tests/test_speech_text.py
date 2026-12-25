"""Timestamps come from where the audio is cut, so the cutting is what matters."""
import subprocess
from types import SimpleNamespace

import numpy as np
import pytest

from app.services import speech_text as svc


def test_pieces_are_cut_in_the_pauses():
    pauses = [7.3, 15.1, 24.0, 31.5]
    loudness = np.random.default_rng(1).uniform(1000, 3000, 40 * 50)
    for at in pauses:
        loudness[int(at * 50):int(at * 50) + 15] = 10
    pieces = svc.plan_pieces(loudness, 4, 12)
    assert len(pieces) == 5
    for (_, end), pause in zip(pieces, pauses):
        assert pause - 0.1 <= end <= pause + 0.4


def test_silence_is_neither_sent_nor_counted():
    loudness = np.concatenate([np.zeros(500), np.full(250, 2000.0), np.zeros(1500)])
    assert svc.plan_pieces(loudness, 4, 12) == [(9.9, 15.1)]


def test_transcribe_times_each_piece_and_resumes(monkeypatch, tmp_path):
    import openai

    audio = tmp_path / "a.mp4"  # 10 s tone, 2 s silence, 10 s tone
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    "aevalsrc='0.3*sin(440*2*PI*t)*(lt(t,10)+gt(t,12))':d=22", str(audio)], check=True)
    sent, broken = [], {1}

    def create(model, file, **k):
        sent.append(file.name)
        if len(sent) in broken:
            raise RuntimeError("timeout")
        return SimpleNamespace(text=f" text {len(sent)} ")

    client = SimpleNamespace(audio=SimpleNamespace(transcriptions=SimpleNamespace(create=create)))
    monkeypatch.setattr(openai, "OpenAI", lambda **k: client)
    monkeypatch.setattr(svc, "_CONCURRENCY", 1)
    with pytest.raises(RuntimeError):
        svc.transcribe(str(audio), tmp_path / "s", "k", min_s=8, max_s=14)
    cues = svc.transcribe(str(audio), tmp_path / "s", "k", min_s=8, max_s=14)
    assert [round(c["start"]) for c in cues] == [0, 12]
    assert cues[0]["text"].startswith("text")
    before = len(sent)
    assert svc.transcribe(str(audio), tmp_path / "s", "k", min_s=8, max_s=14) == cues
    assert len(sent) == before  # already paid for


def test_split_sentences_shares_the_time_by_length():
    cues = [{"start": 10, "end": 20, "text": "Version 2.5 is out. Try it now! 好的。再见"}]
    parts = svc.split_sentences(cues)
    assert [p["text"] for p in parts] == ["Version 2.5 is out.", "Try it now!", "好的。", "再见"]
    assert parts[0]["start"] == 10 and parts[-1]["end"] == pytest.approx(20, abs=0.05)
    assert all(a["end"] == b["start"] for a, b in zip(parts, parts[1:]))


def test_srt_has_short_lines_and_no_overlaps():
    srt = svc.to_subtitles([{"start": 0, "end": 5, "text": "one"}, {"start": 3, "end": 65.5, "text": "word " * 40}])
    lines = srt.splitlines()
    assert lines[:3] == ["1", "00:00:00,000 --> 00:00:03,000", "one"]
    assert max(len(l) for l in lines) <= 80
    assert "00:01:05,500" in srt


def test_paragraphs_keep_all_text_and_their_start():
    cues = [{"start": i, "end": i + 1, "text": f"Sentence {i} goes here."} for i in range(60)]
    paragraphs = svc.to_paragraphs(cues)
    assert " ".join(p["text"] for p in paragraphs) == " ".join(c["text"] for c in cues)
    assert len(paragraphs) > 2 and paragraphs[1]["start"] > 0


def test_chinese_paragraphs_are_shorter():
    cues = [{"start": i * 10, "end": i * 10 + 10, "text": "这是一句十个字的话。" * 5} for i in range(12)]
    assert [p["start"] for p in svc.to_paragraphs(cues)] == [0, 30, 60, 90]


def test_code_in_a_subtitle_is_not_taken_for_markup():
    cues = [{"start": 0, "end": 2, "text": "写一个 <div>，a < b & c"}]
    assert "写一个 &lt;div&gt;，a &lt; b &amp; c" in svc.to_subtitles(cues, "vtt")
    assert "写一个 <div>，a < b & c" in svc.to_subtitles(cues, "srt")
