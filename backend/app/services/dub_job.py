"""配 Dub as a background job. Every step leaves its result in the job's work folder
and is skipped when that result is already there, so a restart or a retry never
repeats finished (paid) work."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
from pathlib import Path
from typing import Dict, List, Optional

from app.core.config import get_settings
from app.models.entities import DubVideo
from app.services import dub_service as dub, ytdlp_util
from app.services.dub_script import TooManyGaps, write_script
from app.services.podcast_service import resolve_voice, reword
from app.services.speech_text import clock
from app.services.toolkit_jobs import WORK_DIR, JobContext, JobPaused, work_dir
from app.services.tts import MAX_FAILED, Minimax, synthesize_lines

logger = logging.getLogger(__name__)

# Releases refuse to run below ~6 GB free, so videos must never eat into that.
MIN_FREE_BYTES = int(float(os.getenv("DUB_MIN_FREE_GB", "8")) * 1024 ** 3)


SCRIPT, APPROVED = "script", "script-approved"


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
    ctx.report("downloading", "读取视频信息")
    ytdlp_util.probe(url, dub.MAX_DURATION_S)
    ctx.report("downloading", "下载视频")

    def progress(done: int, total: int) -> None:
        ctx.report("downloading", f"下载视频 {done / 1e6:.0f}/{total / 1e6:.0f} MB")

    title, path_str = dub.download_video(url, str(ctx.workdir), progress, ctx.params.get("quality", 480))
    return {"title": title, "file": Path(path_str).name, "duration": dub.probe_local_duration(path_str)}


def _pick_voice(requested: Optional[str], minimax: Minimax) -> List[str]:
    """[voice to use, voice that was asked for]; decided once per job ("random")."""
    wanted = resolve_voice(requested)
    if requested and requested != "random" and wanted != requested:
        raise ValueError("选的嗓音现在用不了。请过几分钟点“重试”，或换一个嗓音重新提交。")
    return [dub.resolve_voice(wanted, minimax), wanted]


def _build_notes(script: List[Dict], clips: List[Optional[Path]], track: Dict, voice: str, wanted_voice: str) -> Dict:
    """What didn't make it into the video, by timestamp, so it isn't found by surprise."""
    missing = []
    for i, unit in enumerate(script):
        if not unit["zh"]:
            reason = "skipped" if unit.get("skipped") else "translate"
        elif clips[i] is None:
            reason = "voice"
        elif i in track["cut"]:
            reason = "end"
        else:
            continue
        missing.append({"start": round(float(unit["start"])), "reason": reason})
    return {
        "lines": len(script),
        "missing": [m for m in missing if m["reason"] != "skipped"],
        "max_lag_s": track["max_lag_s"],
        "voice_replaced": voice != wanted_voice,
    }


def _write_script(ctx: JobContext, sentences: List[Dict], meta: Dict) -> List[Dict]:
    settings, asked = get_settings(), []

    def keep(name, make):
        asked.append(name)
        return ctx.step(name, make)

    try:
        return write_script(
            sentences, meta["title"], meta["duration"], settings.anthropic_api_key, settings.dub_model,
            lambda d, t: ctx.report("translating", f"写中文稿 {d}/{t} 句", d, t), keep)
    except TooManyGaps:
        for name in asked:
            ctx.forget(name)
        raise


def _voice_over(ctx: JobContext, script: List[Dict], voice: str, speed: float, minimax: Minimax):
    """(texts, clips) as spoken. What MiniMax refuses is reworded once; if a lot is
    still refused, the script goes to the user, who can change it and carry on."""
    settings = get_settings()
    zh = [unit["zh"] for unit in script]

    def synthesize() -> List[Optional[Path]]:
        return synthesize_lines(
            [(text, voice) for text in zh], speed, ctx.workdir / "tts", minimax,
            on_progress=lambda d, t: ctx.report("voicing", f"中文配音 {d}/{t} 句", d, t))

    def silent() -> List[int]:
        return [i for i, clip in enumerate(clips) if clip is None and zh[i].strip()]

    clips = synthesize()
    refused = silent()
    if refused:
        for n, i in enumerate(refused, start=1):
            ctx.check()
            ctx.report("voicing", f"改写 MiniMax 不肯念的句子 {n}/{len(refused)}", n, len(refused))
            name = f"reworded-{hashlib.sha256(zh[i].encode()).hexdigest()[:12]}"
            try:
                zh[i] = ctx.step(name, lambda: reword(zh[i], settings.anthropic_api_key, settings.ai_model))
            except Exception as exc:  # noqa: BLE001 — then this line stays silent and is listed
                logger.warning("dub: could not reword line %s: %s", i, exc)
        clips = synthesize()
    left = silent()
    if left and (len(left) > max(2, len(zh) * MAX_FAILED) or not any(clips)):
        (ctx.workdir / APPROVED).unlink(missing_ok=True)
        where = "、".join(clock(script[i]["start"]) for i in left[:5]) + ("等" if len(left) > 5 else "")
        raise JobPaused(f"有 {len(left)} 句 MiniMax 不肯念（{where}），改一改再配音")
    return zh, clips


def run(ctx: JobContext) -> int:
    settings = get_settings()
    w = ctx.workdir
    out_dir = dub._ensure_dir()
    if shutil.disk_usage(out_dir).free < MIN_FREE_BYTES:
        raise ValueError("服务器空间不够了，请先删掉几个旧的配音视频再重试。")

    # First, because it is the cheapest way to find out that MiniMax won't do it.
    minimax = Minimax.from_settings(settings)
    ctx.report("downloading", "检查嗓音")
    voice, wanted = ctx.step("voice", lambda: _pick_voice(ctx.params.get("voice_id"), minimax))

    meta = ctx.step("source", lambda: _fetch_source(ctx))
    video = str(w / meta["file"])
    video_ms = dub.probe_ms(video)

    ctx.report("transcribing", "识别原声")
    sentences = ctx.step("segments", lambda: dub.extract_segments(
        video, w / "speech", settings.openai_api_key,
        lambda d, t: ctx.report("transcribing", f"识别原声 {d}/{t} 段", d, t)))

    ctx.report("translating", "写中文稿")
    script = ctx.step(SCRIPT, lambda: _write_script(ctx, sentences, meta))
    if ctx.params.get("review") and not (w / APPROVED).exists():
        ctx.check()
        raise JobPaused("中文稿写好了，看完再配音")

    ctx.report("voicing", "中文配音")
    # Finished lines are filed under their speed, so it must not change when a few lines
    # are edited, nor from one release to the next (hence whole seconds, as before).
    speed = ctx.step("speed", lambda: dub.compute_base_speed([u["zh"] for u in script], meta["duration"] * 1000))
    zh, clips = _voice_over(ctx, script, voice, speed, minimax)

    ctx.report("composing", "合成视频")
    track = dub.write_voice_track(script, clips, video_ms, w / "voice.pcm")
    ctx.check()
    out_tmp = w / "out.mp4"
    duration = dub.compose(video, str(w / "voice.pcm"), str(out_tmp), track["tail_ms"])
    ctx.check()

    notes = _build_notes(script, clips, track, voice, wanted)
    logger.info("dub job %s: %s lines, %s missing, max lag %ss",
                ctx.job_id, notes["lines"], len(notes["missing"]), notes["max_lag_s"])
    cues = [{"start": at[0], "end": at[1], "text": text} for at, text in zip(track["placed"], zh) if at]
    with ctx.session_factory() as db:
        item = DubVideo(
            youtube_url=ctx.params.get("youtube_url"), title=meta["title"], voice_id=voice,
            video_path="pending", duration_secs=duration, notes=notes, cues=cues,
        )
        db.add(item)
        db.flush()
        final = out_dir / f"{item.id}.mp4"
        shutil.move(str(out_tmp), final)
        item.video_path = str(final)
        db.commit()
        return item.id


def read_script(job_id: int) -> List[Dict]:
    """The script of a job waiting for review. Raises FileNotFoundError when it's gone."""
    return json.loads((work_dir(job_id) / f"{SCRIPT}.json").read_text(encoding="utf-8"))


def approve_script(job_id: int, lines: List[str]) -> None:
    """Save the edited lines. An emptied line is left silent on purpose."""
    script = read_script(job_id)
    if len(lines) != len(script):
        raise ValueError("稿子的行数对不上，请刷新后再改。")
    for unit, text in zip(script, lines):
        unit["skipped"] = not text.strip() and bool(unit["zh"] or unit.get("skipped"))
        unit["zh"] = text.strip()
    path = work_dir(job_id) / f"{SCRIPT}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(script, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    (work_dir(job_id) / APPROVED).touch()


def estimate_usd(lines: List[str]) -> float:
    """Roughly what voicing these lines costs: $100 per million characters for the hd
    models, a Chinese character counting as two."""
    chars = sum(2 if "\u4e00" <= c <= "\u9fff" else 1 for line in lines for c in line)
    return round(chars * 100 / 1_000_000, 2)
