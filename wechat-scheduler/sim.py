"""
A small interpreter for the generated shortcut plists, used to test the
logic (state machine, recovery rules, concurrency with the list shortcut)
off-device. It implements only the actions build.py emits, with behaviour
modelled on iOS Shortcuts. It cannot prove the plist imports on iOS: that
is what the Phase 0 probe on a real phone is for.
"""
import json
import math
import random
import re
from datetime import datetime, timedelta, timezone

TZ = timezone(timedelta(hours=8))
OBJ = "￼"


class Stop(Exception):
    """Exit action / cancelled alert: shortcut ends normally."""


class ActionError(Exception):
    """An action failed: Shortcuts aborts the whole run."""


class Killed(Exception):
    """iOS killed the shortcut (e.g. during a background wait)."""


class File:
    def __init__(self, name, content):
        self.name, self.content = name, content


def fmt_num(x):
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)


def to_text(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, (int, float)):
        return fmt_num(v)
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, File):
        return v.content
    if isinstance(v, datetime):
        return v.strftime("%Y年%m月%d日 %H:%M")
    return str(v)


def to_num(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v
    s = to_text(v).strip()
    try:
        f = float(s)
    except ValueError:
        raise ActionError(f"not a number: {s!r}")
    return int(f) if f.is_integer() else f


def has_value(v):
    if v is None:
        return False
    if isinstance(v, (str, list, dict)):
        return len(v) > 0
    return True


def icu_format(d, fmt):
    out, i = "", 0
    while i < len(fmt):
        if fmt[i] == "'":
            j = fmt.index("'", i + 1)
            out += fmt[i + 1:j]
            i = j + 1
            continue
        m = re.match(r"(y+|M+|d+|H+|m+|s+|Z+)", fmt[i:])
        if not m:
            out += fmt[i]
            i += 1
            continue
        t = m.group(1)
        i += len(t)
        c = t[0]
        if c == "y":
            out += f"{d.year:04d}"
        elif c == "M":
            out += f"{d.month:02d}" if len(t) == 2 else str(d.month)
        elif c == "d":
            out += f"{d.day:02d}" if len(t) == 2 else str(d.day)
        elif c == "H":
            out += f"{d.hour:02d}"
        elif c == "m":
            out += f"{d.minute:02d}"
        elif c == "s":
            out += f"{d.second:02d}"
        elif c == "Z":
            off = d.utcoffset()
            mins = int(off.total_seconds() // 60)
            sign = "+" if mins >= 0 else "-"
            out += f"{sign}{abs(mins) // 60:02d}:{abs(mins) % 60:02d}"
    return out


class Device:
    """Shared phone state across shortcut runs."""

    def __init__(self, now, wechat_names=("文件传输助手",), seed=1):
        self.now = now
        self.files = {}
        self.wechat_names = set(wechat_names)
        self.sent = []          # (time, to, text)
        self.notifications = []  # (time, title, body)
        self.rng = random.Random(seed)
        self.on_delay = None    # callback(device, seconds) -> may raise Killed
        self.kill_after_send = False

    def file_json(self, path):
        return json.loads(self.files[path]) if path in self.files else None


class Run:
    def __init__(self, device, plist, input_=None, answers=()):
        self.dev = device
        self.actions = plist["WFWorkflowActions"]
        self.input = input_
        self.answers = list(answers)
        self.vars = {}
        self.outs = {}

    # ---- value resolution
    def resolve_token(self, t):
        typ = t["Type"]
        if typ == "Variable":
            v = self.vars.get(t["VariableName"])
        elif typ == "ActionOutput":
            v = self.outs.get(t["OutputUUID"])
        elif typ == "ExtensionInput":
            v = self.input
        elif typ == "CurrentDate":
            v = self.dev.now
        else:
            raise NotImplementedError(typ)
        for ag in t.get("Aggrandizements", []):
            cls = ag.get("CoercionItemClass")
            if cls == "WFNumberContentItem":
                v = to_num(v) if has_value(v) else None
            elif cls == "WFStringContentItem":
                v = to_text(v)
        return v

    def val(self, p):
        if isinstance(p, dict) and "WFSerializationType" in p:
            st = p["WFSerializationType"]
            if st == "WFTextTokenAttachment":
                return self.resolve_token(p["Value"])
            if st == "WFTextTokenString":
                s = p["Value"]["string"]
                att = p["Value"]["attachmentsByRange"]
                if s == OBJ and len(att) == 1:
                    return self.resolve_token(next(iter(att.values())))
                # replace in utf-16 positions
                u = s.encode("utf-16-le")
                pieces, last = [], 0
                for rng in sorted(att, key=lambda r: int(r[1:].split(",")[0])):
                    pos = int(rng[1:].split(",")[0])
                    pieces.append(u[last * 2:pos * 2].decode("utf-16-le"))
                    pieces.append(to_text(self.resolve_token(att[rng])))
                    last = pos + 1
                pieces.append(u[last * 2:].decode("utf-16-le"))
                return "".join(pieces)
        return p

    def answer(self, kind):
        if not self.answers:
            raise AssertionError(f"no scripted answer for {kind}")
        a = self.answers.pop(0)
        if callable(a):
            a = a(kind)
        return a

    # ---- control flow tree
    def parse(self):
        root, stack = [], []
        cur = root
        for a in self.actions:
            p = a["WFWorkflowActionParameters"]
            mode = p.get("WFControlFlowMode")
            if mode is None:
                cur.append(a)
                continue
            if mode == 0:
                node = {"a": a, "branches": [[]], "titles": [None]}
                cur.append(node)
                stack.append((node, cur))
                cur = node["branches"][0]
            elif mode == 1:
                node = stack[-1][0]
                node["branches"].append([])
                node["titles"].append(p.get("WFMenuItemTitle"))
                cur = node["branches"][-1]
            else:
                node, cur = stack.pop()
        assert not stack
        return root

    def run(self):
        try:
            self.block(self.parse())
        except Stop:
            pass

    def block(self, nodes):
        for n in nodes:
            if "branches" in n:
                self.control(n)
            else:
                self.action(n)

    def control(self, n):
        a = n["a"]
        ident = a["WFWorkflowActionIdentifier"]
        p = a["WFWorkflowActionParameters"]
        if ident == "is.workflow.actions.conditional":
            v = self.val(p["WFInput"]["Variable"])
            c = p["WFCondition"]
            if c in (0, 1, 2, 3):
                x = to_num(v) if has_value(v) else None
                y = float(p["WFNumberValue"])
                ok = x is not None and [x < y, x <= y, x > y, x >= y][c]
            elif c in (4, 5):
                ok = (to_text(v) == to_text(self.val(p["WFConditionalActionString"])))
                ok = ok if c == 4 else not ok
            elif c == 99:
                ok = to_text(self.val(p["WFConditionalActionString"])) in to_text(v)
            elif c == 100:
                ok = has_value(v)
            elif c == 101:
                ok = not has_value(v)
            else:
                raise NotImplementedError(c)
            if ok:
                self.block(n["branches"][0])
            elif len(n["branches"]) > 1:
                self.block(n["branches"][1])
        elif ident == "is.workflow.actions.repeat.each":
            items = self.val(p["WFInput"])
            if items is None:
                items = []
            elif not isinstance(items, list):
                items = [items]
            depth = self.repeat_depth = getattr(self, "repeat_depth", 0) + 1
            name = "Repeat Item" if depth == 1 else f"Repeat Item {depth}"
            for i, it in enumerate(items, 1):
                self.vars[name] = it
                self.block(n["branches"][0])
            self.repeat_depth -= 1
        elif ident == "is.workflow.actions.repeat.count":
            cnt = int(to_num(self.val(p["WFRepeatCount"])))
            self.repeat_depth = getattr(self, "repeat_depth", 0) + 1
            for _ in range(cnt):
                self.block(n["branches"][0])
            self.repeat_depth -= 1
        elif ident == "is.workflow.actions.choosefrommenu":
            choice = self.answer(("menu", p["WFMenuPrompt"], p["WFMenuItems"]))
            assert choice in p["WFMenuItems"], choice
            idx = n["titles"].index(choice)
            self.block(n["branches"][idx])
        else:
            raise NotImplementedError(ident)

    def action(self, a):
        ident = a["WFWorkflowActionIdentifier"]
        p = a["WFWorkflowActionParameters"]
        out = getattr(self, "a_" + ident.replace("is.workflow.actions.", "").replace(".", "_"))(p)
        if "UUID" in p:
            self.outs[p["UUID"]] = out

    # ---- actions
    def a_comment(self, p):
        return None

    def a_gettext(self, p):
        return to_text(self.val(p["WFTextActionText"]))

    def a_number(self, p):
        return to_num(p["WFNumberActionNumber"])

    def a_setvariable(self, p):
        self.vars[p["WFVariableName"]] = self.val(p["WFInput"])

    def a_appendvariable(self, p):
        cur = self.vars.get(p["WFVariableName"])
        cur = [] if cur is None else (cur if isinstance(cur, list) else [cur])
        self.vars[p["WFVariableName"]] = cur + [self.val(p["WFInput"])]

    def a_math(self, p):
        x = self.val(p["WFInput"])
        op = p["WFMathOperation"]
        if op == "…":
            s = p["WFScientificMathOperation"]
            x = to_num(x)
            return {"x^2": lambda: x * x, "√x": lambda: math.sqrt(x)}[s]()
        y = to_num(self.val(p["WFMathOperand"]))
        x = to_num(x)
        return {"+": lambda: x + y, "-": lambda: x - y, "×": lambda: x * y,
                "÷": lambda: x / y}[op]()

    def a_round(self, p):
        return int(round(to_num(self.val(p["WFInput"]))))

    def a_number_random(self, p):
        lo = int(to_num(self.val(p["WFRandomNumberMinimum"])))
        hi = int(to_num(self.val(p["WFRandomNumberMaximum"])))
        return self.dev.rng.randint(lo, hi)

    def a_date(self, p):
        assert p["WFDateActionMode"] == "Specified Date"
        return datetime.strptime(p["WFDateActionDate"], "%Y-%m-%d %H:%M").replace(tzinfo=TZ)

    def a_gettimebetweendates(self, p):
        d = self.val(p["WFInput"])
        f = self.val(p["WFTimeUntilFromDate"])
        assert p["WFTimeUntilUnit"] == "Seconds"
        # deliberately the "surprising" sign; build.py must not depend on it
        return int((f - d).total_seconds())

    def a_format_date(self, p):
        return icu_format(self.val(p["WFDate"]), p["WFDateFormat"])

    def a_detect_date(self, p):
        s = to_text(self.val(p["WFInput"]))
        return datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)

    def a_adjustdate(self, p):
        d = self.val(p["WFDate"])
        q = p["WFDuration"]["Value"]
        assert q["Unit"] == "sec" and p["WFAdjustOperation"] == "Add"
        return d + timedelta(seconds=to_num(self.val(q["Magnitude"])))

    def a_detect_dictionary(self, p):
        v = self.val(p["WFInput"])
        if isinstance(v, dict):
            return v
        if not has_value(v):
            return None
        try:
            r = json.loads(to_text(v))
        except ValueError:
            return None
        return r if isinstance(r, dict) and r else (r if isinstance(r, dict) else None)

    def a_getvalueforkey(self, p):
        d = self.val(p["WFInput"])
        if not isinstance(d, dict):
            return None
        if p["WFGetDictionaryValueType"] == "All Keys":
            return list(d.keys())
        key = to_text(self.val(p["WFDictionaryKey"]))
        cur = d
        for part in key.split("."):  # Shortcuts treats '.' as a key path
            if not isinstance(cur, dict) or part not in cur:
                return None
            cur = cur[part]
        return cur

    def a_setvalueforkey(self, p):
        d = self.val(p["WFDictionary"])
        d = dict(d) if isinstance(d, dict) else {}
        key = to_text(self.val(p["WFDictionaryKey"]))
        assert "." not in key, f"key path in setvalueforkey: {key}"
        v = self.val(p["WFDictionaryValue"])
        if not isinstance(v, (dict, list)):
            v = to_text(v)  # text field: stored as text
        d[key] = json.loads(json.dumps(v))
        return d

    def a_dictionary(self, p):
        d = {}
        for it in p["WFItems"]["Value"]["WFDictionaryFieldValueItems"]:
            k = to_text(self.val(it["WFKey"]))
            v = self.val(it["WFValue"])
            d[k] = to_num(v) if it["WFItemType"] == 3 else to_text(v)
        return d

    def a_documentpicker_open(self, p):
        path = p["WFGetFilePath"]
        if path in self.dev.files:
            return File(path.rsplit("/", 1)[-1], self.dev.files[path])
        if p["WFFileErrorIfNotFound"]:
            raise ActionError("file not found")
        return None

    def a_setitemname(self, p):
        return File(p["WFName"], to_text(self.val(p["WFInput"])))

    def a_documentpicker_save(self, p):
        v = self.val(p["WFInput"])
        self.dev.files[p["WFFileDestinationPath"]] = to_text(v)

    def a_text_match(self, p):
        s = to_text(self.val(p["WFInput"]))
        return [m.group(0) for m in re.finditer(p["WFMatchTextPattern"], s, re.M)] or None

    def a_text_replace(self, p):
        s = to_text(self.val(p["WFInput"]))
        return re.sub(p["WFReplaceTextFind"], p["WFReplaceTextReplace"], s)

    def a_getitemfromlist(self, p):
        v = self.val(p["WFInput"])
        if isinstance(v, list):
            return v[0] if v else None
        return v

    def a_list(self, p):
        return list(p["WFItems"])

    def a_choosefromlist(self, p):
        items = self.val(p["WFInput"])
        c = self.answer(("list", p["WFChooseFromListActionPrompt"], items))
        if callable(c):
            c = c(items)
        assert c in items, (c, items)
        return c

    def a_count(self, p):
        v = self.val(p["Input"])
        return len(v) if isinstance(v, list) else (1 if has_value(v) else 0)

    def a_ask(self, p):
        return self.answer(("ask", p["WFAskActionPrompt"], p["WFInputType"]))

    def a_alert(self, p):
        ok = True
        if p["WFAlertActionCancelButtonShown"]:
            ok = self.answer(("alert", p["WFAlertActionTitle"], self.val(p["WFAlertActionMessage"])))
        if not ok:
            raise Stop()

    def a_notification(self, p):
        self.dev.notifications.append((self.dev.now, to_text(self.val(p["WFNotificationActionTitle"])),
                                       to_text(self.val(p["WFNotificationActionBody"]))))

    def a_exit(self, p):
        raise Stop()

    def a_delay(self, p):
        secs = to_num(self.val(p["WFDelayTime"]))
        if self.dev.on_delay:
            self.dev.on_delay(self.dev, secs)
        self.dev.now += timedelta(seconds=secs)

    def a_sendmessage(self, p):
        assert p["IntentAppDefinition"]["BundleIdentifier"] == "com.tencent.xin"
        to = to_text(self.val(p["WFSendMessageActionRecipients"]))
        text = to_text(self.val(p["WFSendMessageContent"]))
        if to not in self.dev.wechat_names:
            raise ActionError(f"微信找不到联系人 {to}")
        self.dev.sent.append((self.dev.now, to, text))
        self.dev.now += timedelta(seconds=2)
        if self.dev.kill_after_send:
            self.dev.kill_after_send = False
            raise Killed()


def run(device, sc, input_=None, answers=()):
    """Run a Shortcut (from shortcutkit) on the simulated device.
    Returns 'ok' | 'error' | 'killed'. Remaining answers must be consumed."""
    r = Run(device, sc.plist(), input_, answers)
    try:
        r.run()
    except ActionError:
        return "error"
    except Killed:
        return "killed"
    assert not r.answers, f"unused answers: {r.answers}"
    return "ok"
