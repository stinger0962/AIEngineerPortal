"""
Minimal DSL for emitting Apple Shortcuts (WFWorkflow) plists.

Every helper appends one action to the shortcut and returns a reference to
its output (when it has one). The same action list is used to
  * write the unsigned .shortcut file (binary plist),
  * render the step-by-step manual build guide (Phase 1B),
  * drive the Python simulator in sim.py (logic tests).
"""
import plistlib
import uuid

OBJ = "￼"  # object replacement char used for inline variables

COND = {"<": 0, "<=": 1, ">": 2, ">=": 3, "==": 4, "!=": 5,
        "contains": 99, "has": 100, "empty": 101}
COND_ZH = {"<": "小于", "<=": "小于或等于", ">": "大于", ">=": "大于或等于",
           "==": "是", "!=": "不是", "contains": "包含", "has": "有任何值", "empty": "没有任何值"}
NUMERIC = {"<", "<=", ">", ">="}

# ---------------------------------------------------------------- references


class Ref:
    coerce = None

    def as_(self, coerce):
        r = self.__class__.__new__(self.__class__)
        r.__dict__.update(self.__dict__)
        r.coerce = coerce
        return r


class V(Ref):
    """Named variable (Set Variable) or magic variable like 'Repeat Item'."""

    def __init__(self, name):
        self.name = name

    def token(self):
        return {"Type": "Variable", "VariableName": self.name}

    @property
    def label(self):
        return self.name


class Out(Ref):
    """Output of an earlier action."""

    def __init__(self, uid, name, step=None):
        self.uuid, self.name, self.step = uid, name, step

    def token(self):
        return {"Type": "ActionOutput", "OutputUUID": self.uuid, "OutputName": self.name}

    @property
    def label(self):
        return f"{self.name}·第{self.step}步"


class Special(Ref):
    def __init__(self, kind, label):
        self.kind, self._label = kind, label

    def token(self):
        return {"Type": self.kind}

    @property
    def label(self):
        return self._label


SHORTCUT_INPUT = Special("ExtensionInput", "快捷指令输入")
CURRENT_DATE = Special("CurrentDate", "当前日期")

NUM = "WFNumberContentItem"
STR = "WFStringContentItem"


def token(ref):
    t = ref.token()
    if ref.coerce:
        t["Aggrandizements"] = [{"Type": "WFCoercionVariableAggrandizement",
                                 "CoercionItemClass": ref.coerce}]
    return t


def attach(ref):
    return {"Value": token(ref), "WFSerializationType": "WFTextTokenAttachment"}


def tstr(*parts):
    s, att = "", {}
    for p in parts:
        if isinstance(p, (int, float)):
            p = str(p)
        if isinstance(p, str):
            s += p
        else:
            pos = len(s.encode("utf-16-le")) // 2
            att[f"{{{pos}, 1}}"] = token(p)
            s += OBJ
    return {"Value": {"string": s, "attachmentsByRange": att},
            "WFSerializationType": "WFTextTokenString"}


def human(*parts):
    out = ""
    for p in parts:
        out += str(p) if isinstance(p, (str, int, float)) else f"「{p.label}」"
    return out


def human_param(v):
    """Render a param value (literal / attachment / token string) for docs."""
    if isinstance(v, Ref):
        return f"「{v.label}」"
    if isinstance(v, tuple):
        return human(*v) if v else "（空）"
    return str(v)


# ---------------------------------------------------------------- shortcut


