"""Unit tests for podcast_service helpers (no network calls)."""
import pytest


def _script_replies(monkeypatch, *replies):
    import app.services.podcast_service as svc

    prompts = []
    left = list(replies)

    def ask(prompt, key, model, max_tokens):
        prompts.append(prompt)
        return left.pop(0)

    monkeypatch.setattr(svc, "ask", ask)
    return prompts


LONG_SOURCE = "word " * 3000


def test_script_prompt_asks_for_one_length_in_characters(monkeypatch):
    from app.services.podcast_service import generate_script

    prompts = _script_replies(monkeypatch, "字" * 1500)
    assert generate_script(LONG_SOURCE, 5, "single", "k", "m") == "字" * 1500
    assert "1440-1655 个汉字" in prompts[0] and "%" not in prompts[0]
    assert "word word" in prompts[0]


def test_script_that_comes_back_short_is_expanded_once(monkeypatch):
    """Every live episode was far shorter than chosen; a short draft is sent back."""
    from app.services.podcast_service import generate_script

    prompts = _script_replies(monkeypatch, "短" * 400, "长" * 1400)
    assert generate_script(LONG_SOURCE, 5, "single", "k", "m") == "长" * 1400
    assert "只有 400 个字" in prompts[1] and "短短" in prompts[1]


def test_script_target_never_exceeds_a_short_source():
    from app.services.podcast_service import target_chars

    assert target_chars("word " * 200, 10) == 272          # 200 English words hold ~340 characters
    assert target_chars("字" * 10000, 10) == 2880
    assert target_chars(" ".join(["这是一行字幕文字"] * 312), 5) == 1440  # Chinese captions joined with spaces


def test_parse_dialogue_accepts_every_label_style():
    from app.services.podcast_service import parse_dialogue

    script = ("主持人A: 你好，欢迎收听。\n\n主持人B：谢谢。\n**主持人A：** 今天聊AI。\n"
              "**主持人B**：好。\n而且很有意思。\n---\nA: 对的。")
    assert parse_dialogue(script) == [
        ("A", "你好，欢迎收听。"), ("B", "谢谢。"), ("A", "今天聊AI。"), ("B", "好。而且很有意思。"), ("A", "对的。"),
    ]


def test_split_narration_keeps_every_character():
    from app.services.podcast_service import split_narration

    script = "第一段。" * 120 + "\n\n" + "没有句号的结尾"
    pieces = split_narration(script)
    assert "".join(pieces) == script.replace("\n", "")
    assert all(len(p) <= 304 for p in pieces)


def test_get_chinese_title_uses_translation_prompt_when_title_provided():
    """When english_title is provided, get_chinese_title builds a translation prompt."""
    from unittest.mock import patch, MagicMock
    from app.services.podcast_service import get_chinese_title

    mock_message = MagicMock()
    mock_message.content = [MagicMock(text="  测试视频标题  ")]

    mock_client = MagicMock()
    mock_client.messages.create.return_value = mock_message

    with patch("anthropic.Anthropic", return_value=mock_client):
        result = get_chinese_title("Test Title", "some transcript", "fake_key", "fake_model")

    assert result == "测试视频标题"
    call_args = mock_client.messages.create.call_args
    prompt = call_args.kwargs["messages"][0]["content"]
    assert "翻译" in prompt
    assert "Test Title" in prompt


def test_get_chinese_title_uses_inference_prompt_when_no_title():
    """When english_title is empty, get_chinese_title infers title from transcript."""
    from unittest.mock import patch, MagicMock
    from app.services.podcast_service import get_chinese_title

    mock_message = MagicMock()
    mock_message.content = [MagicMock(text="推断出的标题")]

    mock_client = MagicMock()
    mock_client.messages.create.return_value = mock_message

    with patch("anthropic.Anthropic", return_value=mock_client):
        result = get_chinese_title("", "This is the transcript content...", "fake_key", "fake_model")

    assert result == "推断出的标题"
    call_args = mock_client.messages.create.call_args
    prompt = call_args.kwargs["messages"][0]["content"]
    assert "讲稿" in prompt
    assert "This is the transcript content..." in prompt


def test_tts_bytes_decodes_minimax_hex_audio():
    """_tts_bytes posts to MiniMax and decodes the hex audio field to raw bytes."""
    from unittest.mock import patch, MagicMock
    from app.services.podcast_service import _tts_bytes

    raw = b"\x49\x44\x33fakemp3"  # arbitrary bytes
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "data": {"audio": raw.hex()},
        "base_resp": {"status_code": 0, "status_msg": "success"},
    }

    with patch("httpx.post", return_value=mock_resp) as mock_post:
        out = _tts_bytes("你好", "Chinese (Mandarin)_Radio_Host", "key", "gid")

    assert out == raw
    # Verify the request shape: GroupId in URL, voice_id + mp3 format in body
    call = mock_post.call_args
    assert "GroupId=gid" in call.args[0]
    assert call.kwargs["json"]["voice_setting"]["voice_id"] == "Chinese (Mandarin)_Radio_Host"
    assert call.kwargs["json"]["audio_setting"]["format"] == "mp3"


def test_pick_dialogue_voice_respects_gender():
    from app.services.podcast_service import pick_dialogue_voice, DIALOGUE_CATALOG
    female_ids = {v["voice_id"] for v in DIALOGUE_CATALOG if v["gender"] == "female"}
    male_ids = {v["voice_id"] for v in DIALOGUE_CATALOG if v["gender"] == "male"}
    # Many draws should always stay within the requested gender pool
    for _ in range(50):
        assert pick_dialogue_voice("female") in female_ids
        assert pick_dialogue_voice("male") in male_ids


def test_pick_random_narration_in_pool():
    from app.services.podcast_service import pick_random_narration, _NARRATION_VOICE_IDS
    for _ in range(50):
        assert pick_random_narration() in _NARRATION_VOICE_IDS


def test_resolve_voice_random_and_explicit():
    from app.services.podcast_service import resolve_voice, _NARRATION_VOICE_IDS
    # "random" / None / "" -> a valid narration voice
    assert resolve_voice("random") in _NARRATION_VOICE_IDS
    assert resolve_voice(None) in _NARRATION_VOICE_IDS
    assert resolve_voice("") in _NARRATION_VOICE_IDS
    # explicit valid voice is preserved
    a_valid = next(iter(_NARRATION_VOICE_IDS))
    assert resolve_voice(a_valid) == a_valid
    # unknown voice falls back to a valid one (never passes garbage to the API)
    assert resolve_voice("Nonexistent_Voice_XYZ") in _NARRATION_VOICE_IDS


def test_narration_and_dialogue_pools_are_distinct_concepts():
    """Dialogue female/male pools must each be non-empty so casting never fails."""
    from app.services.podcast_service import DIALOGUE_CATALOG
    females = [v for v in DIALOGUE_CATALOG if v["gender"] == "female"]
    males = [v for v in DIALOGUE_CATALOG if v["gender"] == "male"]
    assert len(females) >= 1
    assert len(males) >= 1


def test_tts_bytes_raises_on_minimax_error_status():
    """A non-zero MiniMax status_code surfaces as a ValueError, not silent garbage."""
    from unittest.mock import patch, MagicMock
    from app.services.podcast_service import _tts_bytes

    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "data": None,
        "base_resp": {"status_code": 1004, "status_msg": "invalid voice_id"},
    }

    with patch("httpx.post", return_value=mock_resp):
        with pytest.raises(ValueError, match="1004"):
            _tts_bytes("你好", "bad_voice", "key", "gid")
