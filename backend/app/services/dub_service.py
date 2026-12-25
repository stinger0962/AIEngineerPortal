"""配 Dub: foreign video -> Chinese voice-over dubbed mp4. The building blocks;
``dub_job`` strings them together as a resumable background job."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import re
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from app.services.toolkit_jobs import JobCancelled, JobInterrupted, stopping

logger = logging.getLogger(__name__)

# Known-good narration voice used as a safety net if a chosen voice is rejected.
_DUB_FALLBACK_VOICE = "Chinese (Mandarin)_Radio_Host"

# MiniMax caps TTS requests-per-minute (RPM) per account. The dub bursts many TTS
# calls in parallel, which trips "1002 rate limit exceeded(RPM)". Proactively space
# request STARTS ≥ _TTS_MIN_INTERVAL apart (across all threads) so we stay under the
# cap. Tune via MINIMAX_TTS_MIN_INTERVAL env (seconds): 2.0s ≈ 30 RPM. Lower it if
# your MiniMax tier allows a higher RPM (faster dubs); raise it if 1002 persists.
_TTS_MIN_INTERVAL = float(os.getenv("MINIMAX_TTS_MIN_INTERVAL", "2.0"))
_tts_rl_lock = threading.Lock()
_tts_last_start = 0.0


class Stopped(Exception):
    """Another line hit a fatal problem, or the job is ending: don't spend more."""


def _tts_throttled(*args, stop: Optional[threading.Event] = None, **kwargs) -> bytes:
    """Rate-limited wrapper around MiniMax _tts_bytes: reserve a start slot ≥
    _TTS_MIN_INTERVAL after the previous one (the sleep runs under the lock so
    threads queue in order), then do the actual HTTP call outside the lock so
    requests still overlap."""
    global _tts_last_start
    from app.services.podcast_service import _tts_bytes

    with _tts_rl_lock:
        due = _tts_last_start + _TTS_MIN_INTERVAL
        while True:
            if stopping() or (stop is not None and stop.is_set()):
                raise Stopped()
            wait = due - time.monotonic()
            if wait <= 0:
                break
            time.sleep(min(wait, 0.2))
        _tts_last_start = time.monotonic()
    return _tts_bytes(*args, **kwargs)


# MiniMax status codes that no retry can fix. Fatal ones (balance, key, plan limit)
# stop the whole job at once; the others only concern the one line of text.
_TTS_FATAL = {1004: "密钥无效", 1008: "余额不足", 2049: "密钥无效", 2056: "套餐用量已用完"}
_TTS_BAD_LINE = {1026, 1027, 1042, 2013}
_TTS_BAD_VOICE = {2013, 2054}
_TTS_CODE_RE = re.compile(r"MiniMax TTS error (\d+)")


def _tts_code(exc: Exception) -> Optional[int]:
    m = _TTS_CODE_RE.search(str(exc))
    return int(m.group(1)) if m else None


def _is_rate_limit(exc: Exception) -> bool:
    s = str(exc).lower()
    return "1002" in s or "rate limit" in s or "rpm" in s or "429" in s or "too many" in s


def _resolve_dub_voice(voice_id: str, mm_key: str, mm_group: str, mm_model: str, mm_base: str) -> str:
    """Probe the chosen narration voice once (tiny TTS). Only if MiniMax says the voice
    itself is wrong, use a known-good one instead. Any other trouble (outage, rate limit)
    is not the voice's fault: keep it, and let the synthesis step retry or report."""
    try:
        _tts_throttled("你好", voice_id, mm_key, mm_group, mm_model, mm_base)
        return voice_id
    except Exception as exc:  # noqa: BLE001
        if isinstance(exc, Stopped):
            raise JobInterrupted() from exc
        if _tts_code(exc) in _TTS_FATAL:
            raise ValueError(f"MiniMax {_TTS_FATAL[_tts_code(exc)]}，处理好以后点“重试”即可接着做。") from exc
        if _tts_code(exc) not in _TTS_BAD_VOICE:
            return voice_id
        logger.warning("dub: voice %r rejected (%s); falling back to %r", voice_id, exc, _DUB_FALLBACK_VOICE)
        return _DUB_FALLBACK_VOICE

