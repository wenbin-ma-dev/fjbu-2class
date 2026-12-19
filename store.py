# -*- coding: utf-8 -*-
"""SQLite 存储：活动、学习到的校区映射、推送记录。"""
import json
import os
import sqlite3

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS activities (
    id            TEXT PRIMARY KEY,
    name          TEXT,
    addr          TEXT,
    campus        TEXT,
    campus_from   TEXT,
    sponsor       TEXT,
    department    TEXT,
    big_cate      TEXT,
    small_cate    TEXT,
    progress      INTEGER,
    sign_begin    TEXT,
    sign_end      TEXT,
    act_begin     TEXT,
    act_end       TEXT,
    created_at    TEXT,
    raw           TEXT,
    sign_up_num   INTEGER,
    sign_up_limit INTEGER,
    first_seen    TEXT DEFAULT (datetime('now')),
    pushed        INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_campus ON activities(campus);
CREATE INDEX IF NOT EXISTS idx_progress ON activities(progress);

CREATE TABLE IF NOT EXISTS building_map (
    building TEXT PRIMARY KEY,
    campus   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dept_map (
    dept   TEXT PRIMARY KEY,
    campus TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
    k TEXT PRIMARY KEY,
    v TEXT
);
"""


def conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init():
    with conn() as c:
        c.executescript(SCHEMA)
        # 老库迁移：补列
        cols = {r[1] for r in c.execute("PRAGMA table_info(activities)")}
        for col in ("sign_up_num", "sign_up_limit"):
            if col not in cols:
                c.execute("ALTER TABLE activities ADD COLUMN %s INTEGER" % col)
    seed()


def seed():
    """写入人工确认过的楼宇映射，不覆盖已学习的结果。"""
    try:
        import campus
        items = list(campus.BUILDING_SEED.items())
    except Exception:
        return
    with conn() as c:
        c.executemany("INSERT OR IGNORE INTO building_map (building, campus) VALUES (?,?)", items)


def load_map(table):
    with conn() as c:
        try:
            return {r[0]: r[1] for r in c.execute("SELECT * FROM %s" % table)}
        except sqlite3.OperationalError:
            return {}


def save_map(table, mapping):
    key = "building" if table == "building_map" else "dept"
    with conn() as c:
        c.executemany(
            "INSERT INTO %s (%s, campus) VALUES (?, ?) "
            "ON CONFLICT(%s) DO UPDATE SET campus=excluded.campus" % (table, key, key),
            list(mapping.items()))


def upsert(a, campuses, campus_from):
    """写入或更新；返回 True 表示这是新活动（首次见到）。campuses 为列表，存成 "连江,马尾"。"""
    if isinstance(campuses, str):
        campuses = [campuses] if campuses else []
    campus = ",".join(campuses) if campuses else None
    with conn() as c:
        cur = c.execute("SELECT id FROM activities WHERE id=?", (a["id"],))
        is_new = cur.fetchone() is None
        c.execute("""
            INSERT INTO activities
              (id,name,addr,campus,campus_from,sponsor,department,big_cate,small_cate,
               progress,sign_begin,sign_end,act_begin,act_end,created_at,raw,
               sign_up_num,sign_up_limit)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
              name=excluded.name, addr=excluded.addr, campus=excluded.campus,
              campus_from=excluded.campus_from, progress=excluded.progress,
              sign_begin=excluded.sign_begin, sign_end=excluded.sign_end,
              act_begin=excluded.act_begin, act_end=excluded.act_end,
              sign_up_num=excluded.sign_up_num, sign_up_limit=excluded.sign_up_limit,
              raw=excluded.raw
        """, (
            a["id"], a.get("name"), a.get("addr"), campus, campus_from,
            a.get("sponsor"), a.get("departmentName"),
            a.get("bigCateName"), a.get("smallCateName"),
            a.get("progressState"),
            a.get("supBeginTime"), a.get("supEndTime"),
            a.get("actBeginTime"), a.get("actEndTime"),
            a.get("creTime"), json.dumps(a, ensure_ascii=False),
            a.get("signUpNum"), a.get("signUpNumLimit"),
        ))
        return is_new


def all_activities():
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM activities ORDER BY sign_begin DESC")]


def meta_get(k, default=None):
    with conn() as c:
        r = c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return r["v"] if r else default


def meta_set(k, v):
    with conn() as c:
        c.execute("INSERT INTO meta (k, v) VALUES (?, ?) "
                  "ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))


def stats():
    with conn() as c:
        rows = c.execute(
            "SELECT campus, COUNT(*) n FROM activities GROUP BY campus").fetchall()
        return {r["campus"] or "未标注": r["n"] for r in rows}