"""炼 Forge: the Chinese script, the voices and MiniMax TTS."""
from __future__ import annotations

import logging
import os
import random
import re
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.core.config import get_settings
from app.services.llm_text import ask, check_length

logger = logging.getLogger(__name__)

AUDIO_DIR = Path(os.getenv("PODCAST_AUDIO_DIR", "/data/podcast_audio"))


def _ensure_audio_dir() -> Path:
    """Create AUDIO_DIR on first use — avoids mkdir at import time in test envs."""
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    return AUDIO_DIR

# MiniMax Chinese (Mandarin) system voices, curated into two pools.
# NARRATION_CATALOG drives the single-narration dropdown (and its 随机 option).
# DIALOGUE_CATALOG drives dialogue casting: host A = a random female, host B = a
# random male, chosen once per episode. Both are the single source of truth.

NARRATION_CATALOG: List[Dict[str, str]] = [
    # Female
    {"voice_id": "Chinese (Mandarin)_News_Anchor", "name": "新闻女主播 News Anchor", "gender": "female"},
    {"voice_id": "Chinese (Mandarin)_Mature_Woman", "name": "成熟御姐(正式) Mature Woman", "gender": "female"},
    {"voice_id": "Arrogant_Miss", "name": "傲娇御姐(偏凶) Arrogant Miss", "gender": "female"},
    {"voice_id": "Chinese (Mandarin)_Wise_Women", "name": "智慧女声 Wise Woman", "gender": "female"},
    {"voice_id": "Chinese (Mandarin)_ExplorativeGirl", "name": "好奇女孩 Explorative Girl", "gender": "female"},
    {"voice_id": "Chinese (Mandarin)_HK_Flight_Attendant", "name": "港风空姐 HK Flight Attendant", "gender": "female"},
    {"voice_id": "Chinese (Mandarin)_Gentle_Senior", "name": "温和长辈(女) Gentle Senior", "gender": "female"},
    # Male
    {"voice_id": "Chinese (Mandarin)_Radio_Host", "name": "电台主持 Radio Host", "gender": "male"},
    {"voice_id": "Chinese (Mandarin)_Male_Announcer", "name": "播音男声 Male Announcer", "gender": "male"},
    {"voice_id": "Chinese (Mandarin)_Reliable_Executive", "name": "沉稳高管(正式) Reliable Executive", "gender": "male"},
    {"voice_id": "Chinese (Mandarin)_Gentleman", "name": "绅士男声 Gentleman", "gender": "male"},
    {"voice_id": "Chinese (Mandarin)_Unrestrained_Young_Man", "name": "不羁青年 Unrestrained Young Man", "gender": "male"},
    {"voice_id": "Chinese (Mandarin)_Gentle_Youth", "name": "温柔青年 Gentle Youth", "gender": "male"},
]

DIALOGUE_CATALOG: List[Dict[str, str]] = [
    # Female (host A pool)
    {"voice_id": "Chinese (Mandarin)_Warm_Girl", "name": "温柔女孩 Warm Girl", "gender": "female"},
    {"voice_id": "Chinese (Mandarin)_Sweet_Lady", "name": "甜美女声 Sweet Lady", "gender": "female"},
    {"voice_id": "Chinese (Mandarin)_Crisp_Girl", "name": "清脆女孩 Crisp Girl", "gender": "female"},
    {"voice_id": "Chinese (Mandarin)_Soft_Girl", "name": "软糯女声 Soft Girl", "gender": "female"},
    {"voice_id": "Chinese (Mandarin)_Warm_Bestie", "name": "暖心闺蜜 Warm Bestie", "gender": "female"},
    # Male (host B pool)
    {"voice_id": "Chinese (Mandarin)_Humorous_Elder", "name": "幽默长者(男) Humorous Elder", "gender": "male"},
    {"voice_id": "Chinese (Mandarin)_Straightforward_Boy", "name": "直率男孩 Straightforward Boy", "gender": "male"},
    {"voice_id": "Chinese (Mandarin)_Pure-hearted_Boy", "name": "纯真男孩 Pure-hearted Boy", "gender": "male"},
    {"voice_id": "Chinese (Mandarin)_Southern_Young_Man", "name": "南方青年 Southern Young Man", "gender": "male"},
]

_NARRATION_VOICE_IDS = {v["voice_id"] for v in NARRATION_CATALOG}


_my_voices: Tuple[float, List[Dict[str, str]]] = (0.0, [])
_MY_VOICES_TTL_S = 3600