_TTS_CONCURRENCY = 5   # fire N MiniMax TTS calls at once (I/O-bound); RPM is capped by _tts_throttled, not this
_TTS_RETRIES = 4       # per-segment retry (rate-limit backoff needs a few attempts to clear the RPM window)

DUB_DIR = Path(os.getenv("DUB_VIDEO_DIR", "/data/dub_videos"))
MAX_DURATION_S = 20 * 60
TOO_LONG = f"视频超过 {MAX_DURATION_S // 60} 分钟上限，请换更短的视频。"
MAX_UPLOAD_BYTES = 95_000_000   # Cloudflare refuses request bodies over 100 MB
TOO_BIG = f"文件超过 {MAX_UPLOAD_BYTES // 1_000_000}MB 上限，请换更小的文件。"
PCM_RATE = 32000        # what MiniMax returns; the voice track is 16-bit mono at this rate
_PCM_BYTES_PER_MS = PCM_RATE * 2 // 1000
# Auto-delete dubbed mp4s older than this. Dub outputs are large videos on a small
# droplet, so unlike podcast/oracle (which keep files forever) dub is capped. Default
# 90d; tune via env DUB_RETENTION_DAYS (e.g. a very large number ≈ keep "forever").
DUB_RETENTION_DAYS = int(os.getenv("DUB_RETENTION_DAYS", "90"))
_MAX_TTS_SPEED = 1.30   # B: global MiniMax speed ceiling
_MAX_ATEMPO = 1.15      # A: per-clip residual speed-up ceiling (base handles global, so gentler than old 1.25)
_CHARS_PER_SEC = 4.8    # estimate: MiniMax zh narration ≈ 4.8 chars/sec at speed 1.0
_VOICE_FILL = 0.92      # voice occupies at most this fraction of the video, leaving breath
_DUCK_DB = -18

# C: 把 Whisper 碎片按句末标点合并成完整句再翻译/配音，避免半句（以「如果」等结尾）被单独成片。
_SENT_END = ("。", "！", "？", "…", ".", "!", "?")
_MERGE_MAX_MS = 12000   # 单个合并句的硬上限时长，防无标点长串并成巨句
_MERGE_MAX_CHARS = 180  # 单个合并句的硬上限字数


def _ensure_dir() -> Path:
    DUB_DIR.mkdir(parents=True, exist_ok=True)
    return DUB_DIR


def probe_duration(youtube_url: str) -> int:
    """Return duration seconds without downloading. Raises ValueError if unavailable or too long."""
    from app.services import ytdlp_util

    try:
        info = ytdlp_util.extract_info(youtube_url, download=False)
    except Exception as exc:
        raise ValueError(ytdlp_util.explain(exc)) from exc
    if info.get("is_live") or info.get("live_status") == "is_upcoming":
        raise ValueError("这是还没结束的直播，等有了回放再来。")
    dur = int(info.get("duration") or 0)
    if dur <= 0:
        raise ValueError("无法读取视频时长。")
    if dur > MAX_DURATION_S:
        raise ValueError(TOO_LONG)
    return dur


# H.264 + m4a plays on every phone and can be copied into the mp4 untouched; AV1
# (what "best" picks) does not play on many iPhones. ``res`` compares the SHORTER
# side, so a vertical Short also gets 480p rather than a blurry 240p.
# "bv" and not "bv*": formats with built-in sound can carry an auto-dubbed language.
_FORMAT = "bv[vcodec^=avc1]+ba[ext=m4a]/bv[ext=mp4]+ba[ext=m4a]/b"
_FORMAT_SORT = ["res:480"]


