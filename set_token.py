# -*- coding: utf-8 -*-
"""一键换 token：粘贴 Authorization 整串（或 32 位 token），自动校验并写入。

用法：
    python set_token.py "MTc5NzE3ODU1ODpXNXI3dkxDU1UxUW5UU0E4Om..."
    python set_token.py ddf58305b02e4b5baadf46f17dd5b9b6
"""
import base64
import json
import os
import sys

import cezone

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

CFG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def extract_token(raw):
    raw = (raw or "").strip().strip("'\"")
    # 已经是 32 位十六进制，直接当 token
    if len(raw) == 32 and all(c in "0123456789abcdef" for c in raw.lower()):
        return raw, None
    # 否则当 Authorization 解出来，取最后一段
    try:
        text = base64.b64decode(raw).decode()
        parts = text.split(":")
        if len(parts) == 4:
            return parts[3], parts[0]
    except Exception:
        pass
    return None, None


def main():
    if len(sys.argv) < 2:
        print("用法: python set_token.py \"<Authorization 整串或是 32 位 token>\"")
        return 1

    token, ts = extract_token(sys.argv[1])
    if not token:
        print("解析失败：不像 Authorization，也不像 32 位 token")
        return 1

    import datetime
    if ts:
        print("该 Authorization 生成于:", datetime.datetime.fromtimestamp(int(ts)))

    # 先验证能不能用
    st, data = cezone.post_json(
        "/activity/activity/page/for_sign/%s/class/%s"
        % (cezone.STUDENT_USER_ID, cezone.CLASS_ID),
        {"page": 1, "rows": 3}, {}, token=token)
    ok = st == 200 and isinstance(data, dict)
    print("验证:", "通过 ✓" if ok else "失败 ✗ (status=%s)" % st)
    if not ok:
        print("没有写入配置，请重新抓一次")
        return 2

    cfg = json.load(open(CFG_PATH, encoding="utf-8"))
    cfg["token"] = token
    json.dump(cfg, open(CFG_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("已写入 config.json，采集器会在 60 秒内自动加载（无需重启）")

    # 记录 token 抓取时间，用于到期预警
    import store
    store.init()
    if ts:
        store.meta_set("token_ts", ts)
    store.meta_set("token_warned_for", "")
    if ts:
        import datetime as _dt
        exp = _dt.datetime.fromtimestamp(int(ts)) + _dt.timedelta(hours=15.5)
        print("预计失效时间（按 15.5 小时估）:", exp.strftime("%m-%d %H:%M"))
    total = data.get("total")
    print("当前可报名活动数:", total)
    return 0


if __name__ == "__main__":
    sys.exit(main())