def my_voices() -> List[Dict[str, str]]:
    """The owner's cloned MiniMax voices, looked up at most once an hour. Only offered
    when the tools are behind a passcode: nobody else may speak with a real person's
    voice."""
    global _my_voices
    import httpx

    settings = get_settings()
    if not (settings.tools_passcode and settings.minimax_api_key):
        return []
    asked, voices = _my_voices
    if asked and time.monotonic() - asked < _MY_VOICES_TTL_S:
        return voices
    try:
        reply = httpx.post(
            f"{settings.minimax_api_base}/v1/get_voice",
            headers={"Authorization": f"Bearer {settings.minimax_api_key}"},
            json={"voice_type": "voice_cloning"}, timeout=15,
        )
        reply.raise_for_status()
        if (reply.json().get("base_resp") or {}).get("status_code", 0) != 0:
            raise ValueError(reply.json()["base_resp"])
        voices = [
            {"voice_id": v["voice_id"], "name": v["voice_id"], "gender": "mine"}
            for v in reply.json().get("voice_cloning") or []
        ]
    except (httpx.HTTPError, ValueError, KeyError):
        logger.warning("could not list the cloned voices")
        return voices  # the last known list, and ask again next time
    _my_voices = (time.monotonic(), voices)
    return voices


def pick_random_narration() -> str:
    """Return a random voice_id from the narration pool (any gender)."""
    return random.choice([v["voice_id"] for v in NARRATION_CATALOG])


def pick_dialogue_voice(gender: str) -> str:
    """Return a random dialogue voice_id of the given gender (female=host A, male=host B)."""
    return random.choice([v["voice_id"] for v in DIALOGUE_CATALOG if v["gender"] == gender])


def resolve_voice(requested: Optional[str]) -> str:
    """
    Resolve a single-narration voice request:
    - None / "" / "random" -> a random voice from the narration pool
    - a known narration voice_id -> that voice
    - an unknown voice_id -> fall back to random (avoids invalid-voice API errors)
    """
    if not requested or requested == "random":
        return pick_random_narration()
    if requested in _NARRATION_VOICE_IDS or requested in {v["voice_id"] for v in my_voices()}:
        return requested
    return pick_random_narration()


def get_chinese_title(
    english_title: str,
    transcript: str,
    anthropic_api_key: str,
    model: str,
) -> str:
    """
    Return a Chinese title for the episode.
    - If english_title is provided: translate it to Chinese.
    - If empty (live stream / oEmbed failed): infer a concise Chinese title from transcript.
    Returns a plain Chinese string, no quotes, no punctuation wrapping.
    """
    if english_title:
        prompt = (
            f"将以下视频标题翻译成中文，只输出翻译结果，不要引号或任何解释：\n{english_title}"
        )
    else:
        # Truncate transcript to first 1000 chars to keep tokens low
        snippet = transcript[:1000]
        prompt = (
            "根据以下视频讲稿片段，为这个视频起一个简洁的中文标题（10字以内），"
            "只输出标题本身，不要引号或任何解释：\n" + snippet
        )
    return ask(prompt, anthropic_api_key, model, max_tokens=300)


_CHARS_PER_SEC = 4.8     # MiniMax zh narration at normal speed
_CHUNK_CHARS = 300       # one TTS request; short enough that a failure costs little

_SINGLE_PROMPT = """你是一位专业的中文播客主持人。请将以下视频讲稿整理为一期播客脚本。

要求：
1. 全文写 {low}-{high} 个汉字（朗读约 {minutes} 分钟）。写满这个长度，宁可多讲例子和细节，也不要提前收尾
2. 语气自然口语化，像在和听众轻松对话
3. 开头一句话引入主题，结尾一句话总结收尾
4. 保留最重要的例子、数据和结论，不要编造讲稿里没有的内容
5. 直接输出播客脚本，不要标题、小标题、括号里的动作提示，也不要任何说明或前言

讲稿内容：
{transcript}"""

_DIALOGUE_PROMPT = """你是两位中文播客主持人（主持人A：女声，主持人B：男声）。
请将以下视频讲稿改编为一段自然的双人对话播客脚本。

要求：
1. 全文写 {low}-{high} 个汉字（朗读约 {minutes} 分钟）。写满这个长度，宁可多讲例子和细节，也不要提前收尾
2. 对话要自然、有来有往，A和B轮流发言，每次发言2-4句话
3. A负责引入话题和总结，B负责追问、补充例子和表达观点
4. 语气轻松口语化，像朋友间的专业讨论，不要编造讲稿里没有的内容
5. 严格按以下格式输出，每行一次发言，不要其他内容：

主持人A: [发言内容]
主持人B: [发言内容]
主持人A: [发言内容]
...

讲稿内容：
{transcript}"""

_LONGER_PROMPT = """{prompt}

---
下面是上一稿，只有 {count} 个字，太短了。请根据讲稿补充例子、数据和解释，扩写到 {low}-{high} 个汉字，格式要求不变，直接输出完整的新稿：
{draft}"""


