"""An even, unhurried voice: no phrase rattled off and then a long silence."""
import numpy as np
import pytest

from app.services import dub_pace as pace, dub_service, dub_voice, toolkit_jobs as jobs, tts
from app.services.dub_script import spoken_length

RATE = tts.PCM_RATE
WORDS = "这是一段讲解软件怎么用的话它一直往下说"


def _tone(seconds):
    return (np.sin(np.arange(int(seconds * RATE)) * 0.2) * 9000).astype(np.int16)


def _quiet(seconds):
    return np.zeros(int(seconds * RATE), np.int16)


def _speech(text, speed, per_char=0.2):
    """What MiniMax gives back: silence around it, a pause at every mark, and short
    texts spoken faster than the speed setting says."""
    if spoken_length(text) < 9:
        speed *= 1.4
    parts = [_quiet(0.3)]
    for char in text:
        parts.append(_quiet(0.16 / speed) if char in "，。" else _tone(per_char / speed))
    return np.concatenate([*parts, _quiet(0.5)])


def _line(size):
    """A text of about that many characters, with a comma every eight."""
    chars = (WORDS * 9)[:size]
    return "，".join(chars[i:i + 8] for i in range(0, size, 8)) + "。"


@pytest.fixture
def narrate(monkeypatch, tmp_path):
    """narrate(units, video_s) with a fake voice; returns what a listener hears as well."""
    calls = []

    class Context:
        job_id, workdir, kept = 1, tmp_path, {}
        def report(self, *a): pass
        def check(self): pass
        def step(self, name, make):
            return self.kept.setdefault(name, None) or self.kept.update({name: make()}) or self.kept[name]

    def fake(text, voice, *a, speed, **k):
        calls.append((text, speed))
        return _speech(text, speed, fake.per_char).tobytes()

    fake.per_char = 0.2
    monkeypatch.setattr("app.services.podcast_service._tts_bytes", fake)
    monkeypatch.setattr(tts, "MIN_INTERVAL", 0)
    for module in (dub_voice, dub_service):
        monkeypatch.setattr(module, "load", lambda clip: np.frombuffer(clip.read_bytes(), np.int16))
    jobs._stop.clear()
    context = Context()

    def go(units, video_s):
        voiced = dub_voice.narrate(context, units, "v", tts.Minimax("k", "g", "m", "b"), video_s)
        track = dub_service.write_voice_track(units, voiced, int(video_s * 1000), tmp_path / "voice.pcm")
        heard = np.fromfile(tmp_path / "voice.pcm", np.int16)
        loud = pace._loud(heard)
        gaps = [(b - a) / 50 for a, b in pace._pauses(loud)]
        return voiced, track, gaps, len(heard) / RATE

    go.calls, go.voice = calls, fake
    return go


def _units(sizes, seconds):
    return [{"start": i * seconds, "end": (i + 1) * seconds, "zh": _line(n)} for i, n in enumerate(sizes)]


def test_a_script_of_the_right_length_is_spoken_calmly(narrate):
    voiced, track, gaps, length = narrate(_units([24, 28, 26, 22, 27, 25, 28, 23], 7), 56)
    speeds = [s for t, s in narrate.calls if s != 1.0]
    assert all(0.85 <= s <= 1.15 for s in speeds)
    assert max(gaps) < 1.0 and track["max_lag_s"] < 1 and track["cut"] == [] and length == 56


def test_a_short_line_gets_longer_pauses_not_a_silence_after_it(narrate):
    """Three seconds of speech for seven seconds of picture, then four of nothing."""
    sizes = [26, 26, 16, 26, 26]
    _, _, gaps, _ = narrate(_units(sizes, 7), 35)
    assert max(gaps) < 2.5  # it was close to four
    assert sum(g > 1.2 for g in gaps) <= 1


def test_a_dense_stretch_is_shared_out_and_never_rushed(narrate):
    voiced, track, _, length = narrate(_units([20, 20, 40, 40, 20, 18, 18, 18], 7), 56)
    assert max(s for _, s in narrate.calls) <= pace.MAX_SPEED
    assert track["max_lag_s"] <= 3 and track["cut"] == []


def test_a_short_sentence_rattled_off_is_spoken_again_slower(narrate):
    units = _units([26, 26, 26, 26], 7)
    units.insert(4, {"start": 28, "end": 30, "zh": "这一句很短。"})
    narrate(units, 30)
    takes = [s for t, s in narrate.calls if t == "这一句很短。"]
    assert len(takes) >= 2 and takes[-1] < takes[0]


def test_a_slow_voice_is_measured_first(narrate):
    narrate.voice.per_char = 0.25
    narrate(_units([26] * 8, 7), 56)
    main = [s for _, s in narrate.calls if s != 1.0]
    assert min(main) > 1.0


