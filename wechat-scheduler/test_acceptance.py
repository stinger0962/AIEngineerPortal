"""
Acceptance cases from the plan, run against the generated shortcuts in the
simulator.  python3 -m unittest -v test_acceptance
"""
import json
import unittest
from datetime import datetime, timedelta

import build
from sim import TZ, Device, Killed, run

CREATOR, LISTER, EXECUTOR = build.build_creator(), build.build_list(), build.build_executor()
CONTACTS = {"文件传输助手": "文件传输助手", "王总": "王总-公司", "不存在": "查无此人"}


def t(h, m=0, s=0, day=8):
    return datetime(2026, 12, day, h, m, s, tzinfo=TZ)


def new_device(now=t(10, 58), seed=1):
    d = Device(now, wechat_names=("文件传输助手", "王总-公司"), seed=seed)
    d.files[build.CONTACTS] = json.dumps(CONTACTS, ensure_ascii=False)
    d.files[build.QUEUE] = "{}"
    return d


def create(dev, text, label, when, window="5 分钟（默认）", via_share=True):
    answers = [] if via_share else [text]
    answers += [label, when, window, True]
    before = set(queue(dev))
    assert run(dev, CREATOR, text if via_share else None, answers) == "ok"
    (new,) = set(queue(dev)) - before
    return queue(dev)[new]


def queue(dev):
    return json.loads(dev.files[build.QUEUE])


def hourly(dev, hour, day=8, second=1):
    """The HH:00 automation fires."""
    dev.now = t(hour, 0, second, day)
    return run(dev, EXECUTOR)


def list_action(dev, item, action, *extra):
    """Run the list shortcut, pick the line for `item`, choose `action`."""
    def chooser(kind):
        _, _, items = kind
        return next(i for i in items if item["label"] in i and item["send_disp"] in i)
    return run(dev, LISTER, None, [chooser, action, *extra])


