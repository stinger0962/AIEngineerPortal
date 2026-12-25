import pytest


def _mock_claude(monkeypatch, response_text):
    from unittest.mock import MagicMock
    import anthropic
    msg = MagicMock()
    msg.content = [MagicMock(text=response_text)]
    client = MagicMock()
    client.messages.create.return_value = msg
    monkeypatch.setattr(anthropic, "Anthropic", lambda **k: client)
    return client


def test_generate_summary_parses_valid_json(monkeypatch):
    from app.services.summary_service import generate_summary
    _mock_claude(monkeypatch, '{"title":"标题","tldr":"一句话","sections":[{"heading":"背景","points":["要点1","要点2"]},{"heading":"影响","points":["影响1"]}]}')
    out = generate_summary("正文内容", "fake_key", "fake_model")
    assert out["title"] == "标题"
    assert out["tldr"] == "一句话"
    assert out["sections"][0]["heading"] == "背景"
    assert out["sections"][0]["points"] == ["要点1", "要点2"]
    assert out["sections"][1]["heading"] == "影响"


def test_generate_summary_strips_code_fences(monkeypatch):
    from app.services.summary_service import generate_summary
    _mock_claude(monkeypatch, '```json\n{"title":"T","tldr":"x","sections":[{"heading":"H","points":["p"]}]}\n```')
    out = generate_summary("正文", "k", "m")
    assert out["tldr"] == "x"
    assert out["sections"][0]["heading"] == "H"


def test_generate_summary_malformed_raises(monkeypatch):
    from app.services.summary_service import generate_summary
    _mock_claude(monkeypatch, "this is not json at all")
    with pytest.raises(ValueError, match="重试"):
        generate_summary("正文", "k", "m")


def test_generate_summary_missing_sections_raises(monkeypatch):
    from app.services.summary_service import generate_summary
    _mock_claude(monkeypatch, '{"title":"T","tldr":"x"}')
    with pytest.raises(ValueError, match="重试"):
        generate_summary("正文", "k", "m")


def test_generate_summary_tries_again_after_broken_json(monkeypatch):
    import app.services.summary_service as svc

    replies = ['{"title": "他说"你好"", "tldr"', '{"title":"t","tldr":"x","sections":[{"heading":"h","points":["p"]}]}']
    monkeypatch.setattr(svc, "ask", lambda *a, **k: replies.pop(0))
    assert svc.generate_summary("内容", "k", "m")["tldr"] == "x"


def test_long_input_is_read_in_full_or_refused(monkeypatch):
    """Input used to be cut at 20,000 characters without a word."""
    import pytest
    import app.services.summary_service as svc
    from app.services.llm_text import MAX_SOURCE_CHARS

    seen = []
    monkeypatch.setattr(svc, "ask", lambda prompt, *a, **k: seen.append(prompt) or
                        '{"title":"t","tldr":"x","sections":[{"heading":"h","points":["p"]}]}')
    svc.generate_summary("字" * 60_000 + "结尾", "k", "m")
    assert "结尾" in seen[0]
    with pytest.raises(ValueError, match="内容太长"):
        svc.generate_summary("字" * (MAX_SOURCE_CHARS + 1), "k", "m")
