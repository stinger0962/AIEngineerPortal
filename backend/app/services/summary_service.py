"""织 Loom: a structured Chinese summary."""
from __future__ import annotations

import re
from typing import Dict, List

from app.services.llm_text import ask, check_length

# Plain lines, not JSON: Claude likes to put "quotes" in Chinese text, and in JSON one
# unescaped quote either breaks the reply or, when the API enforces a schema, ends the
# sentence right there without any error.
_SUMMARY_PROMPT = """你是一位专业的中文内容编辑。请阅读以下内容，写一份结构化中文摘要。

请根据内容类型，自行决定最合适的分节方式。例如：
- 新闻/资讯 → 背景、关键事实、影响
- 教程/方法 → 核心要点、操作步骤、行动建议
- 观点/评论 → 主要论点、支撑论据、结论
- 访谈/对话 → 核心话题、精彩观点、金句

严格按这个格式输出，不要代码块，不要任何说明：

标题：不超过 20 字的标题
概括：一句话总结核心内容

## 小节标题
- 一条要点{mark}
- 一条要点{mark}

要求：
- 2-4 个小节，每节 2-6 条要点，每条要点只占一行
- 标题与要点全部使用中文，简洁清晰{timing}

内容：
{content}"""

_TIMING = "\n- 内容里的 [分:秒] 是视频时间。每条要点末尾用方括号写上它对应的那个时间，只写一个，照抄"
_TIME = r"(?:\d+:)?\d{1,3}:\d{2}"
# The time at the end of a point; of a range, the first one counts.
_MARK_RE = re.compile(rf"\s*[\[［【（(]\s*({_TIME})[^\]］】）)]*[\]］】）)]\s*[。.]?$")
_BULLET_RE = re.compile(r"(?:[-*•·●○▪–—]|\d+(?:[.、](?!\d)|[)）])|[①-⑳])\s*")
# Bold around words, not the ** of 2**10 or **kwargs.
_BOLD_RE = re.compile(
    r"(?:(?<![A-Za-z0-9_*])\*\*|(?<!\*)\*\*(?=[^\x00-\x7f]))(?=\S)([^*`]+?)(?<=\S)"
    r"(?:\*\*(?![A-Za-z0-9_*])|(?<=[^\x00-\x7f])\*\*(?!\*))")
_FIELD_RE = re.compile(r"^(标题|概括)\s*[:：]\s*(.*)$")


def generate_summary(text: str, anthropic_api_key: str, model: str, timed: bool = False) -> Dict:
    """Return {title, tldr, sections: [{heading, points: [str]}]} (all Chinese). With
    `timed`, the text carries [m:ss] marks and each point ends with the one it came
    from ("要点 [3:05]"), which the page turns into a link."""
    check_length(text)
    reply = ask(
        _SUMMARY_PROMPT.format(content=text, mark=" [3:05]" if timed else "", timing=_TIMING if timed else ""),
        anthropic_api_key, model, max_tokens=8192,
    )
    summary = _parse(reply, timed)
    if not summary["tldr"] or not summary["sections"]:
        raise ValueError("摘要不完整，请点“重试”。")
    return summary


def _parse(reply: str, timed: bool) -> Dict:
    fields = {"标题": "", "概括": ""}
    current = ""
    sections: List[Dict] = []
    after_blank = False
    for raw in reply.splitlines():
        line = _BOLD_RE.sub(r"\1", raw).strip()
        field = _FIELD_RE.match(line.lstrip("#- "))
        if field and not any(s["points"] for s in sections):
            current = field.group(1)
            fields[current] = field.group(2).strip()
        elif line.startswith("#"):
            sections.append({"heading": line.lstrip("# ").strip(), "points": []})
        elif re.search(r"\w", line) and not sections:
            if current == "概括":
                fields[current] = _join(fields[current], line)
        elif re.search(r"\w", line):
            points = sections[-1]["points"]
            bullet = _BULLET_RE.match(line)
            if bullet or not points:
                points.append(line[bullet.end():] if bullet else line)
            elif not after_blank:  # a point that runs over two lines; after a gap it is a closing remark
                points[-1] = _join(points[-1], line)
        after_blank = not line
    if timed:
        for section in sections:
            section["points"] = [_MARK_RE.sub(r" [\1]", point) for point in section["points"]]
    return {
        "title": fields["标题"], "tldr": fields["概括"],
        "sections": [s for s in sections if s["heading"] and s["points"]],
    }


def _join(before: str, after: str) -> str:
    return before + (" " if re.search(r"[!-~]$", before) and re.match(r"[!-~]", after) else "") + after
