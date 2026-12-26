"""How fast each line of a dub is spoken, and when.

The rules come from the owner's daily videos, where viewers complained about phrases at
"2x speed" followed by silence:
- One pace for the whole video, set so that the voice fills the time the speaker talks.
- A line may be a little slower or faster than that to match its own time, never more
  than its neighbours can hide.
- MiniMax's speed setting is not a measure of speed (it reads short lines much faster),
  so every line is measured, and one that comes out hurried is spoken again.
- The voice may trail the picture by up to two seconds and catches up in pauses. If that
  is not enough, first the pauses get shorter, then a whole run of lines gets faster.
- Time left over goes into the pauses inside a line, not into one long silence after it.
Nothing is ever stretched or squeezed after it was spoken.
"""
from __future__ import annotations

import re
import statistics
from typing import Dict, List, NamedTuple, Optional, Tuple

import numpy as np

from app.services.dub_script import MARKS, PAUSE_ROOM_S
from app.services.tts import PCM_RATE

SLOWEST, FASTEST = 0.85, 1.15   # the pace of a whole video; slower sounds sleepy
LINE_RANGE = 1.12               # one line against the pace
MAX_SPEED = 1.3                 # no line is ever asked for more
CATCH_UP = 1.25                 # how much faster a late run of lines may get
MAX_LAG_S = 2.0                 # how far the voice may trail the picture
MAX_LEAD_S = 1.0                # how much too early a line may begin, to share the catching up
HURRIED = 1.15                  # a line this much faster than the video's rate is spoken again
_GAP_S = 0.25                   # between two lines

_FRAME = PCM_RATE // 50         # 20 ms
_LOUD = 0.01 * 32768            # quieter frames are silence
_LEAD, _TAIL = int(0.04 * PCM_RATE), int(0.15 * PCM_RATE)
_SHORT_PAUSE_S = 0.3            # what a pause shrinks to when time is short
_LONG_PAUSE_S = 0.9             # and the most it grows to when there is time left
_MAX_GROWTH_S = 0.5


class Spoken(NamedTuple):
    """One clip, measured. Times in seconds; pauses are (first frame, last frame + 1)."""
    seconds: float      # without the silence around it
    tight: float        # and with its pauses shortened
    voiced: float       # sound only
    pauses: List[Tuple[int, int]]
    stops: int          # punctuation marks inside the text


def _loud(pcm: np.ndarray) -> np.ndarray:
    n = len(pcm) // _FRAME
    frames = pcm[:n * _FRAME].astype(np.float32).reshape(n, _FRAME)
    return np.sqrt((frames * frames).mean(axis=1)) > _LOUD if n else np.zeros(0, dtype=bool)


def _bounds(pcm: np.ndarray, loud: np.ndarray) -> Tuple[int, int]:
    at = np.flatnonzero(loud)
    if len(at) == 0:
        return 0, len(pcm)
    return max(0, at[0] * _FRAME - _LEAD), min(len(pcm), (at[-1] + 1) * _FRAME + _TAIL)


def _pauses(loud: np.ndarray) -> List[Tuple[int, int]]:
    """Silent stretches of 0.1 s or more between words."""
    at = np.flatnonzero(loud)
    return [(int(a) + 1, int(b)) for a, b in zip(at, at[1:]) if b - a - 1 >= 5]


def stops(text: str) -> int:
    """How many of its pauses are where a speaker would pause: at a mark, not between
    two words of one phrase."""
    inner = re.sub(rf"(?:{MARKS}|\s)+$", "", text)
    return len(re.findall(rf"{MARKS}+", re.sub(r"(?<=\d)[.,:](?=\d)", "", inner)))


def measure(pcm: np.ndarray, text: str) -> Spoken:
    loud = _loud(pcm)
    first, last = _bounds(pcm, loud)
    pauses = _pauses(loud)
    saved = sum(max(0.0, (b - a) / 50 - _SHORT_PAUSE_S) for a, b in pauses)
    seconds = (last - first) / PCM_RATE
    return Spoken(seconds, seconds - saved, float(loud.sum()) / 50, pauses, stops(text))


