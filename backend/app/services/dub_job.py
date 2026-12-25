"""配 Dub as a background job. Every step leaves its result in the job's work folder
and is skipped when that result is already there, so a restart or a retry never
repeats finished (paid) work."""
from __future__ import annotations

import json
import logging
import os
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from app.core.config import get_settings
from app.models.entities import DubVideo
from app.services import dub_service as dub
from app.services.podcast_service import resolve_voice
from app.services.toolkit_jobs import WORK_DIR, JobContext

logger = logging.getLogger(__name__)

# Releases refuse to run below ~6 GB free, so videos must never eat into that.
MIN_FREE_BYTES = int(float(os.getenv("DUB_MIN_FREE_GB", "8")) * 1024 ** 3)


def _cached(path: Path, make: Callable[[], Any]) -> Any:
    """The step's saved JSON result, or run the step and save it."""
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    value = make()
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return value


def _fetch_source(ctx: JobContext) -> Dict:
    """Make sure the video is in the work folder. Returns {title, file, duration}."""
    upload = ctx.params.get("upload")
    if upload:
        arrived = WORK_DIR / upload
        path = ctx.workdir / arrived.name
        if arrived.exists():
            shutil.move(str(arrived), path)
        return {"title": ctx.params["title"], "file": path.name, "duration": dub.probe_local_duration(str(path))}

    url = ctx.params["youtube_url"]
    for leftover in ctx.workdir.glob("dub.*"):
        leftover.unlink()
    ctx.report("downloading", "读取视频信息")
    dub.probe_duration(url)
    ctx.report("downloading", "下载视频")

    def progress(done: int, total: int) -> None:
        ctx.report("downloading", f"下载视频 {done / 1e6:.0f}/{total / 1e6:.0f} MB")

    title, path_str = dub.download_video(url, str(ctx.workdir), progress)
    return {"title": title, "file": Path(path_str).name, "duration": dub.probe_local_duration(path_str)}


def _pick_voice(requested: Optional[str], minimax: tuple) -> List[str]:
    """[voice to use, voice that was asked for]; decided once per job ("random")."""
    wanted = resolve_voice(requested)
    return [dub._resolve_dub_voice(wanted, *minimax), wanted]


def _build_notes(segments: List[Dict], zh: List[str], clips: List[Optional[Path]],
                 track: Dict, voice: str, wanted_voice: str) -> Dict:
    """What didn't make it into the video, by timestamp, so it isn't found by surprise."""
    missing = []
    for i, seg in enumerate(segments):
        if not zh[i]:
            reason = "translate"
        elif clips[i] is None:
            reason = "voice"
        elif i in track["cut"]:
            reason = "end"
        else:
            continue
        missing.append({"start": round(float(seg["start"])), "reason": reason})
    return {
        "lines": len(segments),
        "missing": missing,
        "max_lag_s": track["max_lag_s"],
        "voice_replaced": voice != wanted_voice,
    }


def run(ctx: JobContext) -> int:
    settings = get_settings()
    w = ctx.workdir
    out_dir = dub._ensure_dir()
    if shutil.disk_usage(out_dir).free < MIN_FREE_BYTES:
        raise ValueError("服务器空间不够了，请先删掉几个旧的配音视频再重试。")

    meta = _cached(w / "source.json", lambda: _fetch_source(ctx))
    video, video_ms = str(w / meta["file"]), meta["duration"] * 1000

    ctx.report("transcribing", "识别原声")
    segments = _cached(w / "segments.json", lambda: dub.merge_sentences(
        dub.extract_segments(video, settings.openai_api_key)))

    ctx.report("translating", "翻译成中文")
    zh = _cached(w / "zh.json", lambda: dub.translate_segments(
        segments, settings.anthropic_api_key, settings.ai_model,
        lambda d, t: ctx.report("translating", f"翻译成中文 {d}/{t} 句", d, t), w / "zh.partial"))

    ctx.report("voicing", "中文配音")
    minimax = (settings.minimax_api_key, settings.minimax_group_id, settings.minimax_model, settings.minimax_api_base)
    voice, wanted = _cached(w / "voice.json", lambda: _pick_voice(ctx.params.get("voice_id"), minimax))
    clips = dub.synthesize_lines(
        zh, voice, dub.compute_base_speed(zh, video_ms), w / "tts", *minimax,
        on_progress=lambda d, t: ctx.report("voicing", f"中文配音 {d}/{t} 句", d, t))

    ctx.report("composing", "合成视频")
    track = dub.write_voice_track(segments, clips, video_ms, w / "voice.pcm")
    ctx.check()
    out_tmp = w / "out.mp4"
    duration = dub.compose(video, str(w / "voice.pcm"), str(out_tmp))
    ctx.check()

    notes = _build_notes(segments, zh, clips, track, voice, wanted)
    logger.info("dub job %s: %s lines, %s missing, max lag %ss",
                ctx.job_id, notes["lines"], len(notes["missing"]), notes["max_lag_s"])
    return _save(ctx, meta["title"], voice, duration, out_tmp, out_dir, notes)


def _save(ctx: JobContext, title: str, voice: str, duration: int, out_tmp: Path, out_dir: Path, notes: Dict) -> int:
    with ctx.session_factory() as db:
        item = DubVideo(
            youtube_url=ctx.params.get("youtube_url"), title=title, voice_id=voice,
            video_path="pending", duration_secs=duration, notes=notes,
        )
        db.add(item)
        db.flush()
        final = out_dir / f"{item.id}.mp4"
        shutil.move(str(out_tmp), final)
        item.video_path = str(final)
        db.commit()
        return item.id
