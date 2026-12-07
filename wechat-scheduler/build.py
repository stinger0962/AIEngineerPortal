#!/usr/bin/env python3
"""
Build the 「定时发微信」shortcut suite.

    python3 build.py                     # -> out/*.shortcut (unsigned) + docs/手动搭建指南.md
    python3 build.py --send-template send_action.plist
                                         # use the WeChat send action captured from your
                                         # own device (see extract_action.py)

Then on a Mac: ./sign_on_mac.sh
"""
import argparse
import os
import plistlib

from shortcutkit import (CURRENT_DATE, SHORTCUT_INPUT, Shortcut, V)

DIR = "wechat-scheduler"
QUEUE = f"{DIR}/queue.json"
CONTACTS = f"{DIR}/contacts.json"
EPOCH = "2025-01-01 00:00"       # reference date for timestamps (must be in the past)
STALE = 900                      # 15 min: claimed/sending considered dead
GIVE_UP = 7200                   # 2 h: do not send if slot is older than this
EARLY = 120                      # automation may fire a little before HH:00
ISO = "yyyy-MM-dd'T'HH:mm:ssZZZZZ"
PRETTY = "M月d日 HH:mm:ss"
ACTIVE_RE = "^(pending|claimed)$"


# ------------------------------------------------------------------ macros

def ts_of(sc, date, var):
    """Seconds since EPOCH as a number. |x| via sqrt(x^2) so the sign
    convention of 'Get Time Between Dates' does not matter."""
    ref = sc.date_spec(EPOCH)
    d = sc.time_between(date, ref)
    d = sc.sci(d, "x^2")
    d = sc.sci(d, "√x")
    d = sc.round(d)
    return sc.setvar(var, d)


def now_vars(sc):
    ts_of(sc, CURRENT_DATE, "NOW")
    sc.setvar("NOW_AT", sc.format_date(CURRENT_DATE, ISO))


def read_queue(sc):
    f = sc.get_file(QUEUE)
    d = sc.detect_dict(f)
    sc.setvar("Q", d)
    g = sc.if_(V("Q"), "empty")
    sc.setvar("Q", sc.dictionary([]))
    sc.end_if(g)


def write_queue(sc):
    t = sc.text(V("Q"))
    n = sc.set_name(t, "queue.json")
    sc.save_file(n, QUEUE)


def load_item(sc, key_ref):
    sc.setvar("ITEM", sc.dict_value(V("Q"), key_ref))


def field(sc, name, item="ITEM"):
    return sc.dict_value(V(item), name)


def set_fields(sc, pairs):
    """pairs: list of (key, parts-tuple) applied to ITEM, plus updated_at/ts."""
    pairs = list(pairs) + [("updated_at", (V("NOW_AT"),)), ("updated_ts", (V("NOW"),))]
    for k, parts in pairs:
        sc.setvar("ITEM", sc.set_dict_value(V("ITEM"), k, *parts))


def put_item(sc, key_ref):
    sc.setvar("Q", sc.set_dict_value(V("Q"), (key_ref,), V("ITEM")))


def if_active(sc, item="ITEM"):
    """If ITEM.status is pending or claimed. Returns grouping id."""
    st = field(sc, "status", item)
    m = sc.match(st, ACTIVE_RE)
    return sc.if_(m, "has")


def schedule(sc):
    """Inputs: DT (date picked), WIN (seconds). Outputs SLOT_AT, SLOT_TS,
    SEND_AT, SEND_TS, SEND_DISP. Stops the shortcut if the slot is not in the future."""
    s = sc.format_date(V("DT"), "yyyy-MM-dd HH:00")
    sc.setvar("SLOT", sc.detect_date(s))
    ts_of(sc, V("SLOT"), "SLOT_TS")
    now_vars(sc)
    diff = sc.math(V("SLOT_TS"), "-", V("NOW"))
    g = sc.if_(diff, "<=", 0)
    sc.alert("时间已过", "发送时间会取整到整点（例如 11:40 → 11:00），这个整点已经过去了。请选一个未来的整点；"
             "想马上发请用「定时消息列表」里的「立即发送」。", cancel=False)
    sc.exit()
    sc.end_if(g)
    sc.setvar("R", sc.random(0, V("WIN")))
    sc.setvar("SEND_TS", sc.math(V("SLOT_TS"), "+", V("R")))
    sc.setvar("SEND", sc.adjust_date(V("SLOT"), V("R")))
    sc.setvar("SLOT_AT", sc.format_date(V("SLOT"), ISO))
    sc.setvar("SEND_AT", sc.format_date(V("SEND"), ISO))
    sc.setvar("SEND_DISP", sc.format_date(V("SEND"), PRETTY))