def shape(pcm: np.ndarray, text: str, tight: bool = False, extra_s: float = 0.0) -> np.ndarray:
    """The clip without the silence around it, its pauses shortened (``tight``) or made
    ``extra_s`` longer altogether. The words are never touched."""
    loud = _loud(pcm)
    first, last = _bounds(pcm, loud)
    pauses = _pauses(loud)
    if not pauses or not (tight or extra_s > 0):
        return pcm[first:last]
    lengths = [(b - a) / 50 for a, b in pauses]
    if tight:
        change = [min(0.0, _SHORT_PAUSE_S - s) for s in lengths]
    else:
        change = _grow(lengths, extra_s, stops(text))
    parts, at = [], first
    for (a, b), seconds in zip(pauses, change):
        middle = (a + b) // 2 * _FRAME
        n = int(abs(seconds) * PCM_RATE)
        if seconds < 0:
            parts.append(pcm[at:middle - n // 2])
            at = middle + (n - n // 2)
        else:
            parts += [pcm[at:middle], np.zeros(n, dtype=pcm.dtype)]
            at = middle
    return np.concatenate([*parts, pcm[at:last]])


def _grow(lengths: List[float], extra_s: float, count: int) -> List[float]:
    """Share extra time out over the ``count`` longest pauses, more to the longer ones."""
    longest = set(sorted(range(len(lengths)), key=lambda i: -lengths[i])[:count])
    room = [max(0.0, min(_MAX_GROWTH_S, _LONG_PAUSE_S - s)) if i in longest else 0.0 for i, s in enumerate(lengths)]
    weights = [r * s for r, s in zip(room, lengths)]
    total = sum(weights)
    if total == 0:
        return [0.0] * len(lengths)
    return [min(r, extra_s * w / total) for r, w in zip(room, weights)]


def growth(spoken: Spoken, extra_s: float) -> float:
    """How much longer shape(extra_s=…) really makes the clip."""
    return sum(_grow([(b - a) / 50 for a, b in spoken.pauses], extra_s, spoken.stops))


def available(units: List[Dict], video_s: float) -> List[float]:
    """Seconds each line should fill: while the speaker talks, not the pause after it."""
    out = []
    for i, unit in enumerate(units):
        following = float(units[i + 1]["start"]) if i + 1 < len(units) else video_s
        until = min(following, float(unit["end"]) + PAUSE_ROOM_S)
        out.append(max(0.5, until - float(unit["start"])))
    return out


def base_pace(sizes: List[float], rate: float, room: List[float]) -> float:
    """One speed for the whole video. ``sizes`` in characters, ``rate`` in characters per
    second as this voice speaks at speed 1. Silent lines (size 0) don't count."""
    total = sum(r for size, r in zip(sizes, room) if size)
    return min(FASTEST, max(SLOWEST, sum(sizes) / rate / max(total, 0.1)))


def line_speeds(sizes: List[float], rate: float, room: List[float], pace: float) -> List[float]:
    """The speed of each line: near the pace, and near its neighbours."""
    raw = [min(pace * LINE_RANGE, max(pace / LINE_RANGE, SLOWEST, size / rate / r)) if size else pace
           for size, r in zip(sizes, room)]
    smooth = []
    for i, speed in enumerate(raw):
        before, after = raw[max(0, i - 1)], raw[min(len(raw) - 1, i + 1)]
        smooth.append(round(float(0.25 * before + 0.5 * speed + 0.25 * after), 2))
    return smooth


class Placement(NamedTuple):
    faster: List[float]     # factor on the line's speed; 1.0 almost everywhere
    leads: List[float]      # seconds a line may begin before its sentence
    tight: List[bool]       # shorten its pauses


def catch_up(starts: List[float], spoken: List[float], tights: List[float], end_s: float) -> Placement:
    """Which lines must hurry so that the voice never trails by more than MAX_LAG_S and
    ends with the video. A run of lines that would be late (back to the last one that
    began on time) first has its pauses shortened, then begins a little earlier, which
    makes the lines before it share the work, and only then is spoken faster as a whole.
    Ported from plan_speeds() in the owner's tools/video/make_dub.py."""
    n_all = len(starts)
    faster, leads, tight = [1.0] * n_all, [0.0] * n_all, [False] * n_all
    lengths, given_up = list(spoken), set()

    def deadline(n: int) -> float:
        return min(starts[n + 1] + MAX_LAG_S, end_s) if n + 1 < n_all else end_s

    for _ in range(40 * n_all + 40):
        t, head, late = 0.0, 0, None
        for n in range(n_all):
            if starts[n] - leads[n] >= t - 1e-6:
                head = n
            t = max(starts[n] - leads[n], t) + lengths[n] / faster[n]
            if t > deadline(n) + 0.05 and n not in given_up:
                late = n
                break
        if late is None:
            break
        run = range(head, late + 1)
        if not all(tight[j] for j in run):
            for j in run:
                tight[j] = True
                lengths[j] = min(spoken[j], tights[j])
            continue
        room = max(0.3, deadline(late) - (starts[head] - leads[head]))
        need = min(CATCH_UP, sum(lengths[j] for j in run) / room * 1.03)
        if head > 0 and leads[head] < MAX_LEAD_S - 1e-6 and need > 1.08:
            leads[head] = min(MAX_LEAD_S, leads[head] + max(0.1, t - deadline(late)))
            continue
        if all(faster[j] >= need - 0.005 for j in run):
            given_up.add(late)  # as fast and as early as allowed
            continue
        for j in run:
            faster[j] = max(faster[j], need)
    for order in (range(n_all - 2, -1, -1), range(1, n_all)):  # no sudden change of speed
        for n in order:
            neighbour = n + 1 if order.step == -1 else n - 1
            faster[n] = max(faster[n], faster[neighbour] / 1.1)
    return Placement(faster, leads, tight)


def schedule(units: List[Dict], lengths: List[float], measured: List[Optional[Spoken]], plan: Placement,
             end_s: float) -> List[Optional[Tuple[float, float]]]:
    """[(begin, seconds of extra pause)] per line; None for a silent one. A line that is
    done early gets longer pauses, and starts a moment later when that is not enough."""
    out: List[Optional[Tuple[float, float]]] = []
    t = 0.0
    for i, unit in enumerate(units):
        if measured[i] is None:
            out.append(None)
            continue
        begin = max(float(unit["start"]) - plan.leads[i], t)
        following = next((float(units[j]["start"]) - plan.leads[j] for j in range(i + 1, len(units)) if measured[j]), end_s)
        until = min(following - _GAP_S, float(unit["end"]) + 0.2)
        spare = until - (begin + lengths[i])
        extra = 0.0
        if spare > 0.3 and not plan.tight[i]:
            extra = growth(measured[i], spare)
            begin += min(0.4, max(0.0, spare - extra) / 3)
        out.append((begin, extra))
        t = begin + lengths[i] + extra
    return out


def voiced_rate(size: float, spoken: Spoken) -> float:
    return size / spoken.voiced if spoken.voiced > 0.05 else 0.0


def usual_rate(sizes: List[float], measured: List[Optional[Spoken]]) -> float:
    """Characters per second of sound in the typical line."""
    rates = [(size, voiced_rate(size, m)) for size, m in zip(sizes, measured) if m and size]
    long = [r for size, r in rates if size >= 10 and r] or [r for _, r in rates if r]
    return statistics.median(long) if long else 5.0


def hurry(size: float, spoken: Spoken, usual: float, factor: float) -> float:
    """How much of a planned speed-up a line can take before it sounds rushed."""
    rate = voiced_rate(size, spoken)
    return min(factor, max(1.0, usual * CATCH_UP / rate)) if rate else factor


def slower(size: float, speed: float, spoken: Spoken, usual: float, limit: float, floor: float = 0.7) -> Optional[float]:
    """The speed to try next for a line that came out hurried; None when it is fine."""
    rate = voiced_rate(size, spoken)
    if size < 4 or rate <= usual * limit or speed <= floor + 0.005:
        return None
    return round(max(floor, speed * usual * (limit - 0.07) / rate), 2)
