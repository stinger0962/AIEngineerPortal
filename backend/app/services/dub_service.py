"""配 Dub: foreign video -> Chinese voice-over dubbed mp4. The building blocks;
``dub_job`` strings them together as a resumable background job."""
from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from app.services import speech_text
from app.services.dub_script import CHARS_PER_SEC, spoken_length
from app.services.toolkit_jobs import JobCancelled, JobInterrupted
from app.services.tts import PCM_BYTES_PER_MS, PCM_RATE, Minimax, Stopped, decode_pcm, fatal_message, is_bad_voice, speak

logger = logging.getLogger(__name__)

# Known-good narration voice used as a safety net if a chosen voice is rejected.
_DUB_FALLBACK_VOICE = "Chinese (Mandarin)_Radio_Host"

def resolve_voice(voice_id: str, mm: Minimax) -> str:
    """Probe the chosen narration voice once (tiny TTS). Only if MiniMax says the voice
    itself is wrong, use a known-good one instead. Any other trouble (outage, rate limit)
    is not the voice's fault: keep it, and let the synthesis step retry or report."""
    try:
        speak("你好", voice_id, mm)
        return voice_id
    except Exception as exc:  # noqa: BLE001
        if isinstance(exc, Stopped):
            raise JobInterrupted() from exc
        if fatal_message(exc):
            raise ValueError(fatal_message(exc)) from exc
        if not is_bad_voice(exc):
            return voice_id
        logger.warning("dub: voice %r rejected (%s); falling back to %r", voice_id, exc, _DUB_FALLBACK_VOICE)
        return _DUB_FALLBACK_VOICE


DUB_DIR = Path(os.getenv("DUB_VIDEO_DIR", "/data/dub_videos"))
MAX_DURATION_S = 30 * 60
MAX_UPLOAD_BYTES = 95_000_000   # Cloudflare refuses request bodies over 100 MB
TOO_BIG = f"文件超过 {MAX_UPLOAD_BYTES // 1_000_000}MB 上限，请换更小的文件。"
# Auto-delete dubbed mp4s older than this. Dub outputs are large videos on a small
# droplet, so unlike podcast/oracle (which keep files forever) dub is capped. Default
# 90d; tune via env DUB_RETENTION_DAYS (e.g. a very large number ≈ keep "forever").
DUB_RETENTION_DAYS = int(os.getenv("DUB_RETENTION_DAYS", "90"))
_MAX_TTS_SPEED = 1.30   # B: global MiniMax speed ceiling
_MAX_ATEMPO = 1.15      # A: per-clip residual speed-up ceiling (base handles global, so gentler than old 1.25)
_MAX_ATEMPO_LAST = 1.4
_MAX_TAIL_MS = 2500     # the last frame may be held this long for the last line to finish
_VOICE_FILL = 0.92      # voice occupies at most this fraction of the video, leaving breath
_DUCK_DB = -18


def _ensure_dir() -> Path:
    DUB_DIR.mkdir(parents=True, exist_ok=True)
    return DUB_DIR


# H.264 + m4a plays on every phone and can be copied into the mp4 untouched; AV1
# (what "best" picks) does not play on many iPhones. ``res`` compares the SHORTER
# side, so a vertical Short also gets 480p rather than a blurry 240p.
# "bv" and not "bv*": formats with built-in sound can carry an auto-dubbed language.
_FORMAT = "bv[vcodec^=avc1]+ba[ext=m4a]/bv[ext=mp4]+ba[ext=m4a]/b"


def format_sort(quality: int) -> List[str]:
    """Size first; then the original language; then the small sound track, which is
    plenty for speech recognition and a background turned down by 18 dB."""
    return [f"res:{quality}", "lang", "abr:60"]