class Shortcut:
    def __init__(self, name, color=4282601983, glyph=59511, share_text=False):
        self.name = name
        self.actions = []
        self.steps = []  # (depth, description) for the manual guide
        self.depth = 0
        self.repeat_depth = 0
        self.color, self.glyph, self.share_text = color, glyph, share_text
        self._uid = 0

    # --- low level
    def _uuid(self):
        # deterministic UUIDs so rebuilding gives identical files
        self._uid += 1
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{self.name}/{self._uid}")).upper()

    def act(self, ident, params, out=None, desc=""):
        p = dict(params)
        ref = None
        if out:
            uid = self._uuid()
            p["UUID"] = uid
            ref = Out(uid, out, len(self.steps) + 1)
        self.actions.append({"WFWorkflowActionIdentifier": ident,
                             "WFWorkflowActionParameters": p})
        self.steps.append((self.depth, desc))
        return ref

    def comment(self, text):
        self.act("is.workflow.actions.comment", {"WFCommentActionText": text},
                 desc=f"💬 注释：{text}")

    # --- values / variables
    def text(self, *parts, out="文本"):
        return self.act("is.workflow.actions.gettext", {"WFTextActionText": tstr(*parts)},
                        out, f"【文本】{human(*parts)}")

    def number(self, n):
        return self.act("is.workflow.actions.number", {"WFNumberActionNumber": n},
                        "数字", f"【数字】{n}")

    def setvar(self, name, ref):
        self.act("is.workflow.actions.setvariable",
                 {"WFVariableName": name, "WFInput": attach(ref)},
                 desc=f"【设定变量】{name} ＝ 「{ref.label}」")
        return V(name)

    def let_text(self, name, *parts):
        return self.setvar(name, self.text(*parts))

    def let_num(self, name, n):
        return self.setvar(name, self.number(n))

    def append_var(self, name, ref):
        self.act("is.workflow.actions.appendvariable",
                 {"WFVariableName": name, "WFInput": attach(ref)},
                 desc=f"【添加到变量】把「{ref.label}」添加到 {name}")

    # --- math
    def math(self, a, op, b):
        p = {"WFInput": attach(a.as_(NUM)), "WFMathOperation": op}
        p["WFMathOperand"] = attach(b.as_(NUM)) if isinstance(b, Ref) else b
        return self.act("is.workflow.actions.math", p, "计算结果",
                        f"【计算】「{a.label}」 {op} {human_param(b)}")

    def sci(self, a, op):
        return self.act("is.workflow.actions.math",
                        {"WFInput": attach(a.as_(NUM)), "WFMathOperation": "…",
                         "WFScientificMathOperation": op},
                        "计算结果", f"【计算】科学运算 {op}，输入「{a.label}」")

    def round(self, a):
        return self.act("is.workflow.actions.round",
                        {"WFInput": attach(a.as_(NUM)), "WFRoundMode": "Normal",
                         "WFRoundTo": "Ones Place"},
                        "取整的数字", f"【对数字取整】「{a.label}」到个位")

    def random(self, lo, hi):
        p = {"WFRandomNumberMinimum": lo}
        p["WFRandomNumberMaximum"] = attach(hi.as_(NUM)) if isinstance(hi, Ref) else hi
        return self.act("is.workflow.actions.number.random", p, "随机数字",
                        f"【随机数】{lo} 到 {human_param(hi)}")

    # --- dates
    def date_spec(self, s):
        return self.act("is.workflow.actions.date",
                        {"WFDateActionMode": "Specified Date", "WFDateActionDate": s},
                        "日期", f"【日期】指定日期 {s}")

    def time_between(self, date, from_date):
        return self.act("is.workflow.actions.gettimebetweendates",
                        {"WFInput": attach(date), "WFTimeUntilFromDate": attach(from_date),
                         "WFTimeUntilUnit": "Seconds"},
                        "时间间隔",
                        f"【获取两个日期之间的时间】「{date.label}」与「{from_date.label}」，单位：秒")

    def format_date(self, date, fmt):
        return self.act("is.workflow.actions.format.date",
                        {"WFDate": attach(date), "WFDateFormatStyle": "Custom",
                         "WFDateFormat": fmt},
                        "格式化的日期", f"【格式化日期】「{date.label}」，日期格式：自定，格式串 {fmt}")

    def detect_date(self, ref):
        return self.act("is.workflow.actions.detect.date", {"WFInput": attach(ref)},
                        "日期", f"【从输入中获取日期】「{ref.label}」")

    def adjust_date(self, date, seconds):
        dur = {"Value": {"Magnitude": attach(seconds.as_(NUM)), "Unit": "sec"},
               "WFSerializationType": "WFQuantityFieldValue"}
        return self.act("is.workflow.actions.adjustdate",
                        {"WFDate": attach(date), "WFAdjustOperation": "Add", "WFDuration": dur},
                        "调整后的日期", f"【调整日期】「{date.label}」加上「{seconds.label}」秒")

    # --- dictionaries / files
    def detect_dict(self, ref):
        return self.act("is.workflow.actions.detect.dictionary", {"WFInput": attach(ref)},
                        "词典", f"【从输入中获取词典】「{ref.label}」")

    def dict_value(self, d, key):
        k = (key,) if isinstance(key, Ref) else (key,)
        return self.act("is.workflow.actions.getvalueforkey",
                        {"WFInput": attach(d), "WFGetDictionaryValueType": "Value",
                         "WFDictionaryKey": tstr(*k)},
                        "词典值", f"【获取词典值】在「{d.label}」中获取键 {human(*k)} 的值")

    def dict_keys(self, d):
        return self.act("is.workflow.actions.getvalueforkey",
                        {"WFInput": attach(d), "WFGetDictionaryValueType": "All Keys"},
                        "键", f"【获取词典值】获取「{d.label}」的所有键")

    def set_dict_value(self, d, key, *value):
        k = key if isinstance(key, tuple) else (key,)
        return self.act("is.workflow.actions.setvalueforkey",
                        {"WFDictionary": attach(d), "WFDictionaryKey": tstr(*k),
                         "WFDictionaryValue": tstr(*value)},
                        "词典", f"【设定词典值】把「{d.label}」中键 {human(*k)} 设为 {human(*value) or '（空）'}")

    def dictionary(self, items):
        """items: list of (key, kind, parts) with kind 'text' | 'number'."""
        fv = []
        for key, kind, parts in items:
            fv.append({"WFItemType": 0 if kind == "text" else 3,
                       "WFKey": tstr(key), "WFValue": tstr(*parts)})
        desc = "【词典】" + "；".join(f"{k}（{'数字' if t == 'number' else '文本'}）= {human(*p) or '（空）'}"
                                    for k, t, p in items)
        return self.act("is.workflow.actions.dictionary",
                        {"WFItems": {"Value": {"WFDictionaryFieldValueItems": fv},
                                     "WFSerializationType": "WFDictionaryFieldValue"}},
                        "词典", desc)

    def get_file(self, path):
        return self.act("is.workflow.actions.documentpicker.open",
                        {"WFGetFilePath": path, "WFShowFilePicker": False,
                         "WFFileErrorIfNotFound": False},
                        "文件", f"【从文件夹获取文件】快捷指令文件夹，路径 {path}，关闭“未找到时报错”")

    def set_name(self, ref, name):
        return self.act("is.workflow.actions.setitemname",
                        {"WFInput": attach(ref), "WFName": name},
                        "已重新命名的项目", f"【设定名称】把「{ref.label}」命名为 {name}")

    def save_file(self, ref, path):
        self.act("is.workflow.actions.documentpicker.save",
                 {"WFInput": attach(ref), "WFAskWhereToSave": False,
                  "WFSaveFileOverwrite": True, "WFFileDestinationPath": path},
                 desc=f"【存储文件】「{ref.label}」存到快捷指令文件夹 {path}，关闭“询问存储位置”，打开“覆盖”")

    # --- text
    def match(self, ref, pattern):
        return self.act("is.workflow.actions.text.match",
                        {"WFInput": attach(ref), "WFMatchTextPattern": pattern,
                         "WFMatchTextCaseSensitive": True},
                        "匹配", f"【匹配文本】在「{ref.label}」中匹配正则 {pattern}")

    def replace(self, ref, find, repl, regex=True):
        return self.act("is.workflow.actions.text.replace",
                        {"WFInput": attach(ref), "WFReplaceTextFind": find,
                         "WFReplaceTextReplace": repl, "WFReplaceTextRegularExpression": regex},
                        "更新后的文本", f"【替换文本】在「{ref.label}」中把 {find!r} 替换为 {repl!r}（正则）")

    def first_item(self, ref):
        return self.act("is.workflow.actions.getitemfromlist",
                        {"WFInput": attach(ref), "WFItemSpecifier": "First Item"},
                        "列表中的项目", f"【从列表中获取项目】「{ref.label}」的第一项")

    def list_(self, items):
        return self.act("is.workflow.actions.list", {"WFItems": list(items)}, "列表",
                        f"【列表】{' / '.join(items)}")

    def choose_list(self, ref, prompt):
        return self.act("is.workflow.actions.choosefromlist",
                        {"WFInput": attach(ref), "WFChooseFromListActionPrompt": prompt},
                        "所选项目", f"【从列表中选取】「{ref.label}」，提示：{prompt}")

    def count(self, ref):
        return self.act("is.workflow.actions.count",
                        {"Input": attach(ref), "WFCountType": "Items"},
                        "计数", f"【计数】「{ref.label}」中的项目")

    # --- UI
    def ask(self, prompt, kind="Text", *default):
        p = {"WFAskActionPrompt": prompt, "WFInputType": kind}
        if default:
            p["WFAskActionDefaultAnswer"] = tstr(*default)
        return self.act("is.workflow.actions.ask", p, "提供的输入",
                        f"【要求输入】类型 {kind}，提示：{prompt}"
                        + (f"，默认值 {human(*default)}" if default else ""))

    def alert(self, title, *msg, cancel=True):
        self.act("is.workflow.actions.alert",
                 {"WFAlertActionTitle": title, "WFAlertActionMessage": tstr(*msg),
                  "WFAlertActionCancelButtonShown": cancel},
                 desc=f"【显示提醒】标题 {title}，内容 {human(*msg)}，"
                      f"{'显示' if cancel else '不显示'}“取消”按钮")

    def notify(self, title, *body):
        self.act("is.workflow.actions.notification",
                 {"WFNotificationActionTitle": tstr(title), "WFNotificationActionBody": tstr(*body),
                  "WFNotificationActionSound": True},
                 desc=f"【显示通知】标题 {title}，内容 {human(*body)}")

    def exit(self):
        self.act("is.workflow.actions.exit", {}, desc="【停止此快捷指令】")

    def delay(self, seconds):
        self.act("is.workflow.actions.delay", {"WFDelayTime": attach(seconds.as_(NUM))},
                 desc=f"【等待】「{seconds.label}」秒")

    # --- WeChat
    send_template = None  # optional override captured from a real device (see extract_action.py)

    def send_wechat(self, text, to):
        if Shortcut.send_template:
            p = dict(Shortcut.send_template["WFWorkflowActionParameters"])
            ident = Shortcut.send_template["WFWorkflowActionIdentifier"]
        else:
            ident = "is.workflow.actions.sendmessage"
            p = {"IntentAppDefinition": {"BundleIdentifier": "com.tencent.xin",
                                         "Name": "WeChat",
                                         "TeamIdentifier": "88L2Q4487U"},
                 "IntentAppIdentifier": "com.tencent.xin",
                 "ShowWhenRun": False}
        p["WFSendMessageContent"] = tstr(text)
        p["WFSendMessageActionRecipients"] = attach(to)
        p.pop("UUID", None)
        self.act(ident, p, desc=f"【发送消息】App 选“微信”，消息「{text.label}」，收件人「{to.label}」，"
                                f"展开后关闭“运行时显示”")

    # --- control flow
    def if_(self, ref, cond, value=None):
        g = self._uuid()
        coerce = NUM if cond in NUMERIC else (STR if cond in ("==", "!=", "contains") else None)
        r = ref.as_(coerce) if coerce else ref
        p = {"GroupingIdentifier": g, "WFControlFlowMode": 0, "WFCondition": COND[cond],
             "WFInput": {"Type": "Variable", "Variable": attach(r)}}
        if cond in NUMERIC:
            p["WFNumberValue"] = str(value)
        elif isinstance(value, Ref):
            p["WFConditionalActionString"] = tstr(value)
        elif value is not None:
            p["WFConditionalActionString"] = value
        self.act("is.workflow.actions.conditional", p,
                 desc=f"【如果】「{ref.label}」{COND_ZH[cond]} {'' if value is None else human_param(value)}")
        self.depth += 1
        return g

    def else_(self, g):
        self.depth -= 1
        self.act("is.workflow.actions.conditional",
                 {"GroupingIdentifier": g, "WFControlFlowMode": 1}, desc="【否则】")
        self.depth += 1

    def end_if(self, g):
        self.depth -= 1
        self.act("is.workflow.actions.conditional",
                 {"GroupingIdentifier": g, "WFControlFlowMode": 2, "UUID": self._uuid()},
                 desc="【结束如果】")

    def repeat_each(self, ref):
        g = self._uuid()
        self.act("is.workflow.actions.repeat.each",
                 {"GroupingIdentifier": g, "WFControlFlowMode": 0, "WFInput": attach(ref)},
                 desc=f"【重复每一项】「{ref.label}」中的每一项")
        self.depth += 1
        self.repeat_depth += 1
        n = self.repeat_depth
        return g, V("Repeat Item" if n == 1 else f"Repeat Item {n}")

    def repeat_count(self, ref):
        g = self._uuid()
        self.act("is.workflow.actions.repeat.count",
                 {"GroupingIdentifier": g, "WFControlFlowMode": 0,
                  "WFRepeatCount": attach(ref.as_(NUM))},
                 desc=f"【重复】「{ref.label}」次")
        self.depth += 1
        self.repeat_depth += 1
        return g, None

    def end_repeat(self, g, kind="each"):
        self.depth -= 1
        self.repeat_depth -= 1
        ident = "is.workflow.actions.repeat.each" if kind == "each" else "is.workflow.actions.repeat.count"
        self.act(ident, {"GroupingIdentifier": g, "WFControlFlowMode": 2, "UUID": self._uuid()},
                 desc="【结束重复】")

    def menu(self, prompt, items):
        g = self._uuid()
        self.act("is.workflow.actions.choosefrommenu",
                 {"GroupingIdentifier": g, "WFControlFlowMode": 0, "WFMenuPrompt": prompt,
                  "WFMenuItems": list(items)},
                 desc=f"【从菜单中选取】提示 {prompt}，选项：{' / '.join(items)}")
        self.depth += 1
        return g

    def case(self, g, title):
        self.depth -= 1
        self.act("is.workflow.actions.choosefrommenu",
                 {"GroupingIdentifier": g, "WFControlFlowMode": 1, "WFMenuItemTitle": title},
                 desc=f"【菜单项】{title}")
        self.depth += 1

    def end_menu(self, g):
        self.depth -= 1
        self.act("is.workflow.actions.choosefrommenu",
                 {"GroupingIdentifier": g, "WFControlFlowMode": 2, "UUID": self._uuid()},
                 desc="【结束菜单】")

    # --- output
    def plist(self):
        wf = {
            "WFWorkflowClientVersion": "2302.0.4",
            "WFWorkflowMinimumClientVersion": 900,
            "WFWorkflowMinimumClientVersionString": "900",
            "WFWorkflowIcon": {"WFWorkflowIconStartColor": self.color,
                               "WFWorkflowIconGlyphNumber": self.glyph},
            "WFWorkflowImportQuestions": [],
            "WFWorkflowTypes": ["ActionExtension"] if self.share_text else [],
            "WFWorkflowInputContentItemClasses": ["WFStringContentItem"] if self.share_text else [],
            "WFWorkflowOutputContentItemClasses": [],
            "WFWorkflowHasShortcutInputVariables": self.share_text,
            "WFWorkflowHasOutputFallback": False,
            "WFQuickActionSurfaces": [],
            "WFWorkflowActions": self.actions,
        }
        return wf

    def write(self, path):
        assert self.depth == 0 and self.repeat_depth == 0, "unbalanced control flow"
        with open(path, "wb") as f:
            plistlib.dump(self.plist(), f, fmt=plistlib.FMT_BINARY)

    def guide_md(self):
        lines = [f"## {self.name}", "", "```text"]
        for i, (d, desc) in enumerate(self.steps, 1):
            lines.append(f"{i:>3}  {'    ' * d}{desc}")
        lines.append("```")
        return "\n".join(lines) + "\n"