def download_video(
    youtube_url: str, out_dir: str, on_progress: Optional[Callable[[int, int], None]] = None,
) -> Tuple[str, str]:
    """yt-dlp merged mp4 (~480p) via Webshare proxy, with exit-IP rotation on
    bot-detection. Returns (title, video_path). 480p because the residential proxy is
    slow and billed by traffic."""
    from app.services import ytdlp_util

    def hook(d: Dict) -> None:
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if on_progress and d.get("status") == "downloading" and total:
            on_progress(int(d.get("downloaded_bytes") or 0), int(total))

    try:
        info = ytdlp_util.extract_info(
            youtube_url,
            download=True,
            extra_opts={
                "format": _FORMAT,
                "format_sort": _FORMAT_SORT,
                "merge_output_format": "mp4",
                "outtmpl": str(Path(out_dir) / "dub.%(ext)s"),
                "progress_hooks": [hook],
            },
        )
    except (JobCancelled, JobInterrupted):
        raise
    except Exception as exc:
        raise ValueError(ytdlp_util.explain(exc)) from exc
    title = (info.get("title") or "视频").strip()

    mp4 = Path(out_dir) / "dub.mp4"
    if mp4.exists():
        return title, str(mp4)
    vids = [c for c in Path(out_dir).glob("dub.*") if c.suffix in (".mp4", ".mkv", ".webm")]
    if not vids:
        raise ValueError("视频下载失败，请点“重试”。")
    return title, str(vids[0])


def _extract_audio(video_path: str, out_path: str, sample_rate: int, channels: int) -> str:
    """ffmpeg audio extraction helper. Always the first audio track, as in compose():
    newer iPhones add a second, spatial one that ffmpeg can't decode."""
    subprocess.run(
        ["ffmpeg", "-y", "-i", video_path, "-map", "0:a:0", "-vn", "-ar", str(sample_rate), "-ac", str(channels), out_path],
        check=True, capture_output=True,
    )
    return out_path


def extract_segments(video_path: str, openai_api_key: str) -> List[Dict]:
    """16kHz mono mp3 -> Whisper TRANSLATION (any language -> English) verbose_json ->
    [{start, end, text}]. 20 min of this mp3 is ~4 MB, far below Whisper's 25 MB limit,
    so one call is enough.

    Uses the *translation* task, not transcription. Transcription auto-detects ONE
    language for the whole file; a mixed-language source (e.g. mainly English with
    faint Korean) can get mis-detected and then transcribed — or hallucinated — in the
    wrong language, which is how a mainly-English video came out dubbed in Korean.
    The translation task funnels every source language to English (English stays
    English), so there's no wrong-language lock-in; Claude then renders Chinese."""
    from openai import OpenAI

    with tempfile.TemporaryDirectory() as tmp:
        try:
            mp3 = _extract_audio(video_path, str(Path(tmp) / "asr.mp3"), 16000, 1)
        except subprocess.CalledProcessError as exc:
            raise ValueError("这个视频没有可用的声音，没法配音。") from exc
        client = OpenAI(api_key=openai_api_key)
        with open(mp3, "rb") as fh:
            resp = client.audio.translations.create(
                model="whisper-1", file=fh, response_format="verbose_json"
            )

    segs: List[Dict] = []
    for s in (resp.segments or []):
        start = s.get("start") if isinstance(s, dict) else getattr(s, "start", None)
        end = s.get("end") if isinstance(s, dict) else getattr(s, "end", None)
        text = s.get("text") if isinstance(s, dict) else getattr(s, "text", None)
        if text and text.strip():
            segs.append({"start": float(start or 0), "end": float(end or 0), "text": text.strip()})
    if not segs:
        raise ValueError("未检测到可转写的语音。")
    return segs


def merge_sentences(segments: List[Dict]) -> List[Dict]:
    """C：把 Whisper 的碎片合并成完整句——累积直到文本以句末标点结束（或触及时长/字数硬上限）。
    合并单元 start=首片 start、end=末片 end、text=拼接。这样每段配音都是一个完整自然句，
    不会停在「如果」这种半句，整体也不再破碎。空输入安全退回原 segments。"""
    out: List[Dict] = []
    cur: Optional[Dict] = None
    for s in segments:
        text = (s.get("text") or "").strip()
        if not text:
            continue
        if cur is None:
            cur = {"start": float(s["start"]), "end": float(s["end"]), "text": text}
        else:
            cur["end"] = float(s["end"])
            cur["text"] = f"{cur['text']} {text}".strip()
        ends_sentence = cur["text"].rstrip().endswith(_SENT_END)
        too_big = (cur["end"] - cur["start"]) * 1000 >= _MERGE_MAX_MS or len(cur["text"]) >= _MERGE_MAX_CHARS
        if ends_sentence or too_big:
            out.append(cur)
            cur = None
    if cur is not None:
        out.append(cur)
    return out or segments


