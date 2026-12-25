"""炼 Forge as a background job: captions -> Chinese script -> voice -> one mp3."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.core.config import get_settings
from app.models.entities import PodcastEpisode
from app.services import podcast_service as podcast
from app.services.toolkit_jobs import JobContext
from app.services.transcript_service import get_transcript, plain_text
from app.services.tts import Minimax, join_clips, synthesize_lines

_GAP_MS = {"single": 250, "dialogue": 300}


def _pick_voices(fmt: str, voice_id: str) -> Dict[str, str]:
    """{speaker: voice}, decided once per episode and before anything is paid for."""
    if fmt == "dialogue":
        return {"A": podcast.pick_dialogue_voice("female"), "B": podcast.pick_dialogue_voice("male")}
    voice = podcast.resolve_voice(voice_id)
    if voice_id != "random" and voice != voice_id:
        raise ValueError("选的嗓音现在用不了。请过几分钟点“重试”，或换一个嗓音重新提交。")
    return {"A": voice}


def _write_lines(script: str, fmt: str, voices: Dict[str, str]) -> List[Tuple[str, str]]:
    """[(text, voice)] in speaking order."""
    if fmt == "single":
        return [(piece, voices["A"]) for piece in podcast.split_narration(script)]
    lines = podcast.parse_dialogue(script)
    if len({speaker for speaker, _ in lines}) < 2:
        raise ValueError("对话稿的格式不对，请点“重试”。")
    return [(text, voices[speaker]) for speaker, text in lines]


def run(ctx: JobContext) -> int:
    settings = get_settings()
    p = ctx.params
    ai = (settings.anthropic_api_key, settings.ai_model)

    voices = ctx.step("voices", lambda: _pick_voices(p["format"], p["voice_id"]))
    video = get_transcript(ctx, p["youtube_url"])
    title, transcript = video["title"], plain_text(video["cues"])

    ctx.report("digesting", "写播客稿")

    def write() -> dict:
        script = podcast.generate_script(transcript, p["minutes"], p["format"], *ai)
        return {"script": script, "lines": _write_lines(script, p["format"], voices)}

    draft = ctx.step("script", write)
    title_zh = ctx.step("title", lambda: podcast.get_chinese_title(title, transcript, *ai))

    lines = [tuple(line) for line in draft["lines"]]
    minimax = Minimax.from_settings(settings)
    ctx.report("tts", "配音")

    def voice() -> List[Optional[Path]]:
        return synthesize_lines(
            lines, 1.0, ctx.workdir / "tts", minimax,
            on_progress=lambda done, total: ctx.report("tts", f"配音 {done}/{total} 段", done, total))

    clips = voice()
    if None in clips:
        # Usually MiniMax objects to the wording, and the same text would fail forever.
        for i in [i for i, clip in enumerate(clips) if clip is None]:
            text = ctx.step(f"reworded-{i}", lambda: podcast.reword(lines[i][0], *ai))
            lines[i] = (text, lines[i][1])
        clips = voice()
    failed = clips.count(None)
    if failed:  # a hole in the middle of a talk is worse than an error
        for name in ["voices", "script", *(f"reworded-{i}" for i in range(len(lines)))]:
            ctx.forget(name)
        raise ValueError(f"有 {failed} 段配不上音，可能是内容被 MiniMax 拒绝。点“重试”会重新写稿。")

    ctx.report("stitching", "合成音频")
    out = ctx.workdir / "episode.mp3"
    duration = join_clips(clips, _GAP_MS[p["format"]], out)
    ctx.check()
    with ctx.session_factory() as db:
        item = PodcastEpisode(
            youtube_url=p["youtube_url"], video_title=title_zh, digest_length_mins=p["minutes"],
            format=p["format"], script_zh=draft["script"], audio_path="pending", duration_secs=duration,
        )
        db.add(item)
        db.flush()
        final = podcast._ensure_audio_dir() / f"{item.id}.mp3"
        shutil.move(str(out), final)
        item.audio_path = str(final)
        db.commit()
        return item.id
