#!/usr/bin/env python3
"""
Phase 0 第 1 步（在 Mac 上运行）：从 Mac 的快捷指令数据库里取出你在 iPhone 上
手动搭好的「发送消息（微信）」动作，保存为 send_action.plist，作为生成文件的模板。

    python3 extract_action.py                 # 自动找数据库
    python3 extract_action.py --db 路径.sqlite
然后：python3 build.py --send-template send_action.plist

原理：扫描数据库里所有二进制 plist 字段，找 identifier 含 sendmessage 的动作。
只读数据库（先复制一份再读），不修改任何东西。
"""
import argparse
import glob
import os
import plistlib
import shutil
import sqlite3
import tempfile


def find_db():
    cands = glob.glob(os.path.expanduser("~/Library/Shortcuts/*.sqlite")) + \
        glob.glob(os.path.expanduser("~/Library/Group Containers/*/Library/Shortcuts/*.sqlite"))
    if not cands:
        raise SystemExit("找不到快捷指令数据库，请用 --db 指定（或改用 Phase 1B 手动搭建）")
    return max(cands, key=os.path.getsize)


def walk_actions(obj):
    if isinstance(obj, dict):
        if "WFWorkflowActionIdentifier" in obj:
            yield obj
        for v in obj.values():
            yield from walk_actions(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk_actions(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db")
    ap.add_argument("--out", default="send_action.plist")
    a = ap.parse_args()
    src = a.db or find_db()
    tmp = os.path.join(tempfile.mkdtemp(), "copy.sqlite")
    shutil.copy(src, tmp)
    for ext in ("-wal", "-shm"):
        if os.path.exists(src + ext):
            shutil.copy(src + ext, tmp + ext)
    con = sqlite3.connect(tmp)
    found = []
    for (table,) in con.execute("select name from sqlite_master where type='table'"):
        cols = [r[1] for r in con.execute(f'pragma table_info("{table}")')]
        for col in cols:
            try:
                rows = con.execute(f'select "{col}" from "{table}"')
                for (blob,) in rows:
                    if isinstance(blob, bytes) and blob[:6] == b"bplist":
                        try:
                            obj = plistlib.loads(blob)
                        except Exception:
                            continue
                        for act in walk_actions(obj):
                            if "sendmessage" in act["WFWorkflowActionIdentifier"] or \
                               "com.tencent.xin" in repr(act):
                                found.append((table, col, act))
            except sqlite3.Error:
                continue
    if not found:
        raise SystemExit("没找到微信发送动作。确认 iPhone 上的测试快捷指令已同步到 Mac（打开 Mac 的快捷指令 App 看得到它）。")
    for i, (t, c, act) in enumerate(found):
        print(f"[{i}] {t}.{c}: {act['WFWorkflowActionIdentifier']}")
        for k, v in act.get("WFWorkflowActionParameters", {}).items():
            print(f"      {k} = {v!r}"[:200])
    _, _, act = found[0]
    with open(a.out, "wb") as f:
        plistlib.dump(act, f)
    print(f"\n已保存第 [0] 个到 {a.out}。如果不对，编辑脚本选别的序号。")


if __name__ == "__main__":
    main()
