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
        return MagicMock(content=[MagicMock(text=reply)], stop_reason="end_turn")

    client = MagicMock()
    client.messages.create.side_effect = create
    monkeypatch.setattr(anthropic, "Anthropic", lambda **k: client)
    return requests


GOOD = "标题：题目\n概括：一句话\n\n## 背景\n- 要点"


def test_summary_is_read_from_plain_lines(monkeypatch):
    requests = _reply(monkeypatch, '标题：题目\n概括：一句话\n\n## 背景\n- 作者把它叫做"氛围编程"，很常用\n- **重点**：要快\n\n## 空的\n')
    assert svc.generate_summary("正文", "k", "m") == {
        "title": "题目", "tldr": "一句话",
        "sections": [{"heading": "背景", "points": ['作者把它叫做"氛围编程"，很常用', "重点：要快"]}]}
    assert "视频时间" not in requests[0]["messages"][0]["content"]


def test_points_of_a_video_carry_their_time(monkeypatch):
    requests = _reply(monkeypatch, GOOD + "甲 [3:05]\n- 乙【1:02:03】。\n- 丙 [4:10-5:00]\n- 丁，全长 [约三小时]\n- 戊")
    out = svc.generate_summary("[3:05] 正文", "k", "m", timed=True)
    assert out["sections"][0]["points"] == ["要点甲 [3:05]", "乙 [1:02:03]", "丙 [4:10]", "丁，全长 [约三小时]", "戊"]
    assert "视频时间" in requests[0]["messages"][0]["content"]


def test_a_time_or_score_in_an_article_is_not_a_video_mark(monkeypatch):
    _reply(monkeypatch, GOOD + "，每天开放（9:30-11:30）\n- 三局取胜（25:20，25:18）")
    assert svc.generate_summary("正文", "k", "m")["sections"][0]["points"] == ["要点，每天开放（9:30-11:30）", "三局取胜（25:20，25:18）"]


def test_only_bold_marks_are_removed(monkeypatch):
    _reply(monkeypatch, GOOD + "\n- 用 2**10 和 **kwargs，再算 `x ** 2`\n- 这是**重点**内容，**Python** 也是\n- **价格：**20 美元\n- 2**10 和 3**2")
    assert svc.generate_summary("正文", "k", "m")["sections"][0]["points"][1:] == [
        "用 2**10 和 **kwargs，再算 `x ** 2`", "这是重点内容，Python 也是", "价格：20 美元", "2**10 和 3**2"]


def test_small_changes_in_the_format_lose_nothing(monkeypatch):
    reply = ("```\n# 标题: 题目\n**概括**：一句话，\n分两行写\n---\n### 步骤\n1. 先装 3.5 版\n2、再运行\n  命令 [0:09]\n"
             "3）用 pip\n  install\n• 完成\n\n以上摘要由字幕整理。\n```")
    _reply(monkeypatch, reply)
    out = svc.generate_summary("正文", "k", "m", timed=True)
    assert (out["title"], out["tldr"]) == ("题目", "一句话，分两行写")
    assert out["sections"] == [{"heading": "步骤", "points": [
        "先装 3.5 版", "再运行命令 [0:09]", "用 pip install", "完成"]}]


@pytest.mark.parametrize("reply", ["对不起，我做不到", "标题：题\n概括：一句话", "标题：题\n## 节\n- 点"])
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
