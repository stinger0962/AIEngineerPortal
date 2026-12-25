"""Speech -> timed text, for the 造 tools.

OpenAI's current transcription model returns no timestamps (whisper-1, which did,
shuts down on 2027-02-26). So the audio is cut at its quietest moments into short
pieces, and each piece's position is the timestamp of its text.
"""
from __future__ import annotations

import html
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from app.services.toolkit_jobs import JobInterrupted, stopping

MODEL = os.getenv("OPENAI_TRANSCRIBE_MODEL", "gpt-transcribe")
_RATE = 16000
_FRAME = _RATE // 50        # 20 ms
_SILENCE_RMS = 60           # out of 32768; below this there is nothing to hear
_CONCURRENCY = 4

Cue = Dict  # {"start": seconds, "end": seconds, "text": str}


def _loudness(audio_path: str) -> np.ndarray:
    """RMS of every 20 ms, read in small blocks so a two-hour file stays cheap."""
    proc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-i", audio_path, "-map", "0:a:0", "-f", "s16le", "-ac", "1", "-ar", str(_RATE), "pipe:1"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    assert proc.stdout is not None
    blocks = []
    with proc.stdout as stream:
        while data := stream.read(_FRAME * 2 * 3000):
            samples = np.frombuffer(data[: len(data) // 2 * 2], dtype=np.int16).astype(np.float32)
            samples = np.pad(samples, (0, -len(samples) % _FRAME))
            blocks.append(np.sqrt((samples.reshape(-1, _FRAME) ** 2).mean(axis=1)))
    if proc.wait() != 0 or not blocks:
        raise ValueError("这个视频没有可用的声音。")
    return np.concatenate(blocks)


def plan_pieces(loudness: np.ndarray, min_s: float, max_s: float) -> List[Tuple[float, float]]:
    """Cut points at the quietest moment between min_s and max_s after the last one.
    Leading and trailing silence is trimmed off and silent pieces are dropped."""
    smooth = np.convolve(loudness, np.ones(11) / 11, mode="same")  # ~0.2 s: a pause, not a consonant
    pieces, start, total = [], 0, len(loudness)
    low, high = int(min_s * 50), int(max_s * 50)
    while start < total:
        if total - start <= high:
            end = total
        else:
            end = start + low + int(np.argmin(smooth[start + low:start + high]))
        heard = np.flatnonzero(loudness[start:end] > _SILENCE_RMS)
        if len(heard):
            first = max(start + int(heard[0]) - 5, start)
            last = min(start + int(heard[-1]) + 10, end)
            pieces.append((first / 50, last / 50))
        start = end
    return pieces


def transcribe(
    audio_path: str, out_dir: Path, api_key: str, *,
    min_s: float, max_s: float, keywords: Optional[List[str]] = None,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> List[Cue]:
    """[{start, end, text}] in the spoken language. Each piece's text is kept in
    out_dir, so a retry only sends what is missing."""
    from openai import OpenAI

    out_dir.mkdir(parents=True, exist_ok=True)
    pieces = plan_pieces(_loudness(audio_path), min_s, max_s)
    if not pieces:
        raise ValueError("没有听到说话的内容。")
    client = OpenAI(api_key=api_key, timeout=120, max_retries=4)

    def one(piece: Tuple[float, float]) -> str:
        start, end = piece
        saved = out_dir / f"{start:.2f}-{end:.2f}.txt"
        if saved.exists():
            return saved.read_text(encoding="utf-8")
        clip = saved.with_suffix(".mp3")
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.2f}", "-t", f"{end - start:.2f}", "-i", audio_path,
             "-map", "0:a:0", "-ac", "1", "-ar", str(_RATE), "-b:a", "48k", str(clip)],
            check=True, capture_output=True,
        )
        extra = {"keywords": keywords} if keywords else {}
        with open(clip, "rb") as fh:
            text = (client.audio.transcriptions.create(model=MODEL, file=fh, **extra).text or "").strip()
        clip.unlink()
        tmp = saved.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(saved)
        return text

    cues: List[Cue] = []
    with ThreadPoolExecutor(max_workers=_CONCURRENCY) as ex:
        futures = [ex.submit(one, piece) for piece in pieces]
        try:
            for n, (piece, future) in enumerate(zip(pieces, futures), start=1):
                text = future.result()
                if stopping():
                    raise JobInterrupted()
                if text:
                    cues.append({"start": round(piece[0], 2), "end": round(piece[1], 2), "text": text})
                if on_progress:
                    on_progress(n, len(pieces))
        except BaseException:
            ex.shutdown(wait=True, cancel_futures=True)
            raise
    if not cues:
        raise ValueError("没有听到说话的内容。")
    return cues


