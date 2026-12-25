"""One plain question to Claude, for the 造 tools."""
from __future__ import annotations

import json
from typing import Any, Dict, Optional

# About four hours of speech. Longer input is refused rather than cut without a word.
MAX_SOURCE_CHARS = 200_000


def check_length(text: str) -> None:
    if len(text) > MAX_SOURCE_CHARS:
        raise ValueError(f"内容太长（{len(text):,} 字），最多能处理 {MAX_SOURCE_CHARS:,} 字，请拆开来做。")


def _stream(client, request):
    """The complete streamed reply. The SDK retries a request that doesn't start, but
    not one that breaks off halfway, so do that once here."""
    import anthropic

    for last_try in (False, True):
        try:
            with client.messages.stream(**request) as stream:
                return stream.get_final_message()
        except (anthropic.APIConnectionError, anthropic.InternalServerError, anthropic.APIStatusError) as exc:
            if last_try or isinstance(exc, (anthropic.BadRequestError, anthropic.AuthenticationError,
                                            anthropic.PermissionDeniedError, anthropic.NotFoundError)):
                raise


def ask(prompt: str, api_key: str, model: str, max_tokens: int, schema: Optional[Dict[str, Any]] = None) -> str:
    """The reply's text. Raises ValueError when the reply was cut off or is empty."""
    import anthropic

    client = anthropic.Anthropic(api_key=api_key, max_retries=4)
    request = {"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]}
    if schema:
        request["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
    if max_tokens > 16_000:  # long replies must be streamed or the connection times out
        message = _stream(client, request)
    else:
        message = client.messages.create(**request)
    text = "".join(b.text for b in message.content if isinstance(getattr(b, "text", None), str)).strip()
    if message.stop_reason == "refusal":
        raise ValueError("Claude 拒绝处理这段内容。")
    if message.stop_reason == "max_tokens":
        raise ValueError("生成的内容太长，没写完就断了，请重试。")
    if not text:
        raise ValueError("没有生成内容，请重试。")
    return text


def ask_json(prompt: str, api_key: str, model: str, max_tokens: int, schema: Dict[str, Any]) -> Dict[str, Any]:
    """A reply that the API itself holds to the schema, so there is no format to get wrong."""
    try:
        return json.loads(ask(prompt, api_key, model, max_tokens, schema))
    except json.JSONDecodeError as exc:
        raise ValueError("生成的格式不对，请点“重试”。") from exc
