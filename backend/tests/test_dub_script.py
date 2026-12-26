"""The Chinese script: complete, in order, short enough, and never half English."""
import pytest

from app.services import dub_script as svc


def _sentences(n, seconds=4.0):
    return [{"start": i * seconds, "end": (i + 1) * seconds, "text": f"This is spoken sentence number {i}."} for i in range(n)]


def _replies(monkeypatch, *replies):
    prompts, left = [], list(replies)

    def ask(prompt, key, model, max_tokens):
        prompts.append(prompt)
        return left.pop(0)

    monkeypatch.setattr(svc, "ask", ask)
    return prompts


def _write(sentences):
    return svc.write_script(sentences, "标题", sentences[-1]["end"], "k", "m")


def test_sentences_are_joined_into_lines_with_their_times(monkeypatch):
    prompts = _replies(monkeypatch, "# Antigravity = Antigravity\n0-1|先打开设置。\n2｜再选模型。")
    script = _write(_sentences(3))
    assert [(u["start"], u["end"], u["zh"]) for u in script] == [(0, 8, "先打开设置。"), (8, 12, "再选模型。")]
    assert script[0]["source"].endswith("number 1.") and script[0]["limit"] == 36
    assert "0 [18] This is spoken sentence number 0." in prompts[0] and "标题" in prompts[0]


def test_what_was_left_out_is_asked_for_again(monkeypatch):
    prompts = _replies(monkeypatch, "0|第零句。\n1|This is spoken sentence number 1.\n3|第三句。", "1-2|补上的两句。")
    script = _write(_sentences(4))
    assert [u["zh"] for u in script] == ["第零句。", "补上的两句。", "第三句。"]
    assert "\n1 [" in prompts[1] and "\n3 [" not in prompts[1]
    assert "第零句。" in prompts[1]  # it knows what came before


def test_a_stubborn_gap_is_silent_but_listed(monkeypatch):
    lines = "\n".join(f"{i}|第{i}句。" for i in range(20) if i != 7)
    _replies(monkeypatch, lines, "抱歉")
    script = _write(_sentences(20))
    assert (script[7]["zh"], script[7]["start"]) == ("", 28)
    assert len(script) == 20


def test_too_many_gaps_stop_before_the_voice_is_paid_for(monkeypatch):
    lines = "\n".join(f"{i}|第{i}句。" for i in range(15))
    _replies(monkeypatch, lines, "抱歉")
    with pytest.raises(ValueError, match="没译出来"):
        _write(_sentences(20))


def test_overlapping_and_invented_lines_are_ignored(monkeypatch):
    _replies(monkeypatch, "0-1|甲。\n1-2|重复。\n2|乙。\n9|多余。\n好的，以上是全部。")
    assert [u["zh"] for u in _write(_sentences(3))] == ["甲。", "乙。"]


def test_lines_far_too_long_or_short_are_rewritten_once(monkeypatch):
    long, fits = "这是一句非常非常长的话" * 4, "这一句的长短刚刚好，正好能念完。"
    prompts = _replies(monkeypatch, f"0|{long}\n1|{fits}\n2|短句。\n3|太短了。",
                       "0|压缩以后，这一句就能从容念完了。 ‖ x\n1|不该改这一句，它本来就合适。\n2|把省掉的意思补回来，说得完整一些。\n3|" + long)
    script = _write(_sentences(4))
    assert [u["zh"] for u in script] == ["压缩以后，这一句就能从容念完了。", fits, "把省掉的意思补回来，说得完整一些。", "太短了。"]
    assert "0 [18] " in prompts[1] and "This is spoken sentence number 2." in prompts[1] and fits not in prompts[1]


def test_long_videos_keep_their_terms_across_sections(monkeypatch):
    monkeypatch.setattr(svc, "_SECTION", 3)
    prompts = _replies(monkeypatch, "# agent = 智能体\n0-2|第一段。", "3-5|第二段。")
    assert [u["zh"] for u in _write(_sentences(6))] == ["第一段。", "第二段。"]
    assert "agent = 智能体" in prompts[1] and "第一段。" in prompts[1]


