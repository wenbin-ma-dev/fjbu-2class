# -*- coding: utf-8 -*-
"""本地四校面板（青春校园风）：python panel.py  →  http://127.0.0.1:8765"""
import datetime
import json
import os
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import store

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

PORT = 8765
CST = datetime.timezone(datetime.timedelta(hours=8))

CAMPUSES = ["连江", "马尾", "鼓楼", "仓山", "未标注"]
CAMPUS_COLOR = {
    "连江": "#00b894", "马尾": "#ff7a45", "鼓楼": "#7c5cff",
    "仓山": "#2f80ed", "未标注": "#94a3b8",
}
STATE = {1: "待审核", 3: "待报名", 4: "报名中", 5: "待开展", 6: "进行中", 7: "已结束"}
STATE_STYLE = {           # 浅底 + 深字，青春感的糖果色
    1: ("#f1f5f9", "#64748b"),
    3: ("#fff1e0", "#c2410c"),
    4: ("#e3f9ee", "#047857"),
    5: ("#e7f0ff", "#1d4ed8"),
    6: ("#efe9ff", "#5b21b6"),
    7: ("#f1f5f9", "#94a3b8"),
}
ENDED = 7


def parse(iso):
    if not iso:
        return None
    try:
        return datetime.datetime.strptime(
            iso.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(CST)
    except Exception:
        return None


def fmt(iso):
    dt = parse(iso)
    return dt.strftime("%m-%d %H:%M") if dt else "-"


def countdown(iso):
    dt = parse(iso)
    if not dt:
        return ""
    delta = (dt - datetime.datetime.now(CST)).total_seconds()
    if delta < 0:
        return ""
    if delta < 3600:
        return "%d 分钟后" % max(1, int(delta // 60))
    if delta < 86400:
        return "%d 小时后" % int(delta // 3600)
    return "%d 天后" % int(delta // 86400)


def to_card(row):
    st_bg, st_fg = STATE_STYLE.get(row["progress"], ("#f1f5f9", "#64748b"))
    seen = parse(row["first_seen"] + "+00:00") if row["first_seen"] else None
    is_new = bool(seen and (datetime.datetime.now(CST) - seen).total_seconds() < 86400)
    camps = [c for c in (row["campus"] or "").split(",") if c]
    return {
        "id": row["id"], "name": row["name"], "addr": row["addr"] or "-",
        "campus": camps[0] if camps else "未标注",
        "campuses": camps,
        "color": CAMPUS_COLOR.get(camps[0] if camps else "未标注", "#94a3b8"),
        "sponsor": row["sponsor"] or "", "dept": row["department"] or "",
        "cate": row["small_cate"] or row["big_cate"] or "",
        "progress": row["progress"],
        "state": STATE.get(row["progress"], str(row["progress"])),
        "st_bg": st_bg, "st_fg": st_fg,
        "sign_begin": fmt(row["sign_begin"]), "sign_end": fmt(row["sign_end"]),
        "sign_countdown": countdown(row["sign_begin"]),
        "act_begin": fmt(row["act_begin"]), "is_new": is_new,
        "campus_from": row["campus_from"],
        "num": row["sign_up_num"], "limit": row["sign_up_limit"],
    }


def query(campus=None, include_ended=False):
    store.init()
    sql = "SELECT * FROM activities"
    cond, args = [], []
    if not include_ended:
        cond.append("progress != ?")
        args.append(ENDED)
    if campus and campus != "全部":
        cond.append("campus LIKE ?")
        args.append("%" + campus + "%")
    if cond:
        sql += " WHERE " + " AND ".join(cond)
    sql += " ORDER BY sign_begin DESC"
    with store.conn() as c:
        rows = c.execute(sql, args).fetchall()
    return [to_card(r) for r in rows]


def stats():
    store.init()
    with store.conn() as c:
        total = c.execute("SELECT COUNT(*) FROM activities WHERE progress != ?", (ENDED,)).fetchone()[0]
        pending = c.execute("SELECT COUNT(*) FROM activities WHERE progress = 3").fetchone()[0]
        running = c.execute("SELECT COUNT(*) FROM activities WHERE progress = 4").fetchone()[0]
        rows = c.execute("SELECT campus FROM activities WHERE progress != ?", (ENDED,)).fetchall()
    by = {}
    for r in rows:
        for cam in (r["campus"] or "未标注").split(","):
            by[cam] = by.get(cam, 0) + 1
    return {"total": total, "pending": pending, "running": running, "by_campus": by}


PAGE = r"""<!doctype html>
<html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>福商二课雷达</title>
<style>
:root{
  --ink:#1e2430; --dim:#7c8798; --line:rgba(30,36,48,.07);
  --card:#fff; --accent:#00b894; --hot:#ff7a45;
}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{
  margin:0;color:var(--ink);min-height:100vh;
  font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  background:
    radial-gradient(900px 500px at 12% -10%, #e6fff7 0%, transparent 60%),
    radial-gradient(800px 460px at 92% 0%, #fff0e6 0%, transparent 55%),
    radial-gradient(700px 500px at 50% 110%, #eef3ff 0%, transparent 60%),
    #fbfcfe;
}
.wrap{max-width:1120px;margin:0 auto;padding:0 18px}

/* ---------- header ---------- */
header{padding:36px 0 8px}
.brand{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.logo{width:44px;height:44px;border-radius:14px;display:grid;place-items:center;font-size:22px;
  background:linear-gradient(135deg,#00d6a3,#0aa2ff);box-shadow:0 8px 20px rgba(10,162,255,.28)}
h1{margin:0;font-size:23px;letter-spacing:.4px;font-weight:800;
  background:linear-gradient(95deg,#0aa2ff,#00d6a3 55%,#ff9a3d);
  -webkit-background-clip:text;background-clip:text;color:transparent}
.tagline{color:var(--dim);font-size:13px;margin-top:2px}

.hero{display:flex;gap:10px;margin:20px 0 4px;flex-wrap:wrap}
.pill{background:#fff;border:1px solid var(--line);border-radius:16px;padding:11px 16px;
  box-shadow:0 6px 22px rgba(31,41,55,.05);min-width:104px}
.pill .k{font-size:11.5px;color:var(--dim);letter-spacing:.5px}
.pill .v{font-size:21px;font-weight:800;line-height:1.25}
.pill.hot .v{color:#ef6c1a}
.pill.go .v{color:#0a9e6e}

/* ---------- tabs ---------- */
.tabs{display:flex;gap:8px;margin:22px 0 0;overflow-x:auto;padding-bottom:4px;scrollbar-width:none}
.tabs::-webkit-scrollbar{display:none}
.tab{flex:0 0 auto;display:flex;align-items:center;gap:7px;padding:9px 17px;border-radius:99px;
  background:#fff;border:1px solid var(--line);color:#5b6678;font-size:14px;font-weight:600;
  cursor:pointer;transition:.18s;box-shadow:0 2px 10px rgba(31,41,55,.03)}
.tab:hover{transform:translateY(-1px);box-shadow:0 6px 18px rgba(31,41,55,.07)}
.tab.on{color:#fff;border-color:transparent;
  background:linear-gradient(120deg,#00c9a7,#0aa2ff);box-shadow:0 8px 20px rgba(10,162,255,.28)}
.tab .dot{width:7px;height:7px;border-radius:99px}
.tab.on .dot{background:#fff}
.tab .n{font-size:12px;opacity:.75;font-weight:700}

/* ---------- filters ---------- */
.filters{display:flex;gap:8px;align-items:center;margin:14px 0 20px;flex-wrap:wrap}
.chip{font-size:13px;padding:6px 13px;border-radius:99px;background:#fff;border:1px solid var(--line);
  color:#67707f;cursor:pointer;transition:.15s;font-weight:500}
.chip:hover{border-color:#c9d3e0}
.chip.on{background:#1e2430;color:#fff;border-color:#1e2430}
.ghost{margin-left:auto;font-size:12.5px;color:var(--dim);display:flex;align-items:center;gap:6px;
  cursor:pointer;user-select:none}
.ghost input{accent-color:#0aa2ff}

/* ---------- cards ---------- */
main{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));
  padding-bottom:70px}
.card{position:relative;background:var(--card);border:1px solid var(--line);border-radius:20px;
  padding:17px 17px 15px 20px;overflow:hidden;
  box-shadow:0 4px 18px rgba(31,41,55,.045);transition:.2s}
.card::before{content:"";position:absolute;left:0;top:14px;bottom:14px;width:4px;
  border-radius:0 4px 4px 0;background:var(--c)}
.card:hover{transform:translateY(-2px);box-shadow:0 14px 34px rgba(31,41,55,.10)}
.head{display:flex;align-items:center;gap:8px;margin-bottom:9px;flex-wrap:wrap}
.ctag{font-size:11.5px;font-weight:700;padding:3px 9px;border-radius:8px;
  color:#fff;background:var(--c)}
.stag{font-size:11.5px;font-weight:700;padding:3px 10px;border-radius:99px;
  background:var(--bg);color:var(--fg)}
.new{font-size:10.5px;font-weight:800;letter-spacing:.6px;padding:3px 8px;border-radius:99px;
  color:#fff;background:linear-gradient(100deg,#ff6b6b,#ff9f43);
  animation:pulse 1.8s ease-in-out infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.55}}
.name{font-size:16px;font-weight:700;line-height:1.42;margin:0 0 10px;
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.meta{display:grid;gap:6px;font-size:12.8px;color:var(--dim)}
.meta div{display:flex;gap:7px;align-items:flex-start}
.meta .ico{flex:0 0 16px;text-align:center;opacity:.85}
.meta b{color:#3d4657;font-weight:600}
.cd{display:inline-block;font-size:11.5px;font-weight:800;color:#c2410c;
  background:#fff3e6;border-radius:7px;padding:1px 7px;margin-left:5px}
.cate{margin-top:11px;padding-top:10px;border-top:1px dashed var(--line);
  font-size:11.5px;color:#9aa4b2;display:flex;justify-content:space-between;
  align-items:center;gap:8px}
.copy{flex:0 0 auto;border:1px solid var(--line);background:#f8fafc;color:#4b5563;
  font-size:11.5px;font-weight:600;padding:4px 10px;border-radius:8px;cursor:pointer;
  transition:.15s;font-family:inherit}
.copy:hover{background:#eef4ff;border-color:#c7dbff;color:#1d4ed8}
.copy.done{background:#e7f8ef;border-color:#bfe8d2;color:#0a9e6e}
.full{display:inline-block;font-size:11px;font-weight:800;color:#b91c1c;
  background:#fee2e2;border-radius:6px;padding:0 6px;margin-left:6px}

.empty{grid-column:1/-1;text-align:center;padding:70px 0;color:#a9b2bf}
.empty .big{font-size:44px;margin-bottom:10px}
footer{position:fixed;left:0;right:0;bottom:0;background:rgba(251,252,254,.86);
  backdrop-filter:blur(12px);border-top:1px solid var(--line);
  color:#8b95a5;font-size:12px;text-align:center;padding:9px}
footer b{color:#5b6678}
@media(max-width:520px){
  h1{font-size:20px} .hero{gap:8px} .pill{flex:1;min-width:0;padding:9px 12px}
  .pill .v{font-size:18px} main{grid-template-columns:1fr}
}
</style></head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <div class="logo">🎓</div>
      <div>
        <h1>福商二课雷达</h1>
        <div class="tagline">活动一发布，立刻告诉你 · 只提醒不代抢</div>
      </div>
    </div>
    <div class="hero" id="hero"></div>
  </header>

  <div class="tabs" id="tabs"></div>

  <div class="filters">
    <div class="chip on" data-s="all">全部状态</div>
    <div class="chip" data-s="3">待报名</div>
    <div class="chip" data-s="4">报名中</div>
    <div class="chip" data-s="5">待开展</div>
    <label class="ghost"><input type="checkbox" id="showEnded"> 显示已结束</label>
  </div>

  <main id="list"></main>
</div>
<footer>每 30 秒自动刷新 · 上次 <b id="ts">--:--</b></footer>

<script>
const CAMPUS_COLOR = {"连江":"#00b894","马尾":"#ff7a45","鼓楼":"#7c5cff","仓山":"#2f80ed","未标注":"#94a3b8"};
let CAMPUS="全部", STATE_F="all", SHOW_ENDED=false, DATA=[], STAT={};

const esc = s => (s||"").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

function hero(){
  const items=[["活动总数",STAT.total||0,""],["待报名",STAT.pending||0,"hot"],["报名中",STAT.running||0,"go"]];
  document.getElementById("hero").innerHTML = items.map(([k,v,cls])=>
    `<div class="pill ${cls}"><div class="k">${k}</div><div class="v">${v}</div></div>`).join("");
}

function tabs(){
  const list=["全部","连江","马尾","鼓楼","仓山"];
  document.getElementById("tabs").innerHTML = list.map(t=>{
    const n = t==="全部" ? (STAT.total||0) : ((STAT.by_campus||{})[t]||0);
    const dot = t==="全部" ? "" : `<span class="dot" style="background:${CAMPUS_COLOR[t]};opacity:${t===CAMPUS?1:.9}"></span>`;
    return `<div class="tab ${t===CAMPUS?"on":""}" data-t="${t}">${dot}${t}<span class="n">${n}</span></div>`;
  }).join("");
  document.querySelectorAll(".tab").forEach(el=>el.onclick=()=>{CAMPUS=el.dataset.t;render();});
}

function visible(){
  return DATA.filter(d=>{
    if(CAMPUS!=="全部" && !(d.campuses||[d.campus]).includes(CAMPUS)) return false;
    if(STATE_F!=="all" && String(d.progress)!==STATE_F) return false;
    if(!SHOW_ENDED && d.progress===7) return false;
    return true;
  });
}

function card(d){
  const cd = d.sign_countdown ? `<span class="cd">${d.sign_countdown}后开始</span>` : "";
  const nw = d.is_new ? `<span class="new">NEW</span>` : "";
  const who = d.dept || d.sponsor || "—";
  let quota = "";
  if(d.limit){
    const full = (d.num||0) >= d.limit;
    quota = `<div><span class="ico">🎟</span><span>名额 <b>${d.num||0}/${d.limit}</b>
      ${full?`<span class="full">已满</span>`:""}</span></div>`;
  }else if(d.num){
    quota = `<div><span class="ico">🎟</span><span>已报名 <b>${d.num}</b> 人</span></div>`;
  }
  const chips = (d.campuses && d.campuses.length ? d.campuses : [d.campus])
    .map(c=>`<span class="ctag" style="--c:${CAMPUS_COLOR[c]||"#94a3b8"}">${c}</span>`).join("");
  return `<div class="card" style="--c:${d.color}">
    <div class="head">
      ${chips}
      <span class="stag" style="--bg:${d.st_bg};--fg:${d.st_fg}">${d.state}</span>
      ${nw}
    </div>
    <div class="name">${esc(d.name)}</div>
    <div class="meta">
      <div><span class="ico">📍</span><span>${esc(d.addr)}</span></div>
      <div><span class="ico">🗓</span><span>报名 <b>${d.sign_begin}</b> → ${d.sign_end}${cd}</span></div>
      ${quota}
      <div><span class="ico">🏫</span><span>${esc(who)}</span></div>
    </div>
    <div class="cate">
      <span>${esc(d.cate)}</span>
      <button class="copy" data-id="${d.id}">复制链接</button>
    </div>
  </div>`;
}

const DETAIL = id => "https://wx.cezone.cn/wechat/?sessionid=#/fjsxy/stdnt/detail/1/" + id;

async function copyLink(btn){
  const url = DETAIL(btn.dataset.id);
  try{
    if(navigator.clipboard && window.isSecureContext){
      await navigator.clipboard.writeText(url);
    }else{
      const t=document.createElement("textarea");
      t.value=url; t.style.position="fixed"; t.style.opacity="0";
      document.body.appendChild(t); t.select(); document.execCommand("copy");
      document.body.removeChild(t);
    }
    const old=btn.textContent; btn.textContent="已复制"; btn.classList.add("done");
    setTimeout(()=>{btn.textContent=old; btn.classList.remove("done");}, 1400);
  }catch(e){
    prompt("复制失败，手动复制：", url);
  }
}

function render(){
  hero(); tabs();
  const rows = visible();
  const box = document.getElementById("list");
  if(!rows.length){
    box.innerHTML = `<div class="empty"><div class="big">🌱</div>
      这个筛选下还没有活动<br><span style="font-size:13px">等学校发布后会自动出现</span></div>`;
    return;
  }
  box.innerHTML = rows.map(card).join("");
  box.querySelectorAll(".copy").forEach(b=>b.onclick=()=>copyLink(b));
}

async function load(){
  try{
    const [a,s] = await Promise.all([
      fetch("/api/activities?include_ended=1").then(r=>r.json()),
      fetch("/api/stats").then(r=>r.json())]);
    DATA=a; STAT=s; render();
    document.getElementById("ts").textContent = new Date().toLocaleTimeString("zh-CN");
  }catch(e){
    document.getElementById("ts").textContent = "接口异常";
    console.error(e);
  }
}

document.querySelectorAll(".chip").forEach(el=>el.onclick=()=>{
  document.querySelectorAll(".chip").forEach(x=>x.classList.remove("on"));
  el.classList.add("on"); STATE_F = el.dataset.s; render();
});
document.getElementById("showEnded").onchange = e => { SHOW_ENDED = e.target.checked; render(); };

load(); setInterval(load, 30000);
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        raw = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(u.query)
        if u.path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if u.path == "/api/stats":
            return self._send(200, json.dumps(stats(), ensure_ascii=False))
        if u.path == "/api/activities":
            camp = (qs.get("campus") or ["全部"])[0]
            inc = (qs.get("include_ended") or ["0"])[0] == "1"
            return self._send(200, json.dumps(query(camp, inc), ensure_ascii=False))
        return self._send(404, "{}")


class Server(ThreadingHTTPServer):
    """跳过 socketserver 的 getfqdn()——某些 Windows 主机名不是合法 UTF-8，会直接崩。"""

    daemon_threads = True

    def server_bind(self):
        import socketserver
        socketserver.TCPServer.server_bind(self)
        self.server_name = "127.0.0.1"
        self.server_port = self.server_address[1]


if __name__ == "__main__":
    store.init()
    print("面板已启动: http://127.0.0.1:%d" % PORT)
    Server(("127.0.0.1", PORT), Handler).serve_forever()