def send_now(sc, key_ref):
    """Mark sending -> send -> mark sent -> notify. Assumes NOW vars are fresh."""
    read_queue(sc)
    load_item(sc, key_ref)
    set_fields(sc, [("status", ("sending",))])
    put_item(sc, key_ref)
    write_queue(sc)
    sc.setvar("TO", field(sc, "to"))
    sc.setvar("MSG", field(sc, "text"))
    sc.setvar("LABEL", field(sc, "label"))
    sc.send_wechat(V("MSG"), V("TO"))
    now_vars(sc)
    read_queue(sc)
    load_item(sc, key_ref)
    set_fields(sc, [("status", ("sent",)), ("sent_at", (V("NOW_AT"),))])
    put_item(sc, key_ref)
    write_queue(sc)
    sc.notify("✅ 已发送", "已发送给 ", V("LABEL"))


# ------------------------------------------------------------------ 1 creator

def build_creator():
    sc = Shortcut("定时发微信", color=4282601983, glyph=59511, share_text=True)
    sc.comment("定时发微信：选收件人和整点，到点由「定时发微信·执行器」在随机窗口内发出。")

    g = sc.if_(SHORTCUT_INPUT, "has")
    sc.setvar("MSG", sc.text(SHORTCUT_INPUT))
    sc.else_(g)
    sc.setvar("MSG", sc.ask("要定时发送的消息", "Text"))
    sc.end_if(g)

    sc.setvar("CONTACTS", sc.detect_dict(sc.get_file(CONTACTS)))
    g = sc.if_(V("CONTACTS"), "empty")
    sc.alert("没有联系人", f"请先在 iCloud 云盘/快捷指令/{CONTACTS} 里填好联系人。", cancel=False)
    sc.exit()
    sc.end_if(g)
    keys = sc.dict_keys(V("CONTACTS"))
    sc.setvar("LABEL", sc.choose_list(keys, "发给谁？"))
    sc.setvar("TO", sc.dict_value(V("CONTACTS"), V("LABEL")))

    sc.setvar("DT", sc.ask("发送时间（取整到整点，例如选 11:40 按 11:00 算）", "Date and Time"))

    g = sc.menu("随机发送窗口", ["5 分钟（默认）", "不随机（整点）", "2 分钟", "10 分钟"])
    sc.case(g, "5 分钟（默认）")
    sc.let_num("WIN", 300)
    sc.case(g, "不随机（整点）")
    sc.let_num("WIN", 0)
    sc.case(g, "2 分钟")
    sc.let_num("WIN", 120)
    sc.case(g, "10 分钟")
    sc.let_num("WIN", 600)
    sc.end_menu(g)

    schedule(sc)

    sc.alert("确认定时发送", "发给：", V("LABEL"), "（微信备注：", V("TO"), "）\n发送时间：",
             V("SEND_DISP"), "\n\n", V("MSG"), cancel=True)

    now_vars(sc)
    rnd = sc.random(1000, 9999)
    sc.setvar("ID", sc.text(V("NOW"), "-", rnd))
    item = sc.dictionary([
        ("id", "text", (V("ID"),)),
        ("to", "text", (V("TO"),)),
        ("label", "text", (V("LABEL"),)),
        ("text", "text", (V("MSG"),)),
        ("slot_at", "text", (V("SLOT_AT"),)),
        ("slot_ts", "number", (V("SLOT_TS"),)),
        ("window_sec", "number", (V("WIN"),)),
        ("send_at", "text", (V("SEND_AT"),)),
        ("send_ts", "number", (V("SEND_TS"),)),
        ("send_disp", "text", (V("SEND_DISP"),)),
        ("status", "text", ("pending",)),
        ("attempts", "number", ("0",)),
        ("run", "text", ("-",)),
        ("created_at", "text", (V("NOW_AT"),)),
        ("updated_at", "text", (V("NOW_AT"),)),
        ("updated_ts", "number", (V("NOW"),)),
        ("error", "text", ("-",)),
    ])
    sc.setvar("ITEM", item)
    read_queue(sc)
    put_item(sc, V("ID"))
    write_queue(sc)
    sc.notify("⏰ 已排定", V("SEND_DISP"), " 发给 ", V("LABEL"))
    return sc


# ------------------------------------------------------------------ 2 list