def target_chars(transcript: str, minutes: int) -> int:
    """How long the script should be. A short video can't fill ten minutes without
    padding, so the target never exceeds what the source holds."""
    # Chinese and Japanese are counted by the character, spaces or not; the rest by the word.
    ideographs = len(re.findall(r"[\u3040-\u30ff\u4e00-\u9fff]", transcript))
    dense = ideographs > 0.3 * len(re.sub(r"\s", "", transcript))
    in_chinese = ideographs if dense else len(transcript.split()) * 1.7
    return int(max(min(minutes * 60 * _CHARS_PER_SEC, in_chinese * 0.8), 150))


def generate_script(transcript: str, minutes: int, fmt: str, anthropic_api_key: str, model: str) -> str:
    """The Chinese script: plain text for "single", 主持人A/B lines for "dialogue".
    Claude tends to stop early, so a clearly short draft is expanded once."""
    check_length(transcript)
    target = target_chars(transcript, minutes)
    size = {"low": target, "high": int(target * 1.15)}
    template = _SINGLE_PROMPT if fmt == "single" else _DIALOGUE_PROMPT
    prompt = template.format(minutes=minutes, transcript=transcript, **size)
    script = ask(prompt, anthropic_api_key, model, max_tokens=12000)
    if len(script) < target * 0.8:
        longer = ask(_LONGER_PROMPT.format(prompt=prompt, count=len(script), draft=script, **size),
                     anthropic_api_key, model, max_tokens=12000)
        script = max(script, longer, key=len)
    return script


def reword(text: str, api_key: str, model: str) -> str:
    """The same passage in plainer words, for text the voice service refused."""
    return ask("下面这段播客稿没能通过语音合成的内容审核。请换成平实、克制的说法，意思和长度尽量不变，"
               "只输出改写后的内容：\n" + text, api_key, model, max_tokens=2000)


_SPEAKER_RE = re.compile(r"^[\s*#>-]*(?:主持人|主播)?\s*([ABab])\s*(?:（[^）]*）|\([^)]*\))?\s*\**\s*[:：]\s*\**\s*(.*)$")


def parse_dialogue(script: str) -> List[Tuple[str, str]]:
    """主持人A/B lines -> [("A", text), …]. Accepts half- and full-width colons and
    bold labels; a line without a label continues the previous speaker."""
    lines: List[Tuple[str, str]] = []
    for raw in script.splitlines():
        raw = raw.strip()
        if not raw or set(raw) <= set("-*_=# "):
            continue
        m = _SPEAKER_RE.match(raw)
        if m:
            lines.append((m.group(1).upper(), m.group(2).strip(" *")))
        elif lines:
            speaker, text = lines[-1]
            lines[-1] = (speaker, f"{text}{raw}")
    return [(speaker, text) for speaker, text in lines if text]


def split_narration(script: str) -> List[str]:
    """Cut a narration into TTS-sized pieces at sentence ends."""
    pieces: List[str] = []
    for paragraph in script.splitlines():
        current = ""
        for sentence in re.findall(r"[^。！？!?]+[。！？!?]*[”」』]*", paragraph.strip()):
            if current and len(current) + len(sentence) > _CHUNK_CHARS:
                pieces.append(current)
                current = ""
            current += sentence
        if current.strip():
            pieces.append(current)
    return [p for p in pieces if re.search(r"\w", p)]  # drop separator lines like "---"


def _tts_bytes(
    text: str,
    voice_id: str,
    api_key: str,
    group_id: str,
    model: str = "speech-2.6-hd",
    api_base: str = "https://api.minimax.io",
    speed: float = 1.0,
) -> bytes:
    """
    Call MiniMax (海螺) T2A v2 API and return raw MP3 bytes.

    MiniMax is purpose-built for Mandarin (far better than ElevenLabs on Chinese).
    The API returns hex-encoded audio in data.audio; we decode it to raw MP3 bytes.
    Raises ValueError on a non-zero MiniMax status code.
    """
    import httpx

    url = f"{api_base}/v1/t2a_v2?GroupId={group_id}"
    resp = httpx.post(
        url,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "text": text,
            "stream": False,
            "voice_setting": {
                "voice_id": voice_id,
                "speed": speed,
                "vol": 1.0,
                "pitch": 0,
            },
            "audio_setting": {
                "sample_rate": 32000,
                "bitrate": 128000,
                "format": "mp3",
            },
        },
        timeout=120.0,
    )
    resp.raise_for_status()
    payload = resp.json()

    base = payload.get("base_resp") or {}
    if base.get("status_code", 0) != 0:
        raise ValueError(
            f"MiniMax TTS error {base.get('status_code')}: {base.get('status_msg')}"
        )

    audio_hex = (payload.get("data") or {}).get("audio")
    if not audio_hex:
        raise ValueError("MiniMax TTS returned no audio data")
    return bytes.fromhex(audio_hex)
