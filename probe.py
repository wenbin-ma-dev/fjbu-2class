# -*- coding: utf-8 -*-
"""
probe.py —— 第 1 步：接口取证工具（零依赖，仅标准库）

用法：
    python probe.py "https://apph5.5idream.net/xxxx"          # 扒接口清单
    python probe.py "https://..." --grep login               # 搜某关键词的调用上下文
    python probe.py --local D:\\DSH1\\_recon\\chunks           # 分析已下载的 js 目录

做三件事：
 1. 抓入口页，把页面引用的 js 全部下来（同源，最多 MAX_FILES 个）
 2. 从 js 里提取所有 "字符串 + 基地址常量" 形式的接口路径，按前缀归类
 3. 挑出和 登录/活动/列表/报名 相关的候选，打印出来

到梦空间系 H5 的写法是 request(data, "/xxx/yyy", "/apih5", headers)，
所以重点看第二、三个参数。别的厂商多半是 axios baseURL + "/api/..."，
两种都能被下面的正则覆盖。
"""
from __future__ import print_function

import io
import os
import re
import sys
import json
import argparse
import collections
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
MAX_FILES = 400
TIMEOUT = 30

# 到梦空间： request(data, "/path", "/apih5", headers)
RE_PREFIX_STYLE = re.compile(
    r"""["'`](/[A-Za-z0-9_\-/.{}]{2,80})["'`]\s*,\s*["'`](/[A-Za-z0-9_\-]{2,20})["'`]""")
# axios / fetch 常见： url: "/api/xxx"  或  request("/api/xxx")
RE_QUOTED_PATH = re.compile(r"""["'`](/(?:api|apih5|h5|wx|app|activity|school|user|login)[A-Za-z0-9_\-/.]{2,80})["'`]""")
# 绝对地址
RE_ABS = re.compile(r"""https?://[A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_\-/.]*)?""")

KEYWORDS = ("login", "signin", "auth", "token", "activity", "act", "list", "page",
            "apply", "sign", "enroll", "school", "campus", "user", "wx", "oauth")


def log(*a):
    print(*a)


def http_get(url, referer=None):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "*/*",
        "Referer": referer or url,
    })
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read(), r.geturl()


def resolve(base, ref):
    return urllib.parse.urljoin(base, ref)


def parse_refs(html, base):
    refs = []
    # 兼容 webpack 的「无引号属性」写法： <script src=/wechat/static/js/app.xxx.js>
    for m in re.finditer(r"""(?:src|href)\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s>]+))""", html, re.I):
        u = m.group(1) or m.group(2) or m.group(3) or ""
        if ".js" in u or "/assets/" in u:
            refs.append(resolve(base, u))
    # vite 动态 import 的裸字符串 ./xxx.js
    for m in re.finditer(r"""["'](\./[A-Za-z0-9_\-./]+\.js)["']""", html):
        refs.append(resolve(base, m.group(1)))
    return list(dict.fromkeys(refs))


def crawl(entry, workdir):
    os.makedirs(workdir, exist_ok=True)
    raw, final = http_get(entry)
    html = raw.decode("utf-8", "ignore")
    open(os.path.join(workdir, "entry.html"), "w", encoding="utf-8").write(html)
    log("[1/3] 入口: %s  (%d bytes, 落地 %s)" % (entry, len(raw), final))

    origin = "{0.scheme}://{0.netloc}".format(urllib.parse.urlparse(final))
    queue = parse_refs(html, final)
    seen, saved = set(), []

    def fetch(u):
        if u in seen:
            return None
        seen.add(u)
        try:
            data, _ = http_get(u, final)
        except Exception as e:
            return None
        name = u.split("/")[-1].split("?")[0] or ("chunk_%d.js" % len(seen))
        name = re.sub(r"[^A-Za-z0-9_.\-]", "_", name)
        p = os.path.join(workdir, name)
        if not os.path.exists(p):
            with open(p, "wb") as f:
                f.write(data)
        return p

    with ThreadPoolExecutor(max_workers=16) as pool:
        while queue and len(seen) < MAX_FILES:
            batch, queue = queue[:64], queue[64:]
            for p in pool.map(fetch, batch):
                if p:
                    saved.append(p)
            # 从新下的 js 里继续找 chunk 引用（同源）
            new = []
            for p in saved[-64:]:
                try:
                    s = open(p, encoding="utf-8", errors="ignore").read()
                except Exception:
                    continue
                for m in re.finditer(r"""["'](\./[A-Za-z0-9_\-./]+\.js)["']""", s):
                    u = resolve(origin + "/assets/", m.group(1))
                    if u.startswith(origin) and u not in seen:
                        new.append(u)
            queue.extend(list(dict.fromkeys(new)))
    log("[2/3] 已抓取 js: %d 个 -> %s" % (len(saved), workdir))
    return saved, final