def build_list():
    sc = Shortcut("定时消息列表", color=4271458815, glyph=59446)
    read_queue(sc)
    sc.let_num("N", 0)
    sc.setvar("MAP", sc.dictionary([]))
    g, item = sc.repeat_each(sc.dict_keys(V("Q")))
    sc.setvar("K", item)
    load_item(sc, V("K"))
    ga = if_active(sc)
    sc.setvar("N", sc.math(V("N"), "+", 1))
    one_line = sc.replace(field(sc, "text"), r"\s+", " ")
    preview = sc.first_item(sc.match(one_line, "^.{1,30}"))
    line = sc.text(V("N"), "）", field(sc, "send_disp"), " → ", field(sc, "label"), "｜", preview)
    sc.append_var("LINES", line)
    sc.setvar("MAP", sc.set_dict_value(V("MAP"), (V("N"),), V("K")))
    sc.end_if(ga)
    sc.end_repeat(g)

    g = sc.if_(V("N"), "<", 1)
    sc.alert("定时消息", "没有待发送的消息。", cancel=False)
    sc.exit()
    sc.end_if(g)

    pick = sc.choose_list(V("LINES"), "待发送的定时消息")
    idx = sc.first_item(sc.match(pick, r"^\d+"))
    sc.setvar("K", sc.dict_value(V("MAP"), idx))
    load_item(sc, V("K"))
    sc.setvar("LABEL", field(sc, "label"))

    g = sc.menu("要做什么？", ["立即发送", "改时间", "编辑正文", "取消这条"])

    sc.case(g, "立即发送")
    sc.alert("立即发送", "现在就发给 ", V("LABEL"), "？", cancel=True)
    now_vars(sc)
    read_queue(sc)
    load_item(sc, V("K"))
    ga = if_active(sc)
    send_now(sc, V("K"))
    sc.else_(ga)
    sc.alert("无法发送", "这条消息已经不是待发送状态（可能刚被执行器发出或已取消）。", cancel=False)
    sc.end_if(ga)

    sc.case(g, "改时间")
    sc.setvar("DT", sc.ask("新的发送时间（取整到整点）", "Date and Time"))
    sc.setvar("WIN", field(sc, "window_sec"))
    schedule(sc)
    read_queue(sc)
    load_item(sc, V("K"))
    ga = if_active(sc)
    set_fields(sc, [("status", ("pending",)), ("run", ("-",)),
                    ("slot_at", (V("SLOT_AT"),)), ("slot_ts", (V("SLOT_TS"),)),
                    ("send_at", (V("SEND_AT"),)), ("send_ts", (V("SEND_TS"),)),
                    ("send_disp", (V("SEND_DISP"),))])
    put_item(sc, V("K"))
    write_queue(sc)
    sc.notify("⏰ 已改时间", V("SEND_DISP"), " 发给 ", V("LABEL"))
    sc.else_(ga)
    sc.alert("无法修改", "这条消息已经不是待发送状态。", cancel=False)
    sc.end_if(ga)

    sc.case(g, "编辑正文")
    sc.setvar("NEWTEXT", sc.ask("编辑消息", "Text", field(sc, "text")))
    now_vars(sc)
    read_queue(sc)
    load_item(sc, V("K"))
    ga = if_active(sc)
    set_fields(sc, [("text", (V("NEWTEXT"),))])
    put_item(sc, V("K"))
    write_queue(sc)
    sc.notify("✏️ 已更新正文", "发给 ", V("LABEL"))
    sc.else_(ga)
    sc.alert("无法编辑", "这条消息已经不是待发送状态。", cancel=False)
    sc.end_if(ga)

    sc.case(g, "取消这条")
    sc.alert("取消定时消息", "确定取消发给 ", V("LABEL"), " 的这条消息？", cancel=True)
    now_vars(sc)
    read_queue(sc)
    load_item(sc, V("K"))
    ga = if_active(sc)
    set_fields(sc, [("status", ("cancelled",))])
    put_item(sc, V("K"))
    write_queue(sc)
    sc.notify("🗑 已取消", "发给 ", V("LABEL"), " 的定时消息")
    sc.end_if(ga)

    sc.end_menu(g)
    return sc


# ------------------------------------------------------------------ 3 executor

