"""MiniMax speech for the 造 tools: paced, retried, and never paid for twice."""
from __future__ import annotations

import hashlib
import logging
import os
import random
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, List, NamedTuple, Optional, Tuple, Union

from app.services.toolkit_jobs import JobInterrupted, stopping

logger = logging.getLogger(__name__)


class Minimax(NamedTuple):
    key: str
    group: str
    model: str
    base: str

    @classmethod
    def from_settings(cls, settings) -> "Minimax":
        return cls(settings.minimax_api_key, settings.minimax_group_id,
                   settings.minimax_model, settings.minimax_api_base)


# MiniMax caps TTS requests-per-minute (RPM) per account. The dub bursts many TTS
# calls in parallel, which trips "1002 rate limit exceeded(RPM)". Proactively space
# request STARTS ≥ MIN_INTERVAL apart (across all threads) so we stay under the
# cap. Tune via MINIMAX_TTS_MIN_INTERVAL env (seconds): 2.0s ≈ 30 RPM. Lower it if
# your MiniMax tier allows a higher RPM (faster dubs); raise it if 1002 persists.
MIN_INTERVAL = float(os.getenv("MINIMAX_TTS_MIN_INTERVAL", "2.0"))
_tts_rl_lock = threading.Lock()
_tts_last_start = 0.0


class Stopped(Exception):
    """Another line hit a fatal problem, or the job is ending: don't spend more."""


def speak(
    text: str, voice_id: str, mm: Minimax, speed: float = 1.0, stop: Optional[threading.Event] = None,
) -> bytes:
    """Rate-limited wrapper around MiniMax _tts_bytes: reserve a start slot ≥
    MIN_INTERVAL after the previous one (the sleep runs under the lock so
    threads queue in order), then do the actual HTTP call outside the lock so
    requests still overlap."""
    global _tts_last_start
    from app.services.podcast_service import _tts_bytes

    with _tts_rl_lock:
        due = _tts_last_start + MIN_INTERVAL
        while True:
            if stopping() or (stop is not None and stop.is_set()):
                raise Stopped()
            wait = due - time.monotonic()
            if wait <= 0:
                break
            time.sleep(min(wait, 0.2))
        _tts_last_start = time.monotonic()
    return _tts_bytes(text, voice_id, mm.key, mm.group, mm.model, mm.base, speed=speed)


# MiniMax status codes that no retry can fix. Fatal ones (balance, key, plan limit)
# stop the whole job at once; the others only concern the one line of text.
_FATAL = {1004: "密钥无效", 1008: "余额不足", 2049: "密钥无效", 2056: "套餐用量已用完"}
_BAD_LINE = {1026, 1027, 1042, 2013}
_REFUSED = {1026, 1027}    # the content filter objects to the wording
_BAD_VOICE = {2013, 2054}
_CODE_RE = re.compile(r"MiniMax TTS error (\d+)")


def _code(exc: BaseException) -> Optional[int]:
    m = _CODE_RE.search(str(exc))
    return int(m.group(1)) if m else None


def fatal_message(exc: Optional[BaseException]) -> Optional[str]:
    """What to tell the user if this error would hit every further request."""
    problem = _FATAL.get(_code(exc)) if exc is not None else None
    return f"MiniMax {problem}，处理好以后点“重试”即可接着做。" if problem else None


def is_bad_voice(exc: BaseException) -> bool:
    return _code(exc) in _BAD_VOICE


def is_rate_limit(exc: Exception) -> bool:
    s = str(exc).lower()
    return "1002" in s or "rate limit" in s or "rpm" in s or "429" in s or "too many" in s


_CONCURRENCY = 5   # calls in flight at once (I/O-bound); RPM is capped by speak(), not this
MAX_FAILED = 0.2   # more failed lines than this and the result is not worth finishing
_RETRIES = 4       # per-line retry (rate-limit backoff needs a few attempts to clear the RPM window)

PCM_RATE = 32000        # what MiniMax returns; decoded clips are 16-bit mono at this rate
PCM_BYTES_PER_MS = PCM_RATE * 2 // 1000


def clip_path(out_dir: Path, text: str, voice_id: str, speed: float, model: str) -> Path:
    """Where the audio of one line is kept. Same text, voice, speed and model → same
    file, so a retry only pays for lines that are still missing."""
    key = hashlib.sha256(f"{text}|{voice_id}|{speed}|{model}".encode()).hexdigest()[:20]
    return out_dir / f"{key}.mp3"


