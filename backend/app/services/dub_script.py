"""配 Dub: from the spoken sentences to a Chinese voice-over script.

The whole transcript is translated in one go, so terms stay the same throughout and a
thought split over two sentences reads as one. Each line knows how long it may take,
because a line that can't be spoken in time ends up behind the picture.
"""
from __future__ import annotations

import logging
import re
from typing import Callable, Dict, List, Optional, Set, Tuple

from app.services.llm_text import ask

logger = logging.getLogger(__name__)

CHARS_PER_SEC = 4.6     # comfortable Chinese narration, counted as in spoken_length()
PAUSE_ROOM_S = 0.6      # of a pause in the original, this much may be talked into
_SECTION = 200          # sentences per request (about 17 minutes of a fast speaker)
_TOO_LONG, _TOO_SHORT = 1.12, 0.75   # lines this far from their limit are rewritten once
_PAUSE_S = 2.0          # lines are never joined across a longer pause: the picture has moved on
_MAX_MISSING = 0.1      # more untranslated speech than this and the dub isn't worth paying for

MARKS = r"[，。？！：；、,.?!:;]"
_HAN_RE = re.compile(r"[\u4e00-\u9fff]")
_FOREIGN_RE = re.compile(r"[가-힣ᄀ-ᇿ㄰-㆏぀-ヿ]")    # Hangul and kana: not translated
# "12-14|中文", also with the limit repeated after the range or before the text.
_UNIT_RE = re.compile(r"^(\d+)\s*(?:[-至到]\s*(\d+))?\s*(?:\[\d+\])?\s*\|\s*(?:\[\d+\]\s*|\d+\s*\|\s*)?(.+)$")
_SAME = str.maketrans({c: "-" for c in "–—－−‑‐~～〜"} | {"｜": "|"})
_TERM_RE = re.compile(r"^\s*#\s*(.+?)\s*[=＝]\s*(.+?)\s*$")

_PROMPT = """你在为一个视频写中文配音稿。视频标题：{title}

下面是原声的文字稿，每行是「序号 [字数上限] 原文」。字数上限是这一句的时间里能从容念完的字数：汉字算 1 个，标点算 1 个，英文词按长短算 2 到 5 个，数字按中文念法算。空行表示中间有较长的停顿。
{context}
请先列出需要统一译法的术语和人名，每行「# 原文 = 译法」，没有就不列。
再写配音稿，每行「起始序号-结束序号|中文」，只有一句时写「序号|中文」。

写稿要求：
- 每行由连续的一句或几句组成，念起来 3 到 12 秒。太短的句子和相邻的合并，但不要跨空行合并
- 从第一句到最后一句都要覆盖，不遗漏、不重复、不打乱顺序
- 每行的字数写到所含各句上限之和的九成到十成。写短了，画面还在讲，旁白就停了；写长了，就得念得飞快
- 先保住意思：数字、例子、原因、操作步骤都要译出来。放不下时压缩措辞、去掉口头禅和重复的话，不要丢掉内容
- 像真人讲解一样自然口语，前后连贯，不要翻译腔。不要添加原文没有的内容
- 产品名、代码、命令、按钮名保留英文，其余都译成中文
- 只输出术语和配音稿，不要任何说明

文字稿：
{lines}"""

_REFIT = """下面是视频配音稿里长短不合适的几行，格式是「序号 [目标字数] 中文 ‖ 原文」。请改写到目标字数的九成到十成：
- 太长的，压缩措辞，保留关键信息
- 太短的，把原文里省掉的意思补回来，说得更完整。原文没有的内容不要加，意思已经说全了就保持原样
字数的算法：汉字算 1 个，标点算 1 个，英文词按长短算 2 到 5 个，数字按中文念法算。读起来要自然。
每行输出「序号|中文」，不要任何说明。

{lines}"""


class TooManyGaps(ValueError):
    """Claude left out too much. Asking again may help; reading the same replies won't."""