def build_executor():
    sc = Shortcut("定时发微信·执行器", color=4292093695, glyph=59765)
    sc.comment("由每天 24 个整点自动化触发。不要手动改名，自动化按名字调用。")
    now_vars(sc)
    sc.setvar("RUN", sc.text("run-", V("NOW")))
    sc.let_num("CNT", 0)
    read_queue(sc)

    # ---- pass 1: recovery + claim
    g, item = sc.repeat_each(sc.dict_keys(V("Q")))
    sc.setvar("K", item)
    load_item(sc, V("K"))
    sc.setvar("ST", field(sc, "status"))
    sc.setvar("LABEL", field(sc, "label"))
    sc.setvar("AGE", sc.math(V("NOW"), "-", field(sc, "updated_ts")))

    g1 = sc.if_(V("ST"), "==", "claimed")
    g2 = sc.if_(V("AGE"), ">", STALE)
    sc.comment("在等待阶段被系统杀掉，还没发出：改回 pending，可以安全重试")
    set_fields(sc, [("status", ("pending",)), ("run", ("-",))])
    sc.setvar("ST", sc.text("pending"))
    sc.end_if(g2)
    sc.end_if(g1)

    g1 = sc.if_(V("ST"), "==", "sending")
    g2 = sc.if_(V("AGE"), ">", STALE)
    sc.comment("不知道发没发出：不自动重发")
    set_fields(sc, [("status", ("failed",)), ("error", ("发送中断，状态未知",))])
    sc.notify("⚠️ 状态未知", "给 ", V("LABEL"), " 的消息状态未知，请到微信确认")
    sc.end_if(g2)
    sc.end_if(g1)

    g1 = sc.if_(V("ST"), "==", "pending")
    sc.setvar("LATE", sc.math(V("NOW"), "-", field(sc, "slot_ts")))
    g2 = sc.if_(V("LATE"), ">", GIVE_UP)
    set_fields(sc, [("status", ("failed",)), ("error", ("错过发送时间超过 2 小时，未补发",))])
    sc.notify("⏰ 未发送", "给 ", V("LABEL"), " 的消息错过发送时间超过 2 小时，已放弃")
    sc.else_(g2)
    g3 = sc.if_(V("LATE"), ">=", -EARLY)
    att = sc.math(field(sc, "attempts"), "+", 1)
    sc.setvar("ATT", att)
    set_fields(sc, [("status", ("claimed",)), ("run", (V("RUN"),)), ("attempts", (V("ATT"),))])
    sc.setvar("CNT", sc.math(V("CNT"), "+", 1))
    sc.end_if(g3)
    sc.end_if(g2)
    sc.end_if(g1)

    put_item(sc, V("K"))
    sc.end_repeat(g)
    write_queue(sc)

    g = sc.if_(V("CNT"), "<", 1)
    sc.exit()
    sc.end_if(g)

    # ---- pass 2: send claimed items in send_ts order
    gr, _ = sc.repeat_count(V("CNT"))
    read_queue(sc)
    sc.let_text("BEST", "none")
    sc.let_num("BEST_TS", 999999999999)
    g, item = sc.repeat_each(sc.dict_keys(V("Q")))
    sc.setvar("K2", item)
    load_item(sc, V("K2"))
    g1 = sc.if_(field(sc, "status"), "==", "claimed")
    g2 = sc.if_(field(sc, "run"), "==", V("RUN"))
    sc.setvar("TS", field(sc, "send_ts"))
    d = sc.math(V("TS"), "-", V("BEST_TS"))
    g3 = sc.if_(d, "<", 0)
    sc.setvar("BEST", V("K2"))
    sc.setvar("BEST_TS", V("TS"))
    sc.end_if(g3)
    sc.end_if(g2)
    sc.end_if(g1)
    sc.end_repeat(g)

    g1 = sc.if_(V("BEST"), "!=", "none")
    now_vars(sc)
    sc.setvar("W", sc.math(V("BEST_TS"), "-", V("NOW")))
    g2 = sc.if_(V("W"), ">", 0)
    sc.delay(V("W"))
    sc.end_if(g2)
    now_vars(sc)
    read_queue(sc)
    load_item(sc, V("BEST"))
    g2 = sc.if_(field(sc, "status"), "==", "claimed")
    g3 = sc.if_(field(sc, "run"), "==", V("RUN"))
    send_now(sc, V("BEST"))
    sc.end_if(g3)
    sc.end_if(g2)
    sc.end_if(g1)
    sc.end_repeat(gr, "count")
    return sc


# ------------------------------------------------------------------ 0 probe

