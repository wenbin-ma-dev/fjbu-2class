# -*- coding: utf-8 -*-
"""推送：PushPlus（微信）/ Server酱 / 邮件 / 本地响铃。

config.json 里配哪个就走哪个，都空则只响铃 + 控制台打印。
"""
import json
import os
import smtplib
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from email.mime.text import MIMEText
from email.header import Header

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
FAIL_LOG = os.path.join(HERE, "notify.log")


def _fail(channel, detail):
    """推送失败原因落盘——pythonw 没有控制台，只能写文件。"""
    line = "[%s] %s | %s" % (
        time.strftime("%m-%d %H:%M:%S"), channel, str(detail).replace("\n", " ")[:300])
    print(line)
    try:
        with open(FAIL_LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def cfg():
    try:
        with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _post_json(url, payload, timeout=15):
    data = json.dumps(payload, ensure_ascii=False).encode()
    req = urllib.request.Request(url, data=data, headers={
        "Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def pushplus(token, title, html):
    body = _post_json("https://www.pushplus.plus/send", {
        "token": token, "title": title, "content": html, "template": "html"})
    ok = '"code":200' in body.replace(" ", "")
    return ok, body[:200]


def serverchan(key, title, desp):
    url = "https://sctapi.ftqq.com/%s.send" % key
    data = urllib.parse.urlencode({"title": title, "desp": desp}).encode()
    req = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(req, timeout=15) as r:
        return True, r.read().decode("utf-8", "ignore")[:200]


def email(c, title, html):
    msg = MIMEText(html, "html", "utf-8")
    msg["Subject"] = Header(title, "utf-8")
    msg["From"] = c["smtp_user"]
    msg["To"] = c.get("smtp_to") or c["smtp_user"]
    host = c.get("smtp_host", "smtp.qq.com")
    port = int(c.get("smtp_port", 465))
    s = smtplib.SMTP_SSL(host, port, timeout=20)
    s.login(c["smtp_user"], c["smtp_pass"])
    s.sendmail(c["smtp_user"], [msg["To"]], msg.as_string())
    s.quit()
    return True, "smtp ok"


def popup(title, text):
    """Windows 右下角气泡通知（尽力而为，失败不影响主流程）。"""
    if os.name != "nt":
        return
    ps = (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "Add-Type -AssemblyName System.Drawing;"
        "$n=New-Object System.Windows.Forms.NotifyIcon;"
        "$n.Icon=[System.Drawing.SystemIcons]::Information;"
        "$n.Visible=$true;"
        "$n.ShowBalloonTip(8000,%s,%s,[System.Windows.Forms.ToolTipIcon]::Info);"
        "Start-Sleep -Seconds 9;$n.Dispose()"
    ) % (_ps_quote(title), _ps_quote(text))
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden",
                          "-Command", ps],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def _ps_quote(s):
    return "'" + str(s).replace("'", "''") + "'"


def beep():
    """本地提示音：Windows 下响两声。"""
    try:
        if os.name == "nt":
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
            winsound.Beep(880, 160)
            winsound.Beep(1180, 220)
        else:
            sys.stdout.write("\a")
    except Exception:
        pass


def render(new_items):
    """把新增活动拼成一段 HTML，按校区分组。"""
    groups = {}
    for a in new_items:
        groups.setdefault(a["campus"], []).append(a)

    parts = []
    for campus in ("连江", "马尾", "鼓楼", "仓山", "未标注"):
        items = groups.get(campus)
        if not items:
            continue
        parts.append("<h3 style='margin:14px 0 6px;color:#0a9e6e'>%s校区（%d）</h3>"
                     % (campus, len(items)))
        for a in items:
            parts.append(
                "<div style='padding:10px 12px;margin:8px 0;border-left:3px solid #0aa2ff;"
                "background:#f7fafc;border-radius:6px'>"
                "<div style='font-weight:600;font-size:15px'>%s</div>"
                "<div style='color:#667;font-size:13px;margin-top:4px'>"
                "📍 %s<br>🗓 报名 %s → %s<br>🏫 %s</div></div>"
                % (a["name"], a["addr"], a["sign_begin"], a["sign_end"],
                   a["dept"] or a["sponsor"] or "-"))
    return "".join(parts)


def alert(title, text):
    """系统级告警：token 过期之类，要求必须送达。"""
    c = cfg()
    html = ("<div style='padding:12px;border-left:4px solid #e11d48;background:#fff1f2;"
            "border-radius:6px'><b style='color:#be123c'>%s</b><div style='margin-top:8px;"
            "color:#3f3f46;font-size:14px;line-height:1.7'>%s</div></div>") % (
        title.replace("<", "&lt;"), text.replace("\n", "<br>"))
    if c.get("pushplus_token"):
        try:
            ok, info = pushplus(c["pushplus_token"], "⚠ " + title, html)
            if ok:
                return True, "pushplus"
            _fail("pushplus-alert", info)
        except Exception as e:
            _fail("pushplus-alert", repr(e))
    if c.get("serverchan_key"):
        try:
            serverchan(c["serverchan_key"], "⚠ " + title, text)
            return True, "serverchan"
        except Exception as e:
            _fail("serverchan-alert", repr(e))
    if c.get("smtp_user") and c.get("smtp_pass"):
        try:
            email(c, "⚠ " + title, html)
            return True, "email"
        except Exception as e:
            _fail("email-alert", repr(e))
    beep()
    popup("⚠ " + title, text)
    print("[告警]", title, "|", text.replace("\n", " / "))
    return False, "local"


def send_raw(title, text):
    """发送纯文本内容（换行转 <br>），用于定时播报。"""
    c = cfg()
    html = ("<div style='font-size:14px;line-height:1.8'>%s</div>"
            % text.replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>"))
    if c.get("pushplus_token"):
        try:
            ok, info = pushplus(c["pushplus_token"], title, html)
            if ok:
                return True, "pushplus"
            _fail("pushplus-digest", info)
        except Exception as e:
            _fail("pushplus-digest", repr(e))
    if c.get("serverchan_key"):
        try:
            serverchan(c["serverchan_key"], title, text)
            return True, "serverchan"
        except Exception as e:
            _fail("serverchan-digest", repr(e))
    if c.get("smtp_user") and c.get("smtp_pass"):
        try:
            email(c, title, html)
            return True, "email"
        except Exception as e:
            _fail("email-digest", repr(e))
    beep()
    print("\n" + "=" * 50)
    print(title)
    print(text)
    print("=" * 50)
    return False, "local"


def send(new_items):
    """推送一批新增活动。返回 (是否推送成功, 渠道)。"""
    if not new_items:
        return False, "none"
    c = cfg()
    title = "二课新活动 · %d 条（%s）" % (
        len(new_items), "、".join(sorted({a["campus"] for a in new_items})))
    html = render(new_items)

    if c.get("pushplus_token"):
        try:
            ok, info = pushplus(c["pushplus_token"], title, html)
            if ok:
                return True, "pushplus"
            _fail("pushplus", info)
        except Exception as e:
            _fail("pushplus", repr(e))

    if c.get("serverchan_key"):
        try:
            serverchan(c["serverchan_key"], title, html)
            return True, "serverchan"
        except Exception as e:
            _fail("serverchan", repr(e))

    if c.get("smtp_user") and c.get("smtp_pass"):
        try:
            email(c, title, html)
            return True, "email"
        except Exception as e:
            _fail("email", repr(e))

    beep()
    popup(title, "\n".join("%s｜%s｜报名 %s" % (a["campus"], a["name"], a["sign_begin"])
                           for a in new_items[:4]))
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)
    for a in new_items:
        print("  [%s] %s | %s | 报名 %s" % (a["campus"], a["name"], a["addr"], a["sign_begin"]))
    return False, "local"


if __name__ == "__main__":
    c = cfg()
    print("pushplus_token:", "已配置" if c.get("pushplus_token") else "未配置")
    print("serverchan_key:", "已配置" if c.get("serverchan_key") else "未配置")
    print("email:", "已配置" if c.get("smtp_user") else "未配置")
    beep()
    print("响铃测试完成")