# -*- coding: utf-8 -*-
"""cezone 二课 API 客户端：复现前端签名，用捕获的 token 发请求。

签名（完全还原自前端）：
    sign = md5(SALT + full_url_without_query + ts + rnd)
    Authorization = base64( f"{ts}:{rnd}:{sign}:{token}" )
"""
import base64, hashlib, json, os, random, string, sys, time
import urllib.request, urllib.parse, urllib.error

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SALT = "rndAgtFzYJpyKlRY"
BASE = "https://wxms.cezone.cn"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/144.0.0.0 Safari/537.36 NetType/WIFI MicroMessenger/7.0.20.1781(0x6700143B) "
      "WindowsWechat(0x63090a13) UnifiedPCWindowsWechat(0xf254210b) XWEB/26318 Flue")

_DEFAULTS = {
    "token": "",
    "userId": "",
    "schoolId": "",
    "classId": "0",
    "rows": 50,
    "poll_seconds": 60,
}
_CFG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def _load_cfg():
    cfg = dict(_DEFAULTS)
    try:
        with open(_CFG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    for k in ("token", "userId", "schoolId"):
        if not cfg.get(k):
            print("[警告] config.json 缺少 %s，请求大概率 401" % k)
    return cfg


CFG = _load_cfg()
TOKEN = CFG["token"]
STUDENT_USER_ID = CFG["userId"]
SCHOOL_ID = CFG["schoolId"]
CLASS_ID = str(CFG.get("classId") or "0")
ROWS = int(CFG["rows"])
POLL_SECONDS = int(CFG["poll_seconds"])


class AuthError(Exception):
    """401/408：token 失效或网关拒绝，需要重新抓包。"""

    def __init__(self, status, path=""):
        self.status = status
        self.path = path
        super().__init__("授权失效 status=%s path=%s" % (status, path))


AUTH_CODES = (401, 408)


def _check(st, path):
    if st in AUTH_CODES:
        raise AuthError(st, path)


def _rnd(n=16):
    return "".join(random.choice(string.ascii_letters + string.digits) for _ in range(n))


def auth_header(full_url, token=TOKEN):
    ts = int(time.time())
    r = _rnd()
    sign = hashlib.md5((SALT + full_url.split("?")[0] + str(ts) + r).encode()).hexdigest()
    val = "%d:%s:%s:%s" % (ts, r, sign, token)
    return base64.b64encode(val.encode()).decode()


def get(path, params=None, token=TOKEN, timeout=25):
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Origin": "https://wx.cezone.cn",
        "Referer": "https://wx.cezone.cn/",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Authorization": auth_header(url, token),
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return r.status, body
    except urllib.error.HTTPError as e:
        _check(e.code, path)
        return e.code, e.read()
    except Exception as e:
        return None, repr(e).encode()


def get_json(path, params=None, token=TOKEN):
    st, body = get(path, params, token)
    txt = body.decode("utf-8", "ignore")
    try:
        return st, json.loads(txt)
    except Exception:
        return st, txt


def post(path, params=None, body=None, token=TOKEN, timeout=25):
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(body if body is not None else {}).encode()
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://wx.cezone.cn",
        "Referer": "https://wx.cezone.cn/",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Authorization": auth_header(url, token),
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        _check(e.code, path)
        return e.code, e.read()
    except Exception as e:
        return None, repr(e).encode()


def post_json(path, params=None, body=None, token=TOKEN):
    st, raw = post(path, params, body, token)
    txt = raw.decode("utf-8", "ignore")
    try:
        return st, json.loads(txt)
    except Exception:
        return st, txt


if __name__ == "__main__":
    st, data = get_json("/activity/activity_cate/selectable", {"schoolId": SCHOOL_ID})
    print("status =", st)
    print(json.dumps(data, ensure_ascii=False, indent=2)[:1500])