def synthesize_lines(
    lines: List[Tuple[str, str]], speed: Union[float, List[float]], out_dir: Path, mm: Minimax,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> List[Optional[Path]]:
    """One mp3 per (text, voice) line, all at one speed or each at its own; None for an empty or failed line. A bad line
    is skipped, and any number of refused ones, because the caller can reword those; a
    problem that would hit every line (balance, key, outage) stops the job."""
    out_dir.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()

    speeds = speed if isinstance(speed, list) else [speed] * len(lines)

    def synth(text: str, voice_id: str, speed: float) -> Path:
        path = clip_path(out_dir, text, voice_id, speed, mm.model)
        if path.exists():
            return path
        last_exc: Exception = Stopped()
        for attempt in range(_RETRIES):
            try:
                data = speak(text, voice_id, mm, speed, stop)
                tmp = path.with_suffix(f".{threading.get_ident()}.tmp")
                tmp.write_bytes(data)
                tmp.replace(path)
                return path
            except Stopped:
                raise
            except Exception as exc:  # noqa: BLE001 — transient rate-limit / timeout → retry
                last_exc = exc
                code = _code(exc)
                if code in _FATAL:
                    stop.set()
                    raise
                if code in _BAD_LINE:
                    raise
                # Rate-limit (RPM) windows are per-minute — back off much longer than a
                # plain transient, with jitter so parallel workers don't re-fire in sync.
                if is_rate_limit(exc):
                    stop.wait(5.0 * (attempt + 1) + random.uniform(0, 3))
                else:
                    stop.wait(0.6 * (attempt + 1))
        raise last_exc

    clips: List[Optional[Path]] = [None] * len(lines)
    todo = [i for i, (text, _) in enumerate(lines) if text.strip()]
    max_failed = max(2, int(len(todo) * MAX_FAILED))
    failed = 0
    with ThreadPoolExecutor(max_workers=_CONCURRENCY) as ex:
        futures = {ex.submit(synth, *lines[i], speeds[i]): i for i in todo}
        try:
            for done, future in enumerate(as_completed(futures), start=1):
                if stopping():
                    raise JobInterrupted()
                exc = future.exception()
                if isinstance(exc, Stopped):
                    continue  # held back because of another line, which carries the reason
                if exc is None:
                    clips[futures[future]] = future.result()
                else:
                    failed += _code(exc) not in _REFUSED
                    logger.warning("tts: line %s failed: %s", futures[future], exc)
                    if fatal_message(exc):
                        raise ValueError(fatal_message(exc)) from exc
                    if failed > max_failed or failed == len(todo):
                        raise ValueError("语音合成多次失败，请过几分钟点“重试”，已合成的句子会保留。") from exc
                if on_progress:
                    on_progress(done, len(todo))
        except BaseException:  # failed or cancelled: don't let queued lines spend money
            stop.set()
            ex.shutdown(wait=True, cancel_futures=True)
            raise
    return clips


def decode_pcm(src: Path, ratio: float = 1.0) -> bytes:
    """mp3 -> 16-bit mono PCM, optionally sped up without changing the pitch."""
    tempo = ["-filter:a", f"atempo={ratio:.4f}"] if ratio > 1.0 else []
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(src), *tempo, "-f", "s16le", "-ac", "1", "-ar", str(PCM_RATE), "pipe:1"],
        check=True, capture_output=True,
    ).stdout


def join_clips(clips: List[Path], gap_ms: int, out_mp3: Path) -> int:
    """Play the clips one after another with a short pause in between. Returns the
    length in seconds. Works clip by clip, so memory stays flat."""
    raw = out_mp3.with_suffix(".pcm")
    with open(raw, "wb") as fh:
        for clip in clips:
            fh.write(decode_pcm(clip))
            fh.write(bytes(gap_ms * PCM_BYTES_PER_MS))
        size = fh.tell()
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", str(PCM_RATE), "-ac", "1", "-i", str(raw),
         "-b:a", "128k", str(out_mp3)],
        check=True, capture_output=True,
    )
    raw.unlink()
    return size // PCM_BYTES_PER_MS // 1000
