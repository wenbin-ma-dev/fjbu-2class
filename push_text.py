# -*- coding: utf-8 -*-
"""生成一条可直接转发到微信群的「二课速报」。

用法：
    python push_text.py              # 生成并复制到剪贴板
    python push_text.py --no-copy    # 只打印
    python push_text.py --campus 连江 # 只看某校区
"""
import argparse
import ctypes
import datetime
import json
import sys

import store

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

CST = datetime.timezone(datetime.timedelta(hours=8))
WEEK = "一二三四五六日"


def parse(iso):
    if not iso:
        return None
    try:
        return datetime.datetime.strptime(
            iso.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(CST)
    except Exception:
        return None


def short(dt):
    return dt.strftime("%m-%d %H:%M") if dt else ""


def to_campus(text):
    items = [c for c in (text or "").split(",") if c]
    return "/".join(items) if items else "未标注"


def quota(num, limit):
    if not limit:
        return "不限名额"
    num = num or 0
    left = limit - num
    if left <= 0:
        return "已满 %d/%d" % (num, limit)
    return "剩 %d（%d/%d）" % (left, num, limit)


def _left(item):
    """剩余名额，用于去重时挑最宽松的那条。"""
    import re
    m = re.search(r"剩 (\d+)", item.get("q", ""))
    return int(m.group(1)) if m else -1


def copy_to_clipboard(text):
    """Windows 剪贴板（UTF-16），不依赖第三方库。"""
    try:
        u = ctypes.windll.user32
        k = ctypes.windll.kernel32
        GMEM_MOVEABLE, CF_UNICODETEXT = 0x0002, 13

        # 64 位下必须声明指针返回类型，否则会被截断成 32 位导致崩溃
        k.GlobalAlloc.restype = ctypes.c_void_p
        k.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        k.GlobalLock.restype = ctypes.c_void_p
        k.GlobalLock.argtypes = [ctypes.c_void_p]
        k.GlobalUnlock.argtypes = [ctypes.c_void_p]
        u.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]

        buf = ctypes.create_unicode_buffer(text)
        size = ctypes.sizeof(buf)

        if not u.OpenClipboard(0):
            return False
        try:
            u.EmptyClipboard()
            h = k.GlobalAlloc(GMEM_MOVEABLE, size)
            if not h:
                return False
            p = k.GlobalLock(h)
            if not p:
                return False
            ctypes.memmove(p, buf, size)
            k.GlobalUnlock(h)
            u.SetClipboardData(CF_UNICODETEXT, h)
        finally:
            u.CloseClipboard()
        return True
    except Exception as e:
        print("[剪贴板失败]", e)
        return False


def build(campus=None, include_full=False):
    store.init()
    rows = store.all_activities()
    now = datetime.datetime.now(CST)

    pending, running = [], []
    skipped_full = 0
    for r in rows:
        if campus and campus not in (r["campus"] or ""):
            continue
        raw = json.loads(r["raw"] or "{}")
        p = r["progress"]
        num = raw.get("signUpNum")
        lim = raw.get("signUpNumLimit")
        # 已满的直接跳过：发出去只会让人觉得「发了也没用」
        if lim and not include_full and (num or 0) >= lim:
            skipped_full += 1
            continue
        item = {
            "name": (r["name"] or "").strip(),
            "campus": to_campus(r["campus"]),
            "addr": r["addr"] or "",
            "sign_begin": parse(r["sign_begin"]),
            "sign_end": parse(r["sign_end"]),
            "q": quota(num, lim),
            "level": (raw.get("activityLevel") or {}).get("name") or "",
        }
        if p == 3:
            pending.append(item)
        elif p == 4:
            running.append(item)

    pending.sort(key=lambda x: x["sign_begin"] or now)
    running.sort(key=lambda x: x["sign_end"] or now)

    # 同名活动会有多个批次（不同名额），群消息里合并成一条，保留名额最多的
    def dedupe(items):
        best = {}
        for it in items:
            key = it["name"]
            if key not in best:
                best[key] = it
            else:
                old = best[key]
                if _left(it) > _left(old):
                    best[key] = it
        return list(best.values())

    pending = dedupe(pending)
    running = dedupe(running)

    lines = []
    lines.append("🎓 二课速报 · %d月%d日 周%s" % (
        now.month, now.day, WEEK[now.weekday()]))
    total = len(pending) + len(running)
    if total:
        lines.append("共 %d 条可以报名" % total)
    else:
        lines.append("目前没有可报名的活动")
    lines.append("")

    if not total:
        lines.append("等有新活动开报，我第一时间发群里。")
        if skipped_full:
            lines.append("（另有 %d 条已满员，就不占屏了）" % skipped_full)
        return "\n".join(lines)

    if pending:
        lines.append("⏰ 待报名 %d 条（还没开抢）" % len(pending))
        for i, it in enumerate(pending, 1):
            dt = it["sign_begin"]
            cd = ""
            if dt:
                mins = (dt - now).total_seconds() / 60
                cd = "（%d 分钟后）" % int(mins) if 0 < mins < 120 else ""
            lines.append("%d. %s" % (i, it["name"]))
            lines.append("   %s · %s 开报%s · %s" % (
                it["campus"], short(dt), cd, it["q"]))
            if it["addr"]:
                lines.append("   📍 %s" % it["addr"])
        lines.append("")

    if running:
        lines.append("🔥 报名中 %d 条（现在能报）" % len(running))
        for i, it in enumerate(running, 1):
            lines.append("%d. %s" % (i, it["name"]))
            lines.append("   %s · 截止 %s · %s" % (
                it["campus"], short(it["sign_end"]), it["q"]))
            if it["addr"]:
                lines.append("   📍 %s" % it["addr"])
        lines.append("")

    lines.append("—" * 12)
    lines.append("新活动第一时间推群里，不用天天刷二课")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--campus")
    ap.add_argument("--no-copy", action="store_true")
    ap.add_argument("--all", action="store_true", help="包含已满员的活动")
    a = ap.parse_args()

    text = build(a.campus, a.all)
    print(text)
    print()
    if not a.no_copy:
        ok = copy_to_clipboard(text)
        print("已复制到剪贴板，直接粘贴到微信群" if ok else "复制失败，请手动全选复制")


if __name__ == "__main__":
    main()