_SENTENCE_RE = re.compile(r".+?(?:[.!?](?=\s)|[。！？]|$)", re.S)


def split_sentences(cues: List[Cue], max_chars: int = 10_000) -> List[Cue]:
    """One cue per sentence (and per max_chars at a word or comma), sharing the
    original cue's time by length. Good enough to anchor a line of speech."""
    out: List[Cue] = []
    for cue in cues:
        parts: List[str] = []
        for sentence in _SENTENCE_RE.findall(cue["text"]):
            sentence = sentence.strip()
            while len(sentence) > max_chars:
                cut = max(sentence.rfind(mark, 0, max_chars) for mark in (" ", "，", "、", ","))
                cut = cut + 1 if cut > max_chars // 3 else max_chars
                parts.append(sentence[:cut].strip())
                sentence = sentence[cut:].strip()
            if sentence:
                parts.append(sentence)
        total = sum(len(p) for p in parts) or 1
        at, per_char = float(cue["start"]), (cue["end"] - cue["start"]) / total
        for part in parts:
            end = at + len(part) * per_char
            out.append({"start": round(at, 2), "end": round(end, 2), "text": part})
            at = end
    return out


def close_overlaps(cues: List[Cue]) -> List[Cue]:
    """YouTube's generated captions roll: each stays up while the next one appears.
    End every cue when the next begins, so its text gets the right moment."""
    return [
        {**cue, "end": min(cue["end"], cues[i + 1]["start"]) if i + 1 < len(cues) else cue["end"]}
        for i, cue in enumerate(cues)
    ]


def to_subtitles(cues: List[Cue], kind: str = "srt", max_chars: int = 80) -> str:
    """Subtitle file, "srt" or "vtt"."""
    def stamp(seconds: float) -> str:
        ms = int(round(seconds * 1000))
        mark = "," if kind == "srt" else "."
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{mark}{ms % 1000:03d}"

    lines = split_sentences(close_overlaps(cues), max_chars=max_chars)
    blocks = [] if kind == "srt" else ["WEBVTT\n"]
    for n, cue in enumerate(lines):
        end = min(cue["end"], lines[n + 1]["start"]) if n + 1 < len(lines) else cue["end"]
        # WebVTT reads <div> as markup and shows nothing.
        text = cue["text"] if kind == "srt" else html.escape(cue["text"], quote=False)
        blocks.append(f"{n + 1}\n{stamp(cue['start'])} --> {stamp(max(end, cue['start'] + 0.2))}\n{text}\n")
    return "\n".join(blocks)


def to_paragraphs(cues: List[Cue]) -> List[Dict]:
    """[{"start", "text"}] for reading: cues joined into paragraphs of roughly half a
    minute, ending at a sentence end where the text has punctuation."""
    sample = "".join(c["text"] for c in cues[:50])
    dense = len(re.findall(r"[\u3040-\u30ff\u4e00-\u9fff]", sample)) > len(sample) * 0.3
    size = 150 if dense else 350  # a Chinese character says as much as a few letters
    out: List[Dict] = []
    current: Optional[Dict] = None
    for cue in cues:
        if current is None:
            current = {"start": cue["start"], "text": cue["text"]}
        else:
            current["text"] += " " + cue["text"]
        length = len(current["text"])
        if length >= size * 2 or (length >= size and current["text"].endswith((".", "!", "?", "。", "！", "？"))):
            out.append(current)
            current = None
    if current:
        out.append(current)
    return out


def clock(seconds: float) -> str:
    """75 -> "1:15", 3700 -> "1:01:40"."""
    s = int(seconds)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"