def test_lines_are_not_joined_across_a_pause(monkeypatch):
    """"Click run and wait" … a minute later … "and there it is" must not be one line."""
    sentences = [{"start": 0, "end": 2, "text": "Click run and wait."}, {"start": 62, "end": 64, "text": "And there it is."}]
    prompts = _replies(monkeypatch, "0-1|点运行等一会儿。你看，打开了。", "0|点运行，等一会儿。\n1|你看，打开了。")
    assert [(u["start"], u["zh"]) for u in _write(sentences)] == [(0, "点运行，等一会儿。"), (62, "你看，打开了。")]
    assert "\n\n1 [" in prompts[0] and "0 [11]" in prompts[0]


def test_trouble_with_a_detail_keeps_the_script(monkeypatch):
    replies = iter(["\n".join(f"{i}|第{i}句。" for i in range(20) if i != 7)])

    def ask(*a, **k):
        try:
            return next(replies)
        except StopIteration:
            raise RuntimeError("overloaded") from None

    monkeypatch.setattr(svc, "ask", ask)
    assert [u["zh"] for u in _write(_sentences(20))].count("") == 1


def test_paid_replies_are_kept(monkeypatch):
    saved = {}

    def keep(name, make):
        if name not in saved:
            saved[name] = make()
        return saved[name]

    monkeypatch.setattr(svc, "_SECTION", 3)
    prompts = _replies(monkeypatch, "0-2|第一段。", "3-5|第二段。")
    for _ in range(2):
        assert len(svc.write_script(_sentences(6), "t", 24, "k", "m", keep=keep)) == 2
    assert sum("配音稿里长短不合适" not in prompt for prompt in prompts) == 2


@pytest.mark.parametrize("line", [
    "0-2|中文", "0－2｜中文", "0～2｜中文", "0‑2|中文", "- 0-2|中文", "**0-2**|中文", "| 0-2 | 中文 |",
    "0-2 [40]|中文", "0-2|[40] 中文", "0-2|40|中文", " 0 至 2 | 中文 ",
])
def test_replies_are_read_whatever_the_formatting(line):
    assert svc._match_unit(line) == (0, 2, "中文")


def test_text_with_numbers_survives():
    assert svc._match_unit("3|2026 年有 3 个版本") == (3, 3, "2026 年有 3 个版本")
    assert svc._match_unit("好的，以上是全部") is None


def test_the_last_line_must_end_with_the_video():
    one = [{"start": 56.0, "end": 60.0, "text": "x"}]
    assert svc._limits(one, 58.0) == [9] and svc._limits(one, 120.0) == [21]


def test_spoken_length_counts_what_takes_time():
    assert svc.spoken_length("打开 Antigravity 设置") == pytest.approx(4 + 0.45 * 11)
    for number, reading in {"5000": "五千", "12": "十二", "10000": "一万", "105": "一百零五", "2026": "二千零二十六",
                            "3.1": "三点一", "0": "零", "110": "一百一十", "1,200,000": "一百二十万", "2026年": "二零二六年",
                            "90%": "百分之九十", "350": "三百五十", "28000": "二万八千"}.items():
        assert svc.spoken_length(number) == len(reading), number
    assert svc.spoken_length("好，走。") == pytest.approx(3.6)
    assert svc.spoken_length("3.1 版") == svc.spoken_length("31版") == 4


@pytest.mark.parametrize(("zh", "source", "ok"), [
    ("你好", "Hello there my friend", True), ("Cursor 2.0", "Cursor 2.0", True),
    ("Open the settings panel", "Open the settings panel", False), ("안녕하세요", "안녕", False), ("", "x", False),
])
def test_only_chinese_is_read_out(zh, source, ok):
    assert svc._usable(zh, source) is ok
