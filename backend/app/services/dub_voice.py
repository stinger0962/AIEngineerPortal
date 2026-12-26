"""配 Dub's narration: speak the script at an even pace. dub_pace.py holds the rules;
this decides what to synthesise, and every take is paid for, so none is repeated."""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

import numpy as np

from app.core.config import get_settings
from app.services import dub_pace as pace
from app.services.dub_script import CHARS_PER_SEC, spoken_length
from app.services.podcast_service import reword
from app.services.speech_text import clock
from app.services.toolkit_jobs import JobContext, JobPaused
from app.services.tts import MAX_FAILED, Minimax, clip_path, decode_pcm, synthesize_lines

logger = logging.getLogger(__name__)

_LATE_END_S = 1.0       # the voice may outlast the video by this much before it hurries


class Take(NamedTuple):
    clip: Path
    spoken: pace.Spoken
    speed: float


class Narration(NamedTuple):
    texts: List[str]                                    # as spoken
    clips: List[Optional[Path]]                         # None for a silent line
    tight: List[bool]                                   # shorten the pauses of this one
    times: List[Optional[Tuple[float, float]]]          # (begin, seconds of extra pause)


def load(clip: Path) -> np.ndarray:
    return np.frombuffer(decode_pcm(clip), np.int16)


class _Speaker:
    """The latest good take of every line."""

    def __init__(self, ctx: JobContext, script: List[Dict], voice: str, minimax: Minimax):
        self.ctx, self.voice, self.minimax = ctx, voice, minimax
        self.texts = [unit["zh"] for unit in script]
        self.takes: List[Optional[Take]] = [None] * len(script)

    @property
    def sizes(self) -> List[float]:
        return [spoken_length(text) for text in self.texts]

    def say(self, lines: List[int], speeds: List[float], what: str) -> Dict[int, Take]:
        clips = synthesize_lines(
            [(self.texts[i], self.voice) for i in lines], [float(s) for s in speeds], self.ctx.workdir / "tts", self.minimax,
            on_progress=lambda d, t: self.ctx.report("voicing", f"{what} {d}/{t} 句", d, t))
        return {i: self._take(i, clip, speed) for i, clip, speed in zip(lines, clips, speeds) if clip}

    def _take(self, line: int, clip: Path, speed: float) -> Take:
        return Take(clip, pace.measure(load(clip), self.texts[line]), speed)

    def retake(self, speeds: Dict[int, float]) -> Dict[int, Take]:
        """Other takes of lines that already have one, so a failure here is no reason to stop."""
        if not speeds:
            return {}
        try:
            return self.say(list(speeds), list(speeds.values()), "调整语速")
        except ValueError as exc:
            logger.warning("dub: some second takes are missing: %s", exc)
            paths = {i: clip_path(self.ctx.workdir / "tts", self.texts[i], self.voice, float(speed), self.minimax.model)
                     for i, speed in speeds.items()}
            return {i: self._take(i, path, speeds[i]) for i, path in paths.items() if path.exists()}

    def silent(self) -> List[int]:
        return [i for i, text in enumerate(self.texts) if text.strip() and self.takes[i] is None]


def narrate(ctx: JobContext, script: List[Dict], voice: str, minimax: Minimax, video_s: float) -> Narration:
    speaker = _Speaker(ctx, script, voice, minimax)
    room = pace.available(script, video_s)
    # Kept, so that editing a few lines later doesn't change the speed of all the others.
    plan = ctx.step("pace", lambda: _set_pace(speaker, room))
    speeds = pace.line_speeds(speaker.sizes, plan["rate"], room, plan["pace"])

    for i, take in speaker.say(list(range(len(script))), speeds, "中文配音").items():
        speaker.takes[i] = take
    _reword_refused(speaker, script, speeds)

    usual = pace.usual_rate(speaker.sizes, [t and t.spoken for t in speaker.takes])
    _slow_down_hurried(speaker, usual)
    placement = _catch_up(speaker, script, usual, video_s + _LATE_END_S)
    lengths = [0.0 if t is None else t.spoken.tight if tight else t.spoken.seconds
               for t, tight in zip(speaker.takes, placement.tight)]
    times = pace.schedule(script, lengths, [t and t.spoken for t in speaker.takes], placement, video_s + _LATE_END_S)
    rates = [pace.voiced_rate(size, t.spoken) / usual for size, t in zip(speaker.sizes, speaker.takes) if t and size >= 4]
    if rates:
        logger.info("dub job %s: pace %.2f, lines run %.2f to %.2f of the usual rate, %s with shorter pauses",
                    ctx.job_id, plan["pace"], min(rates), max(rates), sum(placement.tight))
    return Narration(speaker.texts, [t and t.clip for t in speaker.takes], placement.tight, times)