def download_video(
    youtube_url: str, out_dir: str, on_progress: Optional[Callable[[int, int], None]] = None, quality: int = 480,
) -> Tuple[str, str]:
    """yt-dlp merged mp4 via Webshare proxy, with exit-IP rotation on bot-detection.
    Returns (title, video_path). 720p is two to three times the traffic of 480p, and the
    residential proxy is slow and billed by traffic, so it is only for small on-screen text."""
    from app.services import ytdlp_util

    try:
        info = ytdlp_util.download(
            youtube_url,
            {
                "format": _FORMAT,
                "format_sort": format_sort(quality),
                "merge_output_format": "mp4",
                "outtmpl": str(Path(out_dir) / "dub.%(ext)s"),
            },
            on_progress,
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


def extract_segments(
    video_path: str, out_dir: Path, openai_api_key: str,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> List[Dict]:
    """[{start, end, text}], one entry per spoken sentence, in the language spoken.
    Short pieces keep every sentence within a second or two of the picture."""
    cues = speech_text.transcribe(video_path, out_dir, openai_api_key, min_s=4, max_s=12, on_progress=on_progress)
    return speech_text.split_sentences(cues)


def estimate_ms(text: str) -> int:
    """按字数估算中文旁白时长（speed 1.0）。仅用于全局匀速预算，不求精确。"""
    return int(spoken_length(text) / CHARS_PER_SEC * 1000)


def compute_base_speed(zh_texts: List[str], video_ms: int) -> float:
    """B：全局匀速——译文总估时超过视频可填时长则统一略提速（封顶 _MAX_TTS_SPEED），否则 1.0。"""
    total = sum(estimate_ms(t) for t in zh_texts)
    fillable = max(int(video_ms * _VOICE_FILL), 1)
    if total <= fillable:
        return 1.0
    return min(round(total / fillable, 3), _MAX_TTS_SPEED)


def plan_placements(segments: List[Dict], clip_durations_ms: List[int], video_ms: int) -> List[Dict]:
    """A：吃停顿对齐。每句锚定原句 start；可用窗 = 到下一句 start（含其后停顿），放不下才 atempo
    提速（封顶 _MAX_ATEMPO）；落后时 pos 被 cursor 顶高、可用窗收窄 → 内建追赶。最后一句窗到 video_ms，
    仍放不下就借片尾定格的时间，再不够才提速到 _MAX_ATEMPO_LAST。"""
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
            if i + 1 == n:
                room = max(next_start + _MAX_TAIL_MS - pos, 1)
                ratio = min(max(ratio, clip_ms / room), _MAX_ATEMPO_LAST)
        final_ms = int(round(clip_ms / ratio))
        out.append({"pos": pos, "ratio": ratio, "dur": final_ms})
        cursor = pos + final_ms
    return out


def write_voice_track(
    segments: List[Dict], clips: List[Optional[Path]], video_ms: int, out_path: Path,
) -> Dict:
    """Lay the clips along the timeline in one raw audio file, as long as the video or
    a little longer. Works clip by clip, so memory stays flat however long the video is.
    Returns {"max_lag_s": worst delay behind the picture, "cut": [indices past the end],
    "placed": [[start, end] in seconds, or null for a silent line], "tail_ms": how much
    longer than the video}."""
    durations = [len(decode_pcm(c)) // PCM_BYTES_PER_MS if c else 0 for c in clips]
    plans = plan_placements(segments, durations, video_ms)
    # A line that starts in the video is heard, if need be cut short; one that would start
    # after it is heard only when it can also finish.
    heard = [clip is not None and (p["pos"] < video_ms or p["pos"] + p["dur"] <= video_ms + _MAX_TAIL_MS)
             for clip, p in zip(clips, plans)]
    over = max((p["pos"] + p["dur"] - video_ms for p, ok in zip(plans, heard) if ok), default=0)
    tail_ms = min(over, _MAX_TAIL_MS) if over > 300 else 0  # clips end in a little silence
    total_ms = video_ms + tail_ms
    max_lag_ms, cut = 0, []
    placed: List[Optional[List[float]]] = [None] * len(clips)
    with open(out_path, "wb") as fh:
        for i, (clip, plan) in enumerate(zip(clips, plans)):
            if clip is None:
                continue
            max_lag_ms = max(max_lag_ms, plan["pos"] - int(segments[i]["start"] * 1000))
            if plan["pos"] + plan["dur"] > total_ms + 500:
                cut.append(i)
            if not heard[i]:
                continue
            placed[i] = [round(plan["pos"] / 1000, 2), round(min(plan["pos"] + plan["dur"], total_ms) / 1000, 2)]
            fh.seek(plan["pos"] * PCM_BYTES_PER_MS)  # the gap in between reads as silence
            fh.write(decode_pcm(clip, plan["ratio"]))
        fh.truncate(total_ms * PCM_BYTES_PER_MS)
    return {"max_lag_s": round(max_lag_ms / 1000, 1), "cut": cut, "placed": placed, "tail_ms": tail_ms}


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
        # Not csv: for a phone video filmed upright it prints "video," with a comma.
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
         "-of", "default=noprint_wrappers=1:nokey=1", video_path],
        capture_output=True, text=True,
    ).stdout.split()
    if "video" not in kinds:
        raise ValueError("这个文件只有声音，没有画面，请换一个视频文件。")
    if "audio" not in kinds:
        raise ValueError("这个视频没有声音，没法配音。")


def _hold_last_frame(video_path: str, tail_ms: int) -> List[str]:
    """ffmpeg arguments that keep a copied picture on screen ``tail_ms`` longer, by
    changing nothing but the duration of the last packet."""
    rows = [line.split(",") for line in subprocess.run(
        ["ffprobe", "-v", "error", "-fflags", "+genpts", "-select_streams", "v:0",
         "-show_entries", "packet=pts_time,duration_time,flags", "-of", "csv=p=0", video_path],
        check=True, capture_output=True, text=True,
    ).stdout.split()]
    # When copying, ffmpeg leaves out whatever comes before the first key frame.
    first_key = next((i for i, row in enumerate(rows) if row[2].startswith("K")), 0)

    def seconds(text: str) -> float:
        return float(text) if text != "N/A" else 0.0

    # The last packet in the file need not be the last picture shown.
    end = max(seconds(pts) + seconds(duration) for pts, duration, *_ in rows[first_key:])
    hold = end - seconds(rows[-1][0]) + tail_ms / 1000
    return ["-bsf:v", f"setts=pts=PTS:dts=DTS:duration=if(eq(N\\,{len(rows) - first_key - 1})\\,{hold:.3f}/TB\\,DURATION)"]


def compose(video_path: str, voice_pcm: str, out_path: str, tail_ms: int = 0) -> int:
    """Duck the original audio, put the voice on top and mux with the video, in one
    ffmpeg pass, holding the last frame for ``tail_ms``. Returns the output duration
    in seconds."""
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
    if tail_ms and video_args[1] == "copy":
        video_args += _hold_last_frame(video_path, tail_ms)
    elif tail_ms:
        video_args[1] += f",tpad=stop_mode=clone:stop_duration={tail_ms / 1000}"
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
         "-movflags", "+faststart", out_path],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg compose failed: {proc.stderr[-400:]}")
    require_picture_and_sound(out_path)
    return probe_ms(out_path) // 1000


def probe_ms(video_path: str) -> int:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", video_path],
        check=True, capture_output=True, text=True,
    )
    return int(float(out.stdout.strip()) * 1000)


def probe_local_duration(video_path: str) -> int:
    """ffprobe a local file for its duration (seconds). Raises ValueError if the
    file isn't a readable video or is too long."""
    try:
        dur = probe_ms(video_path) // 1000
    except Exception as exc:
        raise ValueError("无法识别为视频文件，请换一个文件。") from exc
    if dur <= 0:
        raise ValueError("无法读取视频时长。")
    if dur > MAX_DURATION_S:
        raise ValueError(f"视频超过 {MAX_DURATION_S // 60} 分钟上限，请换更短的视频。")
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