_TRANSLATE_PROMPT = """把下面带编号的字幕逐条翻译成自然、口语化的中文，用来给视频配音。要求：
- 保持编号一一对应，每行输出「编号. 中文」
- 方括号里是这一条的中文字数上限。超出就念不完，请压缩措辞，保留关键信息；输出时不要带方括号
- 产品名、代码、命令和按钮名可以保留英文，其余都要译成中文
- 不要合并或拆分条目，不要加任何说明或前言
字幕：
{numbered}"""

# Translate in batches so a long video never overflows the model's output window.
# A single call used to truncate at max_tokens on long videos → the cut-off tail
# lines didn't parse → every un-parsed segment silently fell back to the ORIGINAL
# foreign transcript and got dubbed back (e.g. a Korean video "dubbed" in Korean).
_TRANSLATE_BATCH = 30
_LINE_RE = re.compile(r"\s*(\d+)\s*[\.、):：]\s*(?:\[[^\]]*\]\s*)?(.+)")
# Hangul (syllables + jamo) and Japanese kana. Chinese never contains these, so if a
# "translation" still has them it wasn't translated → don't synthesize it as the dub.
_NON_CHINESE_RE = re.compile(r"[가-힣ᄀ-ᇿ㄰-㆏぀-ヿ]")
_HAN_RE = re.compile(r"[\u4e00-\u9fff]")
_MAX_MISSING = 0.2      # more untranslated lines than this and the dub isn't worth paying for


def _is_chinese(zh: str, source: str) -> bool:
    """Reject output that is still in the source language. A very short line with no
    Chinese ("OK", "Cursor 2.0") is a name or a code word and is fine to read out."""
    if not zh or _NON_CHINESE_RE.search(zh):
        return False
    return bool(_HAN_RE.search(zh)) or len(source.split()) <= 3


def _char_budgets(segments: List[Dict]) -> List[int]:
    """How many Chinese characters fit before the next line starts, at the fastest
    speed that still sounds natural."""
    budgets = []
    for i, seg in enumerate(segments):
        end = segments[i + 1]["start"] if i + 1 < len(segments) else seg["end"]
        window_s = max(float(end) - float(seg["start"]), 1.0)
        budgets.append(max(int(window_s * _CHARS_PER_SEC * 1.1), 6))
    return budgets


def translate_segments(
    segments: List[Dict], anthropic_api_key: str, model: str,
    on_progress: Optional[Callable[[int, int], None]] = None, partial: Optional[Path] = None,
) -> List[str]:
    """Translate each subtitle to Chinese, numbered 1:1, in batches (so a long video
    never truncates the response). Returns a list the SAME length as segments; a line
    that still isn't Chinese after a second try becomes "" (silence, reported to the
    user) rather than the foreign text. Raises ValueError if too many lines are missing,
    before any money goes into the voice. Finished lines are kept in `partial`, so a
    retry only translates the rest."""
    import anthropic

    client = anthropic.Anthropic(api_key=anthropic_api_key)
    result: List[str] = [""] * len(segments)
    if partial and partial.exists():
        result = json.loads(partial.read_text(encoding="utf-8"))
    budgets = _char_budgets(segments)
    first_raw = ""
    source_idx = [i for i, s in enumerate(segments) if s["text"].strip()]

    def run(indices: List[int], done_before: int) -> None:
        nonlocal first_raw
        for start in range(0, len(indices), _TRANSLATE_BATCH):
            batch = indices[start:start + _TRANSLATE_BATCH]
            if on_progress:
                on_progress(done_before + start, len(source_idx))
            numbered = "\n".join(
                f"{n + 1}. [{budgets[i]}字] {segments[i]['text']}" for n, i in enumerate(batch)
            )
            msg = client.messages.create(
                model=model,
                max_tokens=8192,
                messages=[{"role": "user", "content": _TRANSLATE_PROMPT.format(numbered=numbered)}],
            )
            raw = msg.content[0].text if msg.content else ""
            first_raw = first_raw or raw
            for line in raw.splitlines():
                m = _LINE_RE.match(line)
                if not m or not 1 <= int(m.group(1)) <= len(batch):
                    continue
                i, zh = batch[int(m.group(1)) - 1], m.group(2).strip()
                if _is_chinese(zh, segments[i]["text"]):
                    result[i] = zh
            if partial:
                tmp = partial.with_suffix(".tmp")
                tmp.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
                tmp.replace(partial)

    todo = [i for i in source_idx if not result[i]]
    run(todo, len(source_idx) - len(todo))
    missing = [i for i in source_idx if not result[i]]
    if missing:
        run(missing, len(source_idx) - len(missing))
        missing = [i for i in source_idx if not result[i]]
    if len(missing) > max(1, len(source_idx) * _MAX_MISSING):
        logger.warning("dub translate: %s of %s lines missing; sample=%r",
                       len(missing), len(source_idx), first_raw[:240])
        raise ValueError(f"字幕翻译失败：{len(source_idx)} 句里有 {len(missing)} 句没译出来。请点“重试”。")
    return result