def spoken_length(text: str) -> float:
    """Length in Chinese characters' worth of speaking time, measured on MiniMax: an
    English word takes as long as two to five characters, a number as long as its Chinese
    reading, and the pause at a punctuation mark almost one. Mirrored in frontend
    dub-script-review.tsx."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    numbers = sum(
        (len(whole) if year else _syllables(whole)) + (1 + len(decimals) if decimals else 0)
        for whole, decimals, year in re.findall(r"(\d+)(?:\.(\d+))?((?<=\d{4})年)?", text))
    latin = sum(max(2.0, 0.45 * len(word)) for word in re.findall(r"[A-Za-z]+", text))
    marks = re.findall(MARKS, re.sub(r"(?<=\d)[.:](?=\d)", "", text))
    return len(_HAN_RE.findall(text)) + latin + numbers + 3 * text.count("%") + 0.8 * len(marks)


def _syllables(number: str) -> int:
    """How long a whole number is when read in Chinese: 5000 is 五千, 12 is 十二."""
    if len(number) > 12 or (len(number) > 1 and number[0] == "0"):
        return len(number)  # read digit by digit
    count = 0
    for group in range((len(number) + 3) // 4):
        digits = number[max(0, len(number) - 4 * group - 4):len(number) - 4 * group]
        parts = re.findall(r"[1-9]|0+(?=[1-9])", digits.lstrip("0"))
        if parts:
            count += len(parts) + (group > 0)                       # digits and 零, then 万 or 亿
            count += sum(d != "0" for d in digits[:-1])             # 十, 百, 千
    if len(number) % 4 == 2 and number[0] == "1":
        count -= 1                                                  # 十二, not 一十二
    return max(count, 1)


def _limits(sentences: List[Dict], video_s: float) -> List[int]:
    """Characters that fit between the start of each sentence and the next one (or the
    end of the video), not counting a long pause as an invitation to talk through it."""
    limits = []
    for i, s in enumerate(sentences):
        following = float(sentences[i + 1]["start"]) if i + 1 < len(sentences) else video_s
        end = min(float(s["end"]) + PAUSE_ROOM_S, following)
        limits.append(max(int((float(end) - float(s["start"])) * CHARS_PER_SEC), 2))
    return limits


def _usable(zh: str, source: str) -> bool:
    """Reject text that is still in the source language. A very short line without
    Chinese ("OK", "Cursor 2.0") is a name or code word and fine to read out."""
    if not zh or _FOREIGN_RE.search(zh):
        return False
    return bool(_HAN_RE.search(zh)) or len(source.split()) <= 3


def _pauses(sentences: List[Dict]) -> Set[int]:
    """Sentences that start after a long pause."""
    return {i for i in range(1, len(sentences))
            if float(sentences[i]["start"]) - float(sentences[i - 1]["end"]) > _PAUSE_S}


def _match_unit(line: str) -> Optional[Tuple[int, int, str]]:
    """(from, to, zh), tolerating list marks, bold, table bars and any kind of dash
    around the numbers."""
    head, bar, rest = line.translate(_SAME).strip().lstrip("|*->` ").partition("|")
    m = _UNIT_RE.match(re.sub(r"[*`]", "", head).strip() + bar + rest)
    text = m.group(3).strip().rstrip("|").strip() if m else ""
    return (int(m.group(1)), int(m.group(2) or m.group(1)), text) if m and text else None


def _parse(reply: str, wanted: List[int], pauses: Set[int]) -> Tuple[Dict[str, str], List[Tuple[int, int, str]]]:
    """(terms, [(from, to, zh)]) with only in-range, non-overlapping lines that don't
    run across a pause."""
    terms: Dict[str, str] = {}
    units: List[Tuple[int, int, str]] = []
    allowed, last = set(wanted), -1
    for line in reply.splitlines():
        term = _TERM_RE.match(line)
        if term:
            terms[term.group(1)] = term.group(2)
            continue
        unit = _match_unit(line)
        if unit is None:
            continue
        first, final, _ = unit
        span = range(first, final + 1)
        if first > last and span and allowed.issuperset(span) and pauses.isdisjoint(span[1:]):
            units.append(unit)
            last = final
    return terms, units


def write_script(
    sentences: List[Dict], title: str, video_s: float, api_key: str, model: str,
    on_progress: Optional[Callable[[int, int], None]] = None,
    keep: Callable[[str, Callable[[], Dict]], Dict] = lambda name, make: make(),
) -> List[Dict]:
    """[{start, end, source, zh, limit}] covering every sentence in order. A stretch that
    could not be translated has zh "" and is reported to the user, never read out in
    the original language. ``keep(name, make)`` may store each paid reply, so that a
    retry doesn't ask for it again."""
    limits, pauses = _limits(sentences, video_s), _pauses(sentences)
    terms: Dict[str, str] = {}
    done: List[Tuple[int, int, str]] = []

    def translate(indices: List[int], name: str, joinable: bool) -> None:
        context = ""
        if terms:
            context += "\n前文已经定好的译法，请沿用：" + "；".join(f"{k} = {v}" for k, v in terms.items()) + "\n"
        before = [zh for first, _, zh in done if first < indices[0]][-3:]
        if before:
            context += "\n前面刚讲到：" + "".join(before) + "\n"
        lines = []
        for i in indices:
            if i in pauses and lines:
                lines.append("")
            lines.append(f"{i} [{limits[i]}] {sentences[i]['text']}")
        prompt = _PROMPT.format(title=title, context=context, lines="\n".join(lines))
        reply = keep(name, lambda: {"reply": ask(prompt, api_key, model, max_tokens=32000)})["reply"]
        new_terms, units = _parse(reply, indices, set() if joinable else pauses)
        for key, value in new_terms.items():
            terms.setdefault(key, value)
        for first, final, zh in units:
            if _usable(zh, " ".join(sentences[i]["text"] for i in range(first, final + 1))):
                done.append((first, final, zh))
        done.sort()

    total = len(sentences)
    for start in range(0, total, _SECTION):
        if on_progress:
            on_progress(start, total)
        translate(list(range(start, min(start + _SECTION, total))), f"script-{start}", joinable=False)
    for gap in _gaps(done, total):
        if on_progress:
            on_progress(total - len(gap), total)
        try:
            translate(gap, f"script-gap-{gap[0]}-{gap[-1]}", joinable=True)
        except Exception:  # noqa: BLE001 — the rest of the script is fine; this stays silent and is listed
            logger.exception("dub: could not fill the gap %s-%s", gap[0], gap[-1])

    gaps = _gaps(done, total)
    speech = sum(len(s["text"]) for s in sentences) or 1
    lost = sum(len(sentences[i]["text"]) for gap in gaps for i in gap)
    if not done or lost / speech > _MAX_MISSING and sum(map(len, gaps)) > 1:
        raise TooManyGaps("有太多句子没译出来，请点“重试”。")

    script = [_unit(sentences, limits, first, final, zh) for first, final, zh in done]
    script += [_unit(sentences, limits, gap[0], gap[-1], "") for gap in gaps]
    script.sort(key=lambda u: u["start"])
    _refit(script, api_key, model)
    return script


