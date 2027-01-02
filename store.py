"""单管理员服务器的持久状态。采集写、HTTP 读，SQLite WAL 允许并发。"""

from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
import json
import os
import sqlite3

from topics import ROOT, TZ, dump, enrich

DATA = Path(os.environ.get("RADAR_DATA", ROOT / ".radar/server")).resolve()
FEEDS = [
    ("OpenAI", "https://openai.com/news/rss.xml"),
    ("Google", "https://blog.google/rss/"),
    ("GitHub", "https://github.blog/feed/"),
    ("美联储", "https://www.federalreserve.gov/feeds/press_all.xml"),
]


def now():
    return datetime.now(TZ).replace(microsecond=0)


@contextmanager
def db():
    conn = sqlite3.connect(DATA / "radar.db", timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def get(conn, key, default=None):
    row = conn.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else default


def touch(conn, section):
    """与业务数据在同一事务中递增，供各个 Web 进程检查变更。"""
    conn.execute(
        """INSERT INTO state VALUES (?, '1')
        ON CONFLICT(key) DO UPDATE SET value=value+1""",
        ("revision:" + section,),
    )


def put(conn, key, value):
    conn.execute("INSERT OR REPLACE INTO state VALUES (?,?)", (key, dump(value)))
    if key in ("config", "trends", "events", "history"):
        touch(conn, key)
    elif key in ("running", "request", "lastRun"):
        touch(conn, "admin")


def revisions(conn, admin):
    values = {
        k.removeprefix("revision:"): int(v)
        for k, v in conn.execute("SELECT key,value FROM state WHERE key GLOB 'revision:*'")
    }
    if not admin:
        values.pop("admin", None)
        values.pop("saved", None)
    cfg = get(conn, "config")
    has_events = conn.execute("SELECT 1 FROM state WHERE key='events' AND value!='null'").fetchone()
    return {
        **values,
        "signedIn": admin,
        "topicsEnabled": cfg["topics"],
        "hasEvents": bool(has_events),
        "paused": cfg["paused"],
        "interval": cfg["minutes"],
    }


def log(conn, task, detail, level="ok"):
    touch(conn, "admin")
    conn.execute(
        "INSERT INTO logs(at,task,detail,level) VALUES (?,?,?,?)", (now().isoformat(), task, detail, level)
    )
    conn.execute("DELETE FROM logs WHERE seq < (SELECT max(seq)-250 FROM logs)")


def init():
    import main

    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    with db() as conn:
        conn.executescript("""
          PRAGMA journal_mode=WAL;
          CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY,value TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS logs(seq INTEGER PRIMARY KEY,at TEXT,task TEXT,detail TEXT,level TEXT);
          CREATE TABLE IF NOT EXISTS scans(at TEXT PRIMARY KEY,body TEXT);
          CREATE TABLE IF NOT EXISTS stories(id TEXT PRIMARY KEY,title TEXT,first TEXT,last TEXT,
            peak INTEGER,best INTEGER,body TEXT);
          CREATE INDEX IF NOT EXISTS by_time ON stories(last DESC);
          CREATE TABLE IF NOT EXISTS points(id TEXT,at TEXT,amount INTEGER,best INTEGER,
            sources TEXT, PRIMARY KEY(id,at)) WITHOUT ROWID;
          CREATE INDEX IF NOT EXISTS by_scan ON points(at);
          CREATE TABLE IF NOT EXISTS feeds(id TEXT PRIMARY KEY,source TEXT,title TEXT,url TEXT,
            seen TEXT,published TEXT,words TEXT,topic TEXT,baseline INTEGER);
          CREATE INDEX IF NOT EXISTS by_seen ON feeds(seen DESC);
          CREATE TABLE IF NOT EXISTS saved(id TEXT PRIMARY KEY,body TEXT,updated TEXT);
        """)
        cfg = get(conn, "config")
        if cfg is None:
            put(
                conn,
                "config",
                {
                    "mode": os.environ.get("RADAR_SOURCE", "direct"),
                    "paused": False,
                    "topics": main.CONFIG["TOPICS_ENABLED"],
                    "minutes": 5,
                    "push": False,
                    "ai": False,
                    "routes": {"group": "", "private": ""},
                    "platforms": [dict(p, enabled=True) for p in main.CONFIG["PLATFORMS"]],
                    "words": (ROOT / "config/frequency_words.txt").read_text(encoding="utf-8"),
                    "feeds": [{"name": n, "url": u, "enabled": True, "minutes": 15} for n, u in FEEDS],
                },
            )
        elif "topics" not in cfg:
            put(conn, "config", dict(cfg, topics=False, push=False))


def record(conn, scan, stories, state):
    at = scan["at"]
    conn.execute("INSERT OR REPLACE INTO scans VALUES (?,?)", (at, dump(scan)))
    conn.executemany(
        """INSERT INTO stories VALUES (?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
      title=excluded.title,last=excluded.last,peak=max(stories.peak,excluded.peak),
      best=min(stories.best,excluded.best),body=excluded.body""",
        [(s["id"], s["title"], at, at, s["count"], s["best"], dump(s)) for s in stories],
    )
    conn.executemany(
        "INSERT OR REPLACE INTO points VALUES (?,?,?,?,?)",
        [(s["id"], at, s["count"], s["best"], dump([r["source"] for r in s["reports"]])) for s in stories],
    )
    put(conn, "engine", state)


def prune(conn):
    cutoff = (now() - timedelta(days=90)).isoformat()
    conn.execute("DELETE FROM scans WHERE at<?", ((now() - timedelta(days=7)).isoformat(),))
    if conn.execute("DELETE FROM feeds WHERE seen<?", (cutoff,)).rowcount:
        touch(conn, "feeds")
    conn.execute("DELETE FROM points WHERE at<?", (cutoff,))
    if conn.execute("DELETE FROM stories WHERE last<?", (cutoff,)).rowcount:
        touch(conn, "history")
    conn.execute(
        """UPDATE stories SET first=(SELECT min(at) FROM points WHERE id=stories.id),
      peak=(SELECT max(amount) FROM points WHERE id=stories.id),
      best=(SELECT min(best) FROM points WHERE id=stories.id) WHERE first<?""",
        (cutoff,),
    )


def selection(conn, at=""):
    row = (
        conn.execute("SELECT body FROM scans WHERE at=?", (at,)).fetchone()
        if at
        else conn.execute("SELECT body FROM scans ORDER BY at DESC LIMIT 1").fetchone()
    )
    scan = json.loads(row[0]) if row else None
    cfg = get(conn, "config")
    scans = [scan] if scan else []
    if scan and not at:
        day = (datetime.fromisoformat(scan["at"]) - timedelta(hours=24)).isoformat()
        scans = [
            json.loads(r[0]) for r in conn.execute("SELECT body FROM scans WHERE at>=? ORDER BY at", (day,))
        ]
    # 高采样频率下，首屏每个选题只传最近一次入选，单轮回看走 at 参数。
    seen = set()
    for s in reversed(scans):
        s["cards"] = [c for c in s["cards"] if c["id"] not in seen]
        seen.update(c["id"] for c in s["cards"])
    tracks = {}
    if scan:
        begin = (datetime.fromisoformat(scan["at"]) - timedelta(days=7)).isoformat()
        for ident in sorted(seen):
            tracks[ident] = [
                list(p)
                for p in conn.execute(
                    "SELECT at,amount,best FROM points WHERE id=? AND at BETWEEN ? AND ? ORDER BY at",
                    (ident, begin, scan["at"]),
                )
            ]
    times = [r[0] for r in conn.execute("SELECT at FROM scans ORDER BY at DESC")]
    return enrich(
        {
            "scans": scans,
            "tracks": tracks,
            "times": times,
            "mode": cfg["mode"],
            "paused": cfg["paused"],
            "minutes": cfg["minutes"],
            "groupIds": {i["keyword_group"]: i["id"] for i in get(conn, "history", {}).get("series", [])},
        },
        get(conn, "events"),
        use_ai=cfg["ai"],
    )


def history(conn, term, days, page):
    cutoff = (now() - timedelta(days=days)).isoformat()
    args = (cutoff, term)
    clause = " FROM stories WHERE last>=? AND instr(lower(title),lower(?))>0"
    total = conn.execute("SELECT count(*)" + clause, args).fetchone()[0]
    rows = conn.execute(
        "SELECT id,title,first,last,best,peak"
        + clause
        + " ORDER BY last DESC,peak DESC,best,id LIMIT 30 OFFSET ?",
        (*args, 30 * page),
    )
    return {"total": total, "rows": [dict(r) for r in rows]}


def story(conn, ident):
    row = conn.execute("SELECT * FROM stories WHERE id=?", (ident,)).fetchone()
    if not row:
        return None
    card = json.loads(row["body"])
    cfg = get(conn, "config")
    if cfg["topics"]:
        enrich({"scans": [{"at": card["at"], "cards": [card]}]}, get(conn, "events"), use_ai=cfg["ai"])
        card.setdefault("reason", f"最近一次在 {card['count']} 家平台上榜")
    points = [
        [at, n, b, json.loads(s)]
        for at, n, b, s in conn.execute(
            "SELECT at,amount,best,sources FROM points WHERE id=? ORDER BY at", (ident,)
        )
    ]
    links = [dict(r) for r in conn.execute("SELECT * FROM feeds WHERE topic=? ORDER BY seen", (ident,))]
    return dict(
        card=card,
        points=points,
        feeds=links,
        first=row["first"],
        last=row["last"],
        best=row["best"],
        peak=row["peak"],
    )


def recap(conn):
    start = (now() - timedelta(days=7)).isoformat()
    topics = {}
    for _, body in conn.execute("SELECT * FROM scans WHERE at>=? ORDER BY at", (start,)):
        for card in json.loads(body)["cards"]:
            topics.setdefault(card["id"], card)
    from collections import Counter

    words = Counter(w for c in topics.values() for w in c["words"])
    sources = Counter()
    for key in topics:
        row = conn.execute("SELECT sources FROM points WHERE id=? ORDER BY at LIMIT 1", (key,)).fetchone()
        if row:
            sources.update(json.loads(row[0]))
    return dict(total=len(topics), sources=sources.most_common(5), words=words.most_common(5))