def extract(saved):
    hits = collections.Counter()
    callers = collections.defaultdict(set)
    prefixed = set()          # 已被「路径 + 前缀」形式收录的，不再重复登记为裸路径
    for p in saved:
        try:
            s = open(p, encoding="utf-8", errors="ignore").read()
        except Exception:
            continue
        for m in RE_PREFIX_STYLE.finditer(s):
            key = (m.group(2), m.group(1))
            hits[key] += 1
            callers[key].add(os.path.basename(p))
            prefixed.add(m.group(1))
        for m in RE_QUOTED_PATH.finditer(s):
            if m.group(1) in prefixed:
                continue
            hits[("?", m.group(1))] += 1
            callers[("?", m.group(1))].add(os.path.basename(p))
    return hits, callers


def report(hits, callers):
    log("[3/3] 候选接口 %d 条：" % len(hits))
    rows = []
    for (prefix, path), n in hits.items():
        score = sum(1 for k in KEYWORDS if k in path.lower())
        rows.append((score, n, prefix, path))
    rows.sort(key=lambda x: (-x[0], -x[1]))
    log("")
    log("%-3s %-6s %-8s %s" % ("★", "次数", "前缀", "路径"))
    log("-" * 78)
    for score, n, prefix, path in rows:
        star = "★" if score >= 2 else ("·" if score == 1 else " ")
        log("%-3s %-6d %-8s %s" % (star, n, prefix, path))
    log("")
    log("重点看带 ★ 的：登录(login/auth/token)、活动列表(activity/list/page)、报名(apply/enroll/sign)")
    return rows


def grep(workdir, kw):
    log("=== 关键词 %r 的调用上下文 ===" % kw)
    shown = 0
    for fn in sorted(os.listdir(workdir)):
        if not fn.endswith(".js"):
            continue
        s = open(os.path.join(workdir, fn), encoding="utf-8", errors="ignore").read()
        for m in re.finditer(re.escape(kw), s, re.I):
            print("--- %s @%d" % (fn, m.start()))
            print(s[max(0, m.start() - 300):m.start() + 300].replace("\n", " "))
            shown += 1
            if shown >= 12:
                return
    if not shown:
        log("没找到")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("entry", nargs="?")
    ap.add_argument("--local", help="直接分析已有 js 目录")
    ap.add_argument("--grep", help="在已下载 js 中搜关键词上下文")
    ap.add_argument("--workdir", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "_probe"))
    a = ap.parse_args()

    if a.local:
        saved = [os.path.join(a.local, f) for f in os.listdir(a.local) if f.endswith(".js")]
        if a.grep:
            return grep(a.local, a.grep)
        hits, callers = extract(saved)
        return report(hits, callers)

    if a.grep:
        return grep(a.workdir, a.grep)

    if not a.entry:
        ap.error("需要入口 URL，或用 --local 指定 js 目录")

    saved, final = crawl(a.entry, a.workdir)
    if a.grep:
        return grep(a.workdir, a.grep)
    hits, callers = extract(saved)
    report(hits, callers)


if __name__ == "__main__":
    main()