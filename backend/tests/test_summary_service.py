import json

import pytest

import app.services.summary_service as svc
from app.services.llm_text import MAX_SOURCE_CHARS


def _reply(monkeypatch, reply):
    """Fake the Anthropic client; returns the requests it received."""
    from unittest.mock import MagicMock
    import anthropic

    requests = []

    def create(**request):
        requests.append(request)
        return MagicMock(content=[MagicMock(text=reply if isinstance(reply, str) else json.dumps(reply))], stop_reason="end_turn")

    client = MagicMock()
    client.messages.create.side_effect = create
    monkeypatch.setattr(anthropic, "Anthropic", lambda **k: client)
    return requests


GOOD = {"title": "标题", "tldr": "一句话", "sections": [
    {"heading": "背景", "points": [{"text": "他说“你好”"}, {"text": " "}]}, {"heading": "空的", "points": []}]}


def test_summary_comes_back_as_checked_json(monkeypatch):
    requests = _reply(monkeypatch, GOOD)
    assert svc.generate_summary("正文", "k", "m") == {
        "title": "标题", "tldr": "一句话", "sections": [{"heading": "背景", "points": ["他说“你好”"]}]}
    schema = requests[0]["output_config"]["format"]["schema"]
    point = schema["properties"]["sections"]["items"]["properties"]["points"]["items"]
    assert point["required"] == ["text"] and "视频时间" not in requests[0]["messages"][0]["content"]
    assert "不要用英文双引号" in requests[0]["messages"][0]["content"]


def test_points_of_a_video_carry_their_time(monkeypatch):
    points = [{"text": "甲", "time": "3:05"}, {"text": "乙", "time": "[1:02:03]"}, {"text": "丙", "time": "开头"}]
    requests = _reply(monkeypatch, {**GOOD, "sections": [{"heading": "h", "points": points}]})
    out = svc.generate_summary("[3:05] 正文", "k", "m", timed=True)
    assert out["sections"][0]["points"] == ["甲 [3:05]", "乙 [1:02:03]", "丙"]
    assert "视频时间" in requests[0]["messages"][0]["content"]


@pytest.mark.parametrize("reply", ["not json", {**GOOD, "tldr": ""}, {**GOOD, "sections": []}])
def test_useless_replies_are_refused(monkeypatch, reply):
    _reply(monkeypatch, reply)
    with pytest.raises(ValueError, match="重试"):
        svc.generate_summary("正文", "k", "m")


def test_long_input_is_read_in_full_or_refused(monkeypatch):
    """Input used to be cut at 20,000 characters without a word."""
    requests = _reply(monkeypatch, GOOD)
    svc.generate_summary("字" * 60_000 + "结尾", "k", "m")
    assert "结尾" in requests[0]["messages"][0]["content"]
    with pytest.raises(ValueError, match="内容太长"):
        svc.generate_summary("字" * (MAX_SOURCE_CHARS + 1), "k", "m")