def test_a_long_pause_in_the_video_stays_a_pause(narrate):
    units = _units([26, 26], 7) + [{"start": 40, "end": 47, "zh": _line(26)}]
    _, track, gaps, _ = narrate(units, 47)
    assert max(gaps) > 20 and track["placed"][2][0] == pytest.approx(40, abs=0.5)


def test_going_on_after_a_stop_pays_for_nothing_twice(narrate):
    units = _units([24, 28, 40, 22, 9, 25], 7)
    narrate(units, 42)
    paid = len(narrate.calls)
    narrate(units, 42)
    assert len(narrate.calls) == paid
    units[1] = {**units[1], "zh": _line(27)}  # the user changed one line
    narrate(units, 42)
    assert len(narrate.calls) - paid <= 4


def test_trouble_with_a_second_take_keeps_the_first(narrate, monkeypatch):
    units = _units([26, 26, 26, 26], 7)
    units.insert(4, {"start": 28, "end": 30, "zh": "这一句很短。"})
    real, seen = narrate.voice, []

    def flaky(text, *a, speed, **k):
        seen.append(text)
        if seen.count("这一句很短。") > 1 and text == "这一句很短。":
            raise ValueError("MiniMax TTS error 1008: insufficient balance")
        return real(text, *a, speed=speed, **k)

    monkeypatch.setattr("app.services.podcast_service._tts_bytes", flaky)
    voiced, _, _, _ = narrate(units, 30)
    assert all(voiced.clips)


def test_shaping_only_touches_the_pauses():
    pcm = np.concatenate([_quiet(0.4), _tone(1), _quiet(0.6), _tone(1), _quiet(0.2), _tone(1), _quiet(0.7)])
    spoken = pace.measure(pcm, "一，二，三。")
    assert spoken.voiced == pytest.approx(3, abs=0.05) and spoken.seconds == pytest.approx(4, abs=0.1)
    tight, longer = pace.shape(pcm, "一，二，三。", tight=True), pace.shape(pcm, "一，二，三。", extra_s=0.5)
    assert len(tight) / RATE == pytest.approx(spoken.tight, abs=0.05) == pytest.approx(3.7, abs=0.1)
    assert len(longer) / RATE == pytest.approx(spoken.seconds + pace.growth(spoken, 0.5), abs=0.05)
    for shaped in (tight, longer):
        assert pace.measure(shaped, "").voiced == pytest.approx(3, abs=0.05)
    assert pace.growth(spoken, 60) <= 2 * 0.5  # never a yawning hole


def test_a_phrase_is_not_pulled_apart():
    """Only the pause at the comma may grow, not the breath between two words."""
    pcm = np.concatenate([_tone(1), _quiet(0.4), _tone(1), _quiet(0.3), _tone(1)])
    longer = pace.shape(pcm, "先打开设置，再选 Claude 或 ChatGPT。", extra_s=1.0)
    gaps = [(b - a) / 50 for a, b in pace._pauses(pace._loud(longer))]
    assert gaps[0] == pytest.approx(0.9, abs=0.04) and gaps[1] == pytest.approx(0.3, abs=0.04)
    assert pace.stops("版本 3.1，很快。") == 1


def test_a_price_is_not_taken_for_a_hurried_line(narrate, monkeypatch):
    units = _units([26] * 6, 7)
    units[3]["zh"] = "这个套餐的价格从 5000 美元，降到了每年 2000 美元左右。"
    real = narrate.voice
    read = lambda text: text.replace("5000", "五千").replace("2000", "两千").replace(" ", "")
    monkeypatch.setattr("app.services.podcast_service._tts_bytes",
                        lambda text, *a, speed, **k: real(read(text), *a, speed=speed, **k))
    narrate(units, 42)
    assert min(s for t, s in narrate.calls if "五千" in t) > 0.8


@pytest.mark.parametrize("error", ["MiniMax TTS error 2013: invalid params", "no audio data"])
def test_one_line_that_cannot_be_spoken_does_not_end_the_job(narrate, monkeypatch, error):
    real = narrate.voice

    def tts_bytes(text, *a, **k):
        if text == "♪♪♪":
            raise ValueError(error)
        return real(text, *a, **k)

    monkeypatch.setattr("app.services.podcast_service._tts_bytes", tts_bytes)
    monkeypatch.setattr(dub_voice, "reword", lambda text, *ai: text)
    units = _units([26] * 8, 7)
    units[2]["zh"] = "♪♪♪"
    voiced, track, _, _ = narrate(units, 56)
    assert voiced.clips[2] is None and sum(c is not None for c in voiced.clips) == 7


def test_nothing_to_say():
    assert pace.measure(_quiet(1), "").voiced == 0
    assert pace.usual_rate([], []) == 5.0 and pace.catch_up([], [], [], 10).faster == []