def build_probe():
    sc = Shortcut("定时发微信·可行性测试", color=4294246399, glyph=59511)
    sc.comment("Phase 0：验证 ①变量收件人发微信 ②后台等待 ③嵌套 JSON 读写 ④日期差的符号。结果写到 wechat-scheduler/probe-result.txt")
    sc.setvar("START", sc.format_date(CURRENT_DATE, ISO))
    # ④ sign of time between
    ref = sc.date_spec(EPOCH)
    sc.setvar("RAW", sc.time_between(CURRENT_DATE, ref))
    # ③ nested dict round trip
    inner = sc.dictionary([("status", "text", ("pending",)), ("n", "number", ("42",))])
    sc.setvar("ITEM", inner)
    sc.setvar("Q", sc.dictionary([]))
    sc.setvar("Q", sc.set_dict_value(V("Q"), "abc-1", V("ITEM")))
    t = sc.set_name(sc.text(V("Q")), "probe.json")
    sc.save_file(t, f"{DIR}/probe.json")
    back = sc.detect_dict(sc.get_file(f"{DIR}/probe.json"))
    sc.setvar("NESTED", sc.dict_value(back, "abc-1"))
    sc.setvar("NESTED_ST", sc.dict_value(V("NESTED"), "status"))
    sc.setvar("JSON", sc.text(V("Q")))
    # ② wait
    sc.setvar("WAIT", sc.number(300))
    sc.delay(V("WAIT"))
    sc.setvar("AFTER", sc.format_date(CURRENT_DATE, ISO))
    # ① send with variable recipient
    sc.let_text("TO", "文件传输助手")
    sc.setvar("MSG", sc.text("[定时发微信 测试] 开始 ", V("START"), "，等待后 ", V("AFTER")))
    sc.send_wechat(V("MSG"), V("TO"))
    rep = sc.text("start=", V("START"), "\nafter_wait=", V("AFTER"),
                  "\nraw_time_between=", V("RAW"),
                  "\nnested_status=", V("NESTED_ST"), "  (应为 pending)",
                  "\njson=", V("JSON"), "\nsent=ok\n")
    sc.save_file(sc.set_name(rep, "probe-result.txt"), f"{DIR}/probe-result.txt")
    sc.notify("定时发微信·可行性测试", "完成，结果见 wechat-scheduler/probe-result.txt")
    return sc


def validate(sc):
    """Structural checks: outputs referenced only after they exist, control flow
    balanced, variables set before use (except magic ones)."""
    seen, setvars, stack = set(), {"Repeat Item", "Repeat Item 2"}, []

    def walk(o):
        if isinstance(o, dict):
            if o.get("Type") == "ActionOutput":
                assert o["OutputUUID"] in seen, f"{sc.name}: output used before defined"
            if o.get("Type") == "Variable" and "VariableName" in o:
                assert o["VariableName"] in setvars, f"{sc.name}: variable {o['VariableName']} used before set"
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for a in sc.actions:
        p = a["WFWorkflowActionParameters"]
        walk(p)
        mode = p.get("WFControlFlowMode")
        if mode == 0:
            stack.append((p["GroupingIdentifier"], a["WFWorkflowActionIdentifier"]))
        elif mode in (1, 2):
            assert stack[-1] == (p["GroupingIdentifier"], a["WFWorkflowActionIdentifier"]), sc.name
            if mode == 2:
                stack.pop()
        if "UUID" in p and mode is None:
            seen.add(p["UUID"])
        if a["WFWorkflowActionIdentifier"] in ("is.workflow.actions.setvariable",
                                               "is.workflow.actions.appendvariable"):
            setvars.add(p["WFVariableName"])
    assert not stack, sc.name
    data = plistlib.dumps(sc.plist(), fmt=plistlib.FMT_BINARY)
    assert plistlib.loads(data)["WFWorkflowActions"] == sc.actions


ALL = [build_creator, build_list, build_executor, build_probe]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--send-template", help="plist with a WFWorkflowAction dict captured from your device")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__) or ".", "out"))
    a = ap.parse_args()
    if a.send_template:
        with open(a.send_template, "rb") as f:
            Shortcut.send_template = plistlib.load(f)
    os.makedirs(a.out, exist_ok=True)
    guide = ["# 手动搭建指南（Phase 1B）", "",
             "由 build.py 自动生成，和 .shortcut 文件是同一份定义，一步对一步。",
             "变量名（MSG、Q、ITEM…）要完全照抄；「词典值·第19步」指第 19 步那个动作的结果"
             "（在 iPhone 上点参数 → 选择魔法变量 → 点那个动作下面的输出）。缩进表示在 如果/重复/菜单 里面。", ""]
    for fn in ALL:
        sc = fn()
        validate(sc)
        path = os.path.join(a.out, f"{sc.name}.shortcut")
        sc.write(path)
        print(f"wrote {path}  ({len(sc.actions)} actions)")
        guide.append(sc.guide_md())
    gpath = os.path.join(os.path.dirname(a.out), "docs", "手动搭建指南.md")
    os.makedirs(os.path.dirname(gpath), exist_ok=True)
    with open(gpath, "w") as f:
        f.write("\n".join(guide))
    print(f"wrote {gpath}")


if __name__ == "__main__":
    main()