def estimate_ms(text: str) -> int:
    """按字数估算中文旁白时长（speed 1.0）。仅用于全局匀速预算，不求精确。"""
    return int(len(text.strip()) / _CHARS_PER_SEC * 1000)


def compute_base_speed(zh_texts: List[str], video_ms: int) -> float:
    """B：全局匀速——译文总估时超过视频可填时长则统一略提速（封顶 _MAX_TTS_SPEED），否则 1.0。"""
    total = sum(estimate_ms(t) for t in zh_texts)
    fillable = max(int(video_ms * _VOICE_FILL), 1)
    if total <= fillable:
        return 1.0
    return min(round(total / fillable, 3), _MAX_TTS_SPEED)


def plan_placements(segments: List[Dict], clip_durations_ms: List[int], video_ms: int) -> List[Dict]:
    """A：吃停顿对齐。每句锚定原句 start；可用窗 = 到下一句 start（含其后停顿），放不下才 atempo
    提速（封顶 _MAX_ATEMPO）；落后时 pos 被 cursor 顶高、可用窗收窄 → 内建追赶。最后一句窗到 video_ms。"""
    out: List[Dict] = []
    cursor = 0
    n = len(segments)
    for i, (seg, clip_ms) in enumerate(zip(segments, clip_durations_ms)):
        start_ms = int(seg["start"] * 1000)
        next_start = int(segments[i + 1]["start"] * 1000) if i + 1 < n else video_ms
        pos = max(start_ms, cursor)
        avail = max(next_start - pos, 1)
        ratio = 1.0
        if clip_ms > avail:
            ratio = min(clip_ms / avail, _MAX_ATEMPO)
        final_ms = int(round(clip_ms / ratio))
        out.append({"pos": pos, "ratio": ratio, "dur": final_ms})
        cursor = pos + final_ms
    return out


def clip_path(out_dir: Path, text: str, voice_id: str, speed: float, model: str) -> Path:
    """Where the audio of one line is kept. Same text, voice, speed and model → same
    file, so a retry only pays for lines that are still missing."""
    key = hashlib.sha256(f"{text}|{voice_id}|{speed}|{model}".encode()).hexdigest()[:20]
    return out_dir / f"{key}.mp3"