def _set_pace(speaker: _Speaker, room: List[float]) -> Dict[str, float]:
    """Voices differ, so speak a few long lines at normal speed first and measure."""
    sizes = speaker.sizes
    longest = sorted((i for i, size in enumerate(sizes) if size), key=lambda i: -sizes[i])
    said = speaker.say(longest[:min(4, max(2, len(longest) // 8))], [1.0] * 4, "试音") if longest else {}
    seconds = sum(take.spoken.seconds for take in said.values())
    rate = sum(sizes[i] for i in said) / seconds if seconds else CHARS_PER_SEC
    return {"rate": rate, "pace": pace.base_pace(sizes, rate, room)}


def _reword_refused(speaker: _Speaker, script: List[Dict], speeds: List[float]) -> None:
    """What MiniMax refuses is reworded once; if a lot is still refused, the script goes
    to the user (JobPaused), who can change it and carry on."""
    settings, ctx = get_settings(), speaker.ctx
    refused = speaker.silent()
    for n, i in enumerate(refused, start=1):
        ctx.check()
        ctx.report("voicing", f"改写 MiniMax 不肯念的句子 {n}/{len(refused)}", n, len(refused))
        text = speaker.texts[i]
        try:
            speaker.texts[i] = ctx.step(
                f"reworded-{hashlib.sha256(text.encode()).hexdigest()[:12]}",
                lambda: reword(text, settings.anthropic_api_key, settings.ai_model))
        except Exception as exc:  # noqa: BLE001 — then this line stays silent and is listed
            logger.warning("dub: could not reword line %s: %s", i, exc)
    if refused:
        # All lines again: the finished ones are on disk, and a few bad ones among many
        # are no reason to give up on the video.
        for i, take in speaker.say(list(range(len(script))), speeds, "中文配音").items():
            speaker.takes[i] = take
    left = speaker.silent()
    if left and (len(left) > max(2, len(script) * MAX_FAILED) or not any(speaker.takes)):
        where = "、".join(clock(script[i]["start"]) for i in left[:5]) + ("等" if len(left) > 5 else "")
        raise JobPaused(f"有 {len(left)} 句 MiniMax 不肯念（{where}），改一改再配音")


def _slow_down_hurried(speaker: _Speaker, usual: float) -> None:
    for _ in range(2):
        again = {}
        for i, (size, take) in enumerate(zip(speaker.sizes, speaker.takes)):
            speed = pace.slower(size, take.speed, take.spoken, usual, pace.HURRIED) if take else None
            if speed:
                again[i] = speed
        for i, take in speaker.retake(again).items():
            if take.spoken.voiced > speaker.takes[i].spoken.voiced:
                speaker.takes[i] = take


def _catch_up(speaker: _Speaker, script: List[Dict], usual: float, end_s: float) -> pace.Placement:
    """Plan the timing; lines that must hurry are spoken again, unless that sounds rushed."""
    lines = [i for i, take in enumerate(speaker.takes) if take]
    spoken = [speaker.takes[i].spoken for i in lines]
    plan = pace.catch_up([float(script[i]["start"]) for i in lines], [s.seconds for s in spoken], [s.tight for s in spoken], end_s)
    sizes = speaker.sizes
    faster = {}
    for i, factor in zip(lines, plan.faster):
        now = speaker.takes[i].speed
        speed = round(min(pace.MAX_SPEED, now * pace.hurry(sizes[i], speaker.takes[i].spoken, usual, factor)), 2)
        if speed > now + 0.01:
            faster[i] = speed
    for i, take in speaker.retake(faster).items():
        if pace.voiced_rate(sizes[i], take.spoken) <= usual * pace.CATCH_UP * 1.05:
            speaker.takes[i] = take
    leads, tight = [0.0] * len(script), [False] * len(script)
    for i, lead, short in zip(lines, plan.leads, plan.tight):
        leads[i], tight[i] = lead, short
    return pace.Placement([1.0] * len(script), leads, tight)
