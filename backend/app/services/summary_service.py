"""织 Loom: a structured Chinese summary."""
from __future__ import annotations

import re
from typing import Any, Dict

from app.services.llm_text import ask_json, check_length

_SUMMARY_PROMPT = """你是一位专业的中文内容编辑。请阅读以下内容，写一份结构化中文摘要。

请根据内容类型，自行决定最合适的分节方式。例如：
- 新闻/资讯 → 背景、关键事实、影响
- 教程/方法 → 核心要点、操作步骤、行动建议
- 观点/评论 → 主要论点、支撑论据、结论
- 访谈/对话 → 核心话题、精彩观点、金句

要求：
- 标题不超过 20 字；tldr 用一句话总结核心内容
- 2-4 个小节，每节 2-6 条要点
- 标题与要点全部使用中文，简洁清晰
- 要用引号时用中文引号“”，不要用英文双引号，否则句子会从那里断掉{timing}

内容：
{content}"""

_TIMING = "\n- 内容里的 [分:秒] 是视频时间。每条要点的 time 填它对应的那个时间，照抄，例如 3:05"
_TIME_RE = re.compile(r"(?:\d+:)?\d{1,3}:\d{2}")


def _schema(timed: bool) -> Dict[str, Any]:
    def obj(**properties: Any) -> Dict[str, Any]:
        return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}

    text = {"type": "string"}
    point = obj(text=text, time=text) if timed else obj(text=text)
    section = obj(heading=text, points={"type": "array", "items": point})
    return obj(title=text, tldr=text, sections={"type": "array", "items": section})


def generate_summary(text: str, anthropic_api_key: str, model: str, timed: bool = False) -> Dict:
    """Return {title, tldr, sections: [{heading, points: [str]}]} (all Chinese). With
    `timed`, the text carries [m:ss] marks and each point ends with the one it came
    from ("要点 [3:05]"), which the page turns into a link."""
    check_length(text)
    reply = ask_json(
        _SUMMARY_PROMPT.format(content=text, timing=_TIMING if timed else ""),
        anthropic_api_key, model, max_tokens=8192, schema=_schema(timed),
    )
    sections = []
    for section in reply["sections"]:
        points = [_point(p) for p in section["points"] if p["text"].strip()]
        if section["heading"].strip() and points:
            sections.append({"heading": section["heading"].strip(), "points": points})
    if not reply["tldr"].strip() or not sections:
        raise ValueError("摘要不完整，请点“重试”。")
    return {"title": reply["title"].strip(), "tldr": reply["tldr"].strip(), "sections": sections}


def _point(point: Dict[str, str]) -> str:
    time = point.get("time", "").strip(" []")
    return f"{point['text'].strip()} [{time}]" if _TIME_RE.fullmatch(time) else point["text"].strip()