def synthesize_lines(
    zh_texts: List[str], voice_id: str, speed: float, out_dir: Path,
    mm_key: str, mm_group: str, mm_model: str, mm_base: str,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> List[Optional[Path]]:
    """One mp3 per line (None for an empty or failed line). A bad line is skipped; a
    problem that would hit every line (balance, key, outage) stops the job."""
    out_dir.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()

    def synth(zh: str) -> Path:
        path = clip_path(out_dir, zh, voice_id, speed, mm_model)
        if path.exists():
            return path
        last_exc: Exception = RuntimeError("stopped")
        for attempt in range(_TTS_RETRIES):
            if stop.is_set():
                raise last_exc
            try:
                data = _tts_throttled(zh, voice_id, mm_key, mm_group, mm_model, mm_base, speed=speed, stop=stop)
                tmp = path.with_suffix(f".{threading.get_ident()}.tmp")
                tmp.write_bytes(data)
                tmp.replace(path)
                return path
            except Stopped:
                raise
            except Exception as exc:  # noqa: BLE001 — transient rate-limit / timeout → retry
                last_exc = exc
                code = _tts_code(exc)
                if code in _TTS_FATAL:
                    stop.set()
                    raise
                if code in _TTS_BAD_LINE:
                    raise
                # Rate-limit (RPM) windows are per-minute — back off much longer than a
                # plain transient, with jitter so parallel workers don't re-fire in sync.
                if _is_rate_limit(exc):
                    stop.wait(5.0 * (attempt + 1) + random.uniform(0, 3))
                else:
                    stop.wait(0.6 * (attempt + 1))
        raise last_exc

    clips: List[Optional[Path]] = [None] * len(zh_texts)
    todo = [i for i, zh in enumerate(zh_texts) if zh.strip()]
    max_failed = max(2, int(len(todo) * _MAX_MISSING))
    failed = 0
    with ThreadPoolExecutor(max_workers=_TTS_CONCURRENCY) as ex:
        futures = {ex.submit(synth, zh_texts[i]): i for i in todo}
        try:
            for done, future in enumerate(as_completed(futures), start=1):
                if stopping():
                    raise JobInterrupted()
                exc = future.exception()
                if exc is None:
                    clips[futures[future]] = future.result()
                else:
                    failed += 1
                    logger.warning("dub: line %s has no voice: %s", futures[future], exc)
                    code = _tts_code(exc)  # type: ignore[arg-type]
                    if code in _TTS_FATAL:
                        raise ValueError(f"MiniMax {_TTS_FATAL[code]}，处理好以后点“重试”即可接着做。") from exc
                    if failed > max_failed or failed == len(todo):
                        raise ValueError("语音合成多次失败，请过几分钟点“重试”，已合成的句子会保留。") from exc
                if on_progress:
                    on_progress(done, len(todo))
        except BaseException:  # failed or cancelled: don't let queued lines spend money
            stop.set()
            ex.shutdown(wait=True, cancel_futures=True)
            raise
    return clips


def _decode_pcm(src: Path, ratio: float = 1.0) -> bytes:
    """mp3 -> 16-bit mono PCM, optionally sped up without changing the pitch."""
    tempo = ["-filter:a", f"atempo={ratio:.4f}"] if ratio > 1.0 else []
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(src), *tempo, "-f", "s16le", "-ac", "1", "-ar", str(PCM_RATE), "pipe:1"],
        check=True, capture_output=True,
    ).stdout


def write_voice_track(
    segments: List[Dict], clips: List[Optional[Path]], video_ms: int, out_path: Path,
) -> Dict:
    """Lay the clips along the timeline in one raw audio file, as long as the video.
    Works clip by clip, so memory stays flat however long the video is. Returns
    {"max_lag_s": worst delay behind the picture, "cut": [indices past the end]}."""
    durations = [len(_decode_pcm(c)) // _PCM_BYTES_PER_MS if c else 0 for c in clips]
    plans = plan_placements(segments, durations, video_ms)
    max_lag_ms, cut = 0, []
    with open(out_path, "wb") as fh:
        for i, (clip, plan) in enumerate(zip(clips, plans)):
            if clip is None:
                continue
            max_lag_ms = max(max_lag_ms, plan["pos"] - int(segments[i]["start"] * 1000))
            if plan["pos"] + plan["dur"] > video_ms + 500:
                cut.append(i)
            if plan["pos"] >= video_ms:
                continue
            fh.seek(plan["pos"] * _PCM_BYTES_PER_MS)  # the gap in between reads as silence
            fh.write(_decode_pcm(clip, plan["ratio"]))
        fh.truncate(video_ms * _PCM_BYTES_PER_MS)
    return {"max_lag_s": round(max_lag_ms / 1000, 1), "cut": cut}


def _video_codec(video_path: str) -> str:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name",
         "-of", "default=noprint_wrappers=1:nokey=1", video_path],
        check=True, capture_output=True, text=True,
    ).stdout.split()
    return out[0] if out else ""


