# -*- coding: utf-8 -*-
"""采集器：轮询二课活动列表 → 去重入库 → 按校区打印新增。

用法：
    python monitor.py           # 跑一次，把当前全部活动入库并打印
    python monitor.py --loop    # 常驻，每 poll_seconds 秒拉一次，只打印新增
    python monitor.py --stat    # 看库里各校区数量
"""
import datetime
import importlib
import json
import os
import socket
import sys
import time

import campus as campus_mod
import cezone
import store

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(HERE, "monitor.log")
ALERT_GAP = 1800          # 首次告警后多久重提（秒）
# 反复失败时的退避：30 分钟 → 2 小时 → 6 小时 → 24 小时
ALERT_BACKOFF = (1800, 7200, 21600, 86400)
DOWN_POLL = 300           # 授权失效时的重试间隔（秒），别每分钟空打
LOCK_PORT = 8767          # 单实例锁

CST = datetime.timezone(datetime.timedelta(hours=8))


def log(msg):
    line = "[%s] %s" % (datetime.datetime.now(CST).strftime("%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def single_instance():
    """端口锁，防止开两个采集器重复推送。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", LOCK_PORT))
        s.listen(1)
        return s
    except OSError:
        return None

# 报名状态：1=待审核 3=待报名 4=报名中 5=待开展 6=进行中 7=已结束
STATE = {1: "待审核", 3: "待报名", 4: "报名中", 5: "待开展", 6: "进行中", 7: "已结束"}


def local(iso):
    """接口返回 +0000 的 UTC 时间，转北京时间显示。"""
    if not iso:
        return ""
    try:
        dt = datetime.datetime.strptime(iso.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S.%f%z")
        return dt.astimezone(CST).strftime("%m-%d %H:%M")
    except Exception:
        try:
            return iso[5:16].replace("T", " ")
        except Exception:
            return iso


def fetch_all():
    """拉全校活动。

    学生端「全部活动」用的是 for_sign 接口（含待报名/报名中），
    再合并 page/student_user（含进行中/已结束）补齐，按 id 去重。
    body 是 {page, params, rows}，rows 在 query 里。
    """
    uid = cezone.STUDENT_USER_ID
    merged = {}

    sources = [
        ("for_sign(不限班)", "/activity/activity/page/for_sign/%s/class/0" % uid, {}),
        ("for_sign(本班)", "/activity/activity/page/for_sign/%s/class/%s"
         % (uid, cezone.CLASS_ID), {}),
        ("student_user", "/activity/activity/page/student_user/" + uid, {}),
    ]
    seen_classes = set()
    for label, path, body in sources:
        if path in seen_classes:      # classId 配成 0 时避免重复请求
            continue
        seen_classes.add(path)
        st, data = cezone.post_json(path, {"page": 1, "rows": cezone.ROWS}, body)
        if st != 200 or not isinstance(data, dict):
            print("[警告] %s 拉取失败 status=%s" % (label, st))
            continue
        for a in data.get("list", []):
            merged[a["id"]] = a

    return list(merged.values()), len(merged)


def sync(items):
    """入库 + 学习校区映射。返回新增列表 [(活动, 校区, 依据)]。"""
    store.init()
    bmap = store.load_map("building_map")
    dmap = store.load_map("dept_map")

    if campus_mod.learn(items, bmap, dmap):
        store.save_map("building_map", bmap)
        store.save_map("dept_map", dmap)

    newones = []
    for a in items:
        c, why = campus_mod.resolve(a, bmap, dmap)
        if store.upsert(a, c, why):
            newones.append((a, c, why))
    return newones


def fmt(a, c, why):
    return "  [%s] %s\n      地点 %s｜报名 %s → %s｜状态 %s｜%s" % (
        "/".join(c) if isinstance(c, list) else (c or "未标注"), a.get("name"),
        a.get("addr") or "-",
        local(a.get("supBeginTime")), local(a.get("supEndTime")),
        STATE.get(a.get("progressState"), a.get("progressState")),
        why,
    )


def report(items, newones, total):
    print("拉取 %d 条（合并后）" % len(items))
    stat = {}
    for r in store.all_activities():
        if r["id"] not in {a["id"] for a in items}:
            continue
        for c in (r["campus"] or "未标注").split(","):
            stat[c] = stat.get(c, 0) + 1
    print("校区分布:", stat)
    if newones:
        print("\n★ 新增 %d 条" % len(newones))
        for a, c, why in newones:
            print(fmt(a, c, why))
    else:
        print("\n无新增")


def to_notify(a, campus):
    if isinstance(campus, list):
        campus = "/".join(campus) if campus else "未标注"
    return {
        "campus": campus or "未标注",
        "name": a.get("name"),
        "addr": a.get("addr") or "-",
        "dept": a.get("departmentName") or "",
        "sponsor": a.get("sponsor") or "",
        "sign_begin": local(a.get("supBeginTime")),
        "sign_end": local(a.get("supEndTime")),
    }


def notify(newones):
    """把新增活动推出去（已结束的不推）。"""
    import notifier
    fresh = [(a, c) for a, c, _ in newones if a.get("progressState") != 7]
    if not fresh:
        return
    items = [to_notify(a, c) for a, c in fresh]
    ok, channel = notifier.send(items)
    print("推送: %s -> %s" % ("成功" if ok else "仅本地", channel))


def on_auth_failed(err):
    """token 失效：必须让人看到，但反复提醒会把人逼疯，所以逐级退避。"""
    now = time.time()
    try:
        last = float(store.meta_get("last_auth_alert", "0") or 0)
        level = int(store.meta_get("auth_alert_level", "0") or 0)
    except Exception:
        last, level = 0, 0

    gap = ALERT_BACKOFF[min(level, len(ALERT_BACKOFF) - 1)]
    if now - last < gap:
        log("授权仍然失效（%d 分钟前已告警，%.0f 分钟后才会再提醒）"
            % ((now - last) / 60, (gap - (now - last)) / 60))
        return

    store.meta_set("last_auth_alert", now)
    store.meta_set("auth_alert_level", level + 1)
    import notifier
    ok, ch = notifier.alert(
        "二课监控已断开：授权过期",
        "抓到的 token 失效了，现在拉不到新活动。\n"
        "处理：微信里重新抓一次 Authorization，填进 config.json 的 token，"
        "或直接发给我。\n错误：%s" % err)
    log("已发授权告警（第 %d 次，下次间隔 %.0f 分钟）-> %s"
        % (level + 1, ALERT_BACKOFF[min(level + 1, len(ALERT_BACKOFF) - 1)] / 60, ch))


def on_recovered():
    log("授权恢复正常")
    store.meta_set("auth_alert_level", 0)
    store.meta_set("last_auth_alert", 0)
    import notifier
    notifier.alert("二课监控已恢复", "token 重新生效，继续监控活动发布。")


def reload_if_changed():
    """config.json 被改过（换了 token）就热加载，不用重启进程。"""
    global _CFG_MTIME
    try:
        m = os.path.getmtime(cezone._CFG_PATH)
    except Exception:
        return False
    if _CFG_MTIME is None:
        _CFG_MTIME = m
        return False
    if m != _CFG_MTIME:
        _CFG_MTIME = m
        importlib.reload(cezone)
        log("检测到 config.json 变更，已重新加载（token 前 8 位 %s）" % cezone.TOKEN[:8])
        return True
    return False


_CFG_MTIME = None


DIGEST_CATCHUP_MIN = 240   # 错过的播报，在这个时间窗内唤醒后补发


def maybe_send_digest():
    """到点播报。电脑睡眠错过的时间点，醒来后补发一次，不会连发。"""
    slots = sorted(cezone.CFG.get("push_slots") or [])
    if not slots:
        return
    now = datetime.datetime.now(CST)
    today = now.strftime("%Y-%m-%d")
    hm = now.strftime("%H:%M")

    try:
        state = json.loads(store.meta_get("digest_fired") or "{}")
    except Exception:
        state = {}
    if state.get("date") != today:
        state = {"date": today, "slots": []}
    done = set(state.get("slots") or [])

    due = [s for s in slots if s <= hm and s not in done]
    if not due:
        return

    # 先全部标记为已处理，避免醒来后连发好几条
    done.update(due)
    state["slots"] = sorted(done)
    store.meta_set("digest_fired", json.dumps(state))

    latest = due[-1]
    slot_dt = datetime.datetime.strptime(today + " " + latest, "%Y-%m-%d %H:%M").replace(tzinfo=CST)
    late_min = (now - slot_dt).total_seconds() / 60
    if late_min > DIGEST_CATCHUP_MIN:
        log("错过播报 %s（已迟 %.0f 分钟，超出补发窗口），跳过" % (latest, late_min))
        return

    import notifier
    import push_text
    text = push_text.build()
    title = "二课速报 · %d月%d日 %s" % (now.month, now.day, latest)
    ok, ch = notifier.send_raw(title, text)
    tag = "" if latest == hm else "，补发（迟 %.0f 分钟）" % late_min
    log("定时播报（%s%s）-> %s" % (latest, tag, "成功 " + ch if ok else "仅本地"))


_BEAT = [0]


TOKEN_WARN_HOURS = 14     # token 用了这么久就提醒换新的（比实测寿命留余量）


def check_token_age():
    """提前预警：token 用太久就先提醒，别等它挂了才发现。"""
    try:
        ts = int(store.meta_get("token_ts") or 0)
    except Exception:
        ts = 0
    if not ts:
        return
    age_h = (time.time() - ts) / 3600.0
    if age_h < TOKEN_WARN_HOURS:
        return
    if store.meta_get("token_warned_for") == cezone.TOKEN[:8]:
        return
    store.meta_set("token_warned_for", cezone.TOKEN[:8])
    import notifier
    ok, ch = notifier.alert(
        "token 快到期了（已用 %.0f 小时）" % age_h,
        "这只 token 已经用了 %.0f 小时，实测寿命约 15~16 小时，"
        "很快会失效。\n\n建议现在抓一只新的（微信 → 二课 → 抓 wxms.cezone.cn 请求"
        " → 复制 Authorization），然后运行：\n"
        "python set_token.py \"<Authorization>\"\n\n"
        "换掉之前不影响监控，换了之后 60 秒内自动生效。" % age_h)
    log("已发 token 到期预警（已用 %.0f 小时）-> %s" % (age_h, ch))


def _beat():
    """每 10 轮记一次心跳，用来判断程序到底有没有在跑。"""
    _BEAT[0] += 1
    if _BEAT[0] % 10 == 0:
        try:
            with store.conn() as c:
                n = c.execute("SELECT COUNT(*) FROM activities").fetchone()[0]
        except Exception:
            n = -1
        log("心跳：已连续采集 %d 轮，库内 %d 条活动" % (_BEAT[0], n))


def main():
    args = sys.argv[1:]
    if "--stat" in args:
        store.init()
        print(json.dumps(store.stats(), ensure_ascii=False))
        return

    loop = "--loop" in args
    lock = None
    if loop:
        lock = single_instance()
        if lock is None:
            print("已有采集器在跑（端口 %d 被占用），本进程退出" % LOCK_PORT, flush=True)
            return

    store.init()
    log("采集器启动%s" % ("（循环，%ds）" % cezone.POLL_SECONDS if loop else "（单次）"))
    down = False

    while True:
        reload_if_changed()
        try:
            items, total = fetch_all()
            newones = sync(items)
            report(items, newones, total)
            _beat()
            check_token_age()
            if newones:
                notify(newones)
            maybe_send_digest()
            if down:
                down = False
                on_recovered()
        except cezone.AuthError as e:
            log("授权失败: %s" % e)
            on_auth_failed(e)
            down = True
        except Exception as e:
            log("错误: %r" % e)
            if not loop:
                raise

        if not loop:
            break
        time.sleep(DOWN_POLL if down else cezone.POLL_SECONDS)


if __name__ == "__main__":
    main()