class Acceptance(unittest.TestCase):
    def test_1_basic_send_in_window(self):
        dev = new_device()
        it = create(dev, "你好，测试", "文件传输助手", t(11, 40))
        self.assertEqual(it["slot_at"], "2026-12-08T11:00:00+08:00")
        self.assertEqual(it["status"], "pending")
        self.assertEqual(hourly(dev, 11), "ok")
        self.assertEqual(len(dev.sent), 1)
        when, to, text = dev.sent[0]
        self.assertEqual((to, text), ("文件传输助手", "你好，测试"))
        self.assertTrue(t(11) <= when <= t(11, 5, 5), when)
        q = queue(dev)[it["id"]]
        self.assertEqual(q["status"], "sent")
        self.assertIn(("✅ 已发送", "已发送给 文件传输助手"), [n[1:] for n in dev.notifications])
        # send_at was decided at creation time and honoured
        self.assertEqual(when.replace(microsecond=0), datetime.fromisoformat(it["send_at"]))
        # next hour: nothing more
        hourly(dev, 12)
        self.assertEqual(len(dev.sent), 1)

    def test_1b_creation_via_ask_and_past_slot_rejected(self):
        dev = new_device(now=t(11, 20))
        it = create(dev, "手动输入", "王总", t(12, 0), via_share=False)
        self.assertEqual(it["to"], "王总-公司")
        before = queue(dev)
        # 11:30 is rounded to 11:00 which is in the past -> alert + stop
        self.assertEqual(run(dev, CREATOR, "x", ["王总", t(11, 30), "5 分钟（默认）"]), "ok")
        self.assertEqual(queue(dev), before)

    def test_1c_window_zero_sends_on_the_hour(self):
        dev = new_device()
        create(dev, "整点", "王总", t(11), window="不随机（整点）")
        hourly(dev, 11, second=0)
        self.assertEqual(dev.sent[0][0], t(11))

    def test_2_cancel(self):
        dev = new_device()
        it = create(dev, "取消我", "王总", t(11))
        self.assertEqual(list_action(dev, it, "取消这条", True), "ok")
        self.assertEqual(queue(dev)[it["id"]]["status"], "cancelled")
        hourly(dev, 11)
        self.assertEqual(dev.sent, [])

    def test_2b_cancel_while_executor_waits(self):
        dev = new_device()
        it = create(dev, "等待中取消", "王总", t(11))
        it = queue(dev)[it["id"]]

        def on_delay(d, secs):
            d.on_delay = None
            self.assertEqual(list_action(d, it, "取消这条", True), "ok")
        dev.on_delay = on_delay
        hourly(dev, 11, second=0)
        self.assertEqual(dev.sent, [])
        self.assertEqual(queue(dev)[it["id"]]["status"], "cancelled")

    def test_2c_edit_text_while_waiting_uses_new_text(self):
        dev = new_device()
        it = create(dev, "旧正文", "王总", t(11))

        def on_delay(d, secs):
            d.on_delay = None
            self.assertEqual(list_action(d, it, "编辑正文", "新正文"), "ok")
        dev.on_delay = on_delay
        hourly(dev, 11, second=0)
        self.assertEqual([s[2] for s in dev.sent], ["新正文"])

    def test_3_reschedule(self):
        dev = new_device()
        it = create(dev, "改时间", "王总", t(11))
        self.assertEqual(list_action(dev, it, "改时间", t(13, 10)), "ok")
        new = queue(dev)[it["id"]]
        self.assertEqual(new["slot_at"], "2026-12-08T13:00:00+08:00")
        hourly(dev, 11)
        hourly(dev, 12)
        self.assertEqual(dev.sent, [])
        hourly(dev, 13)
        self.assertEqual(len(dev.sent), 1)
        self.assertTrue(t(13) <= dev.sent[0][0] <= t(13, 5, 5))

    def test_3b_send_now(self):
        dev = new_device()
        it = create(dev, "马上发", "王总", t(15))
        self.assertEqual(list_action(dev, it, "立即发送", True), "ok")
        self.assertEqual(len(dev.sent), 1)
        hourly(dev, 15)
        self.assertEqual(len(dev.sent), 1)

    def test_4_two_in_same_slot(self):
        dev = new_device(seed=7)
        a = create(dev, "第一条", "王总", t(11))
        b = create(dev, "第二条", "文件传输助手", t(11))
        self.assertNotEqual(a["send_ts"], b["send_ts"])
        hourly(dev, 11, second=0)
        self.assertEqual(sorted(s[2] for s in dev.sent), ["第一条", "第二条"])
        # each at its own random time (no waiting past the window)
        for (when, _, text) in dev.sent:
            it = a if text == "第一条" else b
            want = datetime.fromisoformat(it["send_at"])
            self.assertLessEqual(abs((when - want).total_seconds()), 3, (when, want))
        times = [s[0] for s in dev.sent]
        self.assertEqual(times, sorted(times))

    def test_5_killed_during_wait_retried_once(self):
        dev = new_device()
        it = create(dev, "被杀", "王总", t(11))

        def on_delay(d, secs):
            d.on_delay = None
            raise Killed()
        dev.on_delay = on_delay
        self.assertEqual(hourly(dev, 11, second=0), "killed")
        self.assertEqual(queue(dev)[it["id"]]["status"], "claimed")
        self.assertEqual(dev.sent, [])
        hourly(dev, 12)
        self.assertEqual(len(dev.sent), 1)
        hourly(dev, 13)
        self.assertEqual(len(dev.sent), 1)
        self.assertEqual(queue(dev)[it["id"]]["attempts"], "2")

    def test_5b_killed_after_send_not_resent(self):
        dev = new_device()
        it = create(dev, "发出后被杀", "王总", t(11))
        dev.kill_after_send = True
        self.assertEqual(hourly(dev, 11), "killed")
        self.assertEqual(queue(dev)[it["id"]]["status"], "sending")
        hourly(dev, 12)
        self.assertEqual(len(dev.sent), 1)
        self.assertEqual(queue(dev)[it["id"]]["status"], "failed")
        self.assertTrue(any("状态未知" in n[1] for n in dev.notifications))

    def test_6_phone_off_catch_up_within_2h(self):
        dev = new_device()
        it = create(dev, "补发", "王总", t(11))
        hourly(dev, 12)  # 11:00 run missed
        self.assertEqual(len(dev.sent), 1)
        self.assertEqual(queue(dev)[it["id"]]["status"], "sent")

    def test_6b_phone_off_more_than_2h(self):
        dev = new_device()
        it = create(dev, "太晚了", "王总", t(11))
        hourly(dev, 14)
        self.assertEqual(dev.sent, [])
        self.assertEqual(queue(dev)[it["id"]]["status"], "failed")
        self.assertTrue(any("未发送" in n[1] for n in dev.notifications))

    def test_6c_automation_fires_slightly_early(self):
        dev = new_device()
        create(dev, "提前触发", "王总", t(11))
        dev.now = t(10, 59, 30)
        run(dev, EXECUTOR)
        self.assertEqual(len(dev.sent), 1)
        self.assertGreaterEqual(dev.sent[0][0], t(11))

    def test_7_unknown_recipient(self):
        dev = new_device()
        it = create(dev, "发给不存在的人", "不存在", t(11))
        ok = create(dev, "同一时段的另一条", "王总", t(11))
        self.assertIn(hourly(dev, 11, second=0), ("error", "ok"))
        self.assertTrue(all(s[1] != "查无此人" for s in dev.sent))
        hourly(dev, 12)
        hourly(dev, 13)
        q = queue(dev)
        self.assertEqual(q[it["id"]]["status"], "failed")
        self.assertEqual(q[ok["id"]]["status"], "sent")
        self.assertEqual([s[2] for s in dev.sent], ["同一时段的另一条"])
        self.assertTrue(any("状态未知" in n[1] or "给 不存在" in n[2] for n in dev.notifications))


if __name__ == "__main__":
    unittest.main()