def require_picture_and_sound(video_path: str) -> None:
    """Refuse an upload that can only fail after everything has been paid for."""
    kinds = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", video_path],
        capture_output=True, text=True,
    ).stdout.split()
    if "video" not in kinds:
        raise ValueError("这个文件只有声音，没有画面，请换一个视频文件。")
    if "audio" not in kinds:
        raise ValueError("这个视频没有声音，没法配音。")


def compose(video_path: str, voice_pcm: str, out_path: str) -> int:
    """Duck the original audio, put the voice on top and mux with the video, in one
    ffmpeg pass. Returns the output duration in seconds."""
    # H.264/HEVC is copied (fast, lossless); iPhones only play HEVC when it is tagged
    # hvc1. Anything else (AV1, VP9, old formats) would not play on every phone, so it
    # is converted; H.264 needs even dimensions.
    codec = _video_codec(video_path)
    if codec == "h264":
        video_args = ["-c:v", "copy"]
    elif codec == "hevc":
        video_args = ["-c:v", "copy", "-tag:v", "hvc1"]
    else:
        video_args = ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast",
                      "-crf", "23", "-pix_fmt", "yuv420p", "-threads", "2"]
    mix = (
        f"[0:a:0]aresample=44100,aformat=channel_layouts=stereo,volume={_DUCK_DB}dB[bg];"
        # pan keeps the mono voice at full level in both ears; a plain upmix loses 3 dB.
        "[1:a]aresample=44100,pan=stereo|c0=c0|c1=c0[voice];"
        "[bg][voice]amix=inputs=2:duration=longest:normalize=0[out]"
    )
    proc = subprocess.run(
        # genpts: .avi has no timestamps, and without them ffmpeg silently drops the sound.
        ["ffmpeg", "-y", "-v", "error", "-fflags", "+genpts", "-i", video_path,
         "-f", "s16le", "-ar", str(PCM_RATE), "-ac", "1", "-i", voice_pcm,
         "-filter_complex", mix, "-map", "0:v:0", "-map", "[out]", *video_args,
         "-c:a", "aac", "-b:a", "128k",
         # +faststart 把 moov 元数据挪到文件开头：iOS <video> 第一段就能起播，不必先跳到
         # 文件末尾找 moov——在弱网（如经 GFW/Cloudflare 的跨境大媒体流）下少几次易被重置的来回。
         "-movflags", "+faststart", "-shortest", out_path],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg compose failed: {proc.stderr[-400:]}")
    require_picture_and_sound(out_path)
    return probe_local_duration(out_path)


def probe_local_duration(video_path: str) -> int:
    """ffprobe a local file for its duration (seconds). Raises ValueError if the
    file isn't a readable video or is too long."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", video_path],
            check=True, capture_output=True, text=True,
        )
        dur = int(float(out.stdout.strip()))
    except Exception as exc:
        raise ValueError("无法识别为视频文件，请换一个文件。") from exc
    if dur <= 0:
        raise ValueError("无法读取视频时长。")
    if dur > MAX_DURATION_S:
        raise ValueError(TOO_LONG)
    return dur


def purge_expired(db) -> int:
    """Delete DubVideo rows (and their mp4 files) older than DUB_RETENTION_DAYS.
    Best-effort on files: a missing/unremovable file never blocks row deletion.
    Returns the number of rows purged."""
    from datetime import datetime, timedelta
    from sqlalchemy import select
    from app.models.entities import DubVideo

    cutoff = datetime.utcnow() - timedelta(days=DUB_RETENTION_DAYS)
    stale = db.scalars(select(DubVideo).where(DubVideo.created_at < cutoff)).all()
    count = 0
    for d in stale:
        try:
            p = Path(d.video_path)
            if p.exists():
                p.unlink()
        except OSError:
            pass
        db.delete(d)
        count += 1
    if count:
        db.commit()
    return count