def _gaps(done: List[Tuple[int, int, str]], total: int) -> List[List[int]]:
    """Runs of sentences no line covers."""
    covered = {i for first, final, _ in done for i in range(first, final + 1)}
    runs: List[List[int]] = []
    for i in range(total):
        if i in covered:
            continue
        if runs and runs[-1][-1] == i - 1:
            runs[-1].append(i)
        else:
            runs.append([i])
    return runs


def _unit(sentences: List[Dict], limits: List[int], first: int, final: int, zh: str) -> Dict:
    return {
        "start": sentences[first]["start"], "end": sentences[final]["end"],
        "source": " ".join(sentences[i]["text"] for i in range(first, final + 1)),
        "zh": zh, "limit": sum(limits[first:final + 1]),
    }


def _refit(script: List[Dict], api_key: str, model: str) -> None:
    """Ask once for better fitting versions of the lines that are far too long or short."""
    def off(unit: Dict) -> bool:
        length = spoken_length(unit["zh"])
        return bool(unit["zh"]) and (length > unit["limit"] * _TOO_LONG or 12 <= unit["limit"] > length / _TOO_SHORT)

    wrong = [i for i, u in enumerate(script) if off(u)]
    if not wrong:
        return
    lines = "\n".join(f"{i} [{script[i]['limit']}] {script[i]['zh']} ‖ {script[i]['source']}" for i in wrong)
    try:
        reply = ask(_REFIT.format(lines=lines), api_key, model, max_tokens=32000)
    except Exception as exc:  # noqa: BLE001 — the first version still works, just less evenly
        logger.warning("dub: could not refit %s lines: %s", len(wrong), exc)
        return
    for line in reply.splitlines():
        better = _match_unit(line)
        if better and better[0] == better[1] and better[0] in wrong:
            unit, text = script[better[0]], better[2].partition("‖")[0].strip()
            miss = abs(spoken_length(text) - unit["limit"])
            if _HAN_RE.search(text) and miss < abs(spoken_length(unit["zh"]) - unit["limit"]):
                unit["zh"] = text
