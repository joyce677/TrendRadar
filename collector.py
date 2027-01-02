"""常驻采集进程，HTTP 请求只排队，不直接执行网络任务。"""

import argparse
import calendar
from datetime import datetime, timedelta
import fcntl
from functools import partial
from html import unescape
import io
import ipaddress
import json
import os
import shutil
import socket
import time
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

import feedparser

import main
import store
import topics
from store import DATA, db, get, log, now, put
from topics import ROOT, TZ, dump, uid

PREVIEW = os.environ.get("RADAR_PREVIEW") == "1"
PUBLIC_URL = os.environ.get(
    "RADAR_GITHUB_URL", "https://raw.githubusercontent.com/joyce677/TrendRadar/main/api/trends.json"
)


def valid_url(url):
    u = urlsplit(url)
    if u.scheme != "https" or not u.hostname or u.username or u.password or u.port not in (443, None):
        raise ValueError("请使用公开 HTTPS 订阅地址")
    return u.hostname


def check_host(url):
    host = valid_url(url)
    if any(not ipaddress.ip_address(addr[4][0]).is_global for addr in socket.getaddrinfo(host, 443)):
        raise ValueError("仅支持公网订阅地址")


class PublicRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_host(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, cached=None):
    check_host(url)
    headers = {"User-Agent": f"TrendRadar/{main.VERSION} (+https://github.com/joyce677/TrendRadar)"}
    for key, header in [("etag", "If-None-Match"), ("modified", "If-Modified-Since")]:
        if (cached or {}).get(key):
            headers[header] = cached[key]
    try:
        response = build_opener(PublicRedirect()).open(Request(url, headers=headers), timeout=14)
    except HTTPError as exc:
        if exc.code == 304:
            return None, cached
        raise
    with response:
        data = response.read(6_000_001)
        if len(data) > 6_000_000:
            raise ValueError("订阅内容过大")
        return data, {"etag": response.headers.get("ETag"), "modified": response.headers.get("Last-Modified")}


def init_archive():
    store.init()
    with db() as conn:
        if get(conn, "initialized"):
            return
        current = topics.read_json(ROOT / "api/trends.json")
        if current:
            stamp = datetime.fromisoformat(current["generated_at"])
            topics.replay(
                ROOT / "output",
                stamp,
                main.CONFIG["PLATFORMS"],
                main.load_frequency_words(),
                on_scan=lambda *args: store.record(conn, *args),
            )
            for f in (ROOT / "output").glob("*/txt/*.txt"):
                if f.parents[1].name >= (stamp - timedelta(days=1)).strftime("%Y年%m月%d日"):
                    dst = DATA / f.relative_to(ROOT)
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(f, dst)
            for name in ("history", "events", "trends"):
                put(conn, name, topics.read_json(ROOT / ("api/" + name + ".json")))
            n = conn.execute("SELECT count(*) FROM scans").fetchone()[0]
            log(conn, "初始化", f"导入 {n} 份历史榜单快照")
        put(conn, "initialized", True)


def channels(cfg, cards, stamp, early=False):
    if PREVIEW or not cfg["topics"] or not cfg["push"] or not cards:
        return
    config = dict(main.CONFIG, TOPICS_ENABLED=True, TOPIC_PUSH=True, BASE_URL=os.getenv("RADAR_BASE_URL", ""))
    for dest, rule in cfg["routes"].items():
        selected = [
            c for c in cards if not rule.strip() or any(w.lower() in c["title"].lower() for w in rule.split())
        ]
        results = topics.dispatch(
            {"cards": selected, "at": stamp}, config, DATA / "sent.json", (dest,), early
        )
        for k, ok in results.items():
            with db() as conn:
                log(conn, "飞书", k + (" 发送成功" if ok else " 发送失败"), "ok" if ok else "error")


def sync_published_events():
    """GitHub 已发布的事件可以独立于本机模型查看。只接收不晚于新闻榜的快照。"""
    with db() as conn:
        stamp = get(conn, "trends", {}).get("generated_at", "")[:16]
        old = get(conn, "events")
        latest = old["scans"][-1]["at"][:16] if old else ""
        if not stamp or latest >= stamp:
            return
        cached = get(conn, "event_headers", {})
    try:
        body, headers = fetch(urljoin(PUBLIC_URL, "events.json"), cached)
    except HTTPError as error:
        if error.code == 404:
            return
        raise
    if body is None:
        return
    data = json.loads(body)
    incoming = data["scans"][-1]["at"][:16]
    if not isinstance(data["events"], list) or incoming > stamp:
        return
    with db() as conn:
        put(conn, "event_headers", headers)
        if incoming > latest:
            put(conn, "events", data)
            log(conn, "事件追踪", "已同步 GitHub 事件归档 " + incoming.replace("T", " "))


def update_news(cfg, rules):
    platforms = [p for p in cfg["platforms"] if p["enabled"]]
    names = {p["id"]: p.get("name", p["id"]) for p in platforms}
    with db() as conn:
        engine = topics.Engine(get(conn, "engine"))
        history = get(conn, "history", {})
    if cfg["mode"] == "github":
        body, _ = fetch(PUBLIC_URL)
        src = json.loads(body)
        at = datetime.fromisoformat(src["generated_at"]).astimezone(TZ).replace(second=0, microsecond=0)
        failed = [k for k in src["failed_sources"] if k in names]
        rows = topics.from_trends(src, platforms)
        results = {}
        for row in rows:
            results.setdefault(row["platform"], {})[row["title"]] = {
                "ranks": [row["rank"]],
                "url": row["url"],
            }
    else:
        results, _, failed = main.DataFetcher().crawl_websites(list(names.items()))
        rows = topics.source_rows(results, names)
        at = now().replace(second=0)
    if not rows:
        raise ValueError("热榜无可用数据")
    if engine.state.get("at", "") >= at.isoformat():
        with db() as conn:
            log(conn, "热榜", f"上游暂无更新，最近采样 {at:%m-%d %H:%M}")
        return
    scan, stories = engine.scan(at, rows, failed, rules)
    file = DATA / "output" / at.strftime("%Y年%m月%d日/txt/%H时%M分.txt")
    file.parent.mkdir(parents=True, exist_ok=True)
    main.save_titles_to_file(results, names, failed, file)
    analyzer = main.NewsAnalyzer()
    trends, stats, *_ = main.generate_api_data(
        analyzer, names, failed, at, rules=rules, output=DATA / "output"
    )
    history = main.update_history_data(history, stats, failed, at)
    with db() as conn:
        store.record(conn, scan, stories, engine.state)
        put(conn, "trends", trends)
        put(conn, "history", history)
        log(
            conn,
            "热榜",
            f"{len(rows)} 条报道"
            + (f" · {len(scan['cards'])} 条选题" if cfg["topics"] else "")
            + (" · 未更新 " + "、".join(failed) if failed else ""),
            "error" if failed else "ok",
        )
        if conn.executemany(
            "UPDATE feeds SET topic=? WHERE topic IS NULL AND title=?",
            [(c["id"], c["title"]) for c in stories],
        ).rowcount:
            store.touch(conn, "feeds")
    if cfg["topics"] and now() - at <= timedelta(minutes=max(15, cfg["minutes"])):
        channels(cfg, scan["cards"], scan["at"])
    if cfg["ai"] and not PREVIEW:
        from events import update_events

        path = DATA / "events.json"
        with db() as conn:
            old = get(conn, "events")
        if old and not path.exists():
            topics.write(path, dump(old))
        state = update_events(
            trends, path, environ=os.environ, shortlist=scan["cards"] if cfg["topics"] else ()
        )
        with db() as conn:
            if state and state != old:
                put(conn, "events", state)
            fresh = state and state["scans"][-1]["at"] == trends["generated_at"]
            log(
                conn,
                "事件分析",
                "已更新" if fresh else "未更新，请检查模型配置或服务",
                "ok" if fresh else "error",
            )


def feed_entries(raw, name, rules):
    parsed = feedparser.parse(io.BytesIO(raw))
    if not parsed.version or not parsed.entries:
        raise ValueError("没有有效 RSS / Atom 条目")
    for item in parsed.entries[:60]:
        title = " ".join(unescape(item.get("title", "")).split())[:350]
        url = item.get("link", "")
        if not title or urlsplit(url).scheme not in ("https", "http"):
            continue
        date = item.get("published_parsed") or item.get("updated_parsed")
        published = datetime.fromtimestamp(calendar.timegm(date), TZ).isoformat() if date else ""
        key = uid(name + ":" + (item.get("id") or url))
        yield key, title, url, published, topics.keyword_hits(title, rules)


def update_feed(feed, cfg, rules):
    url, name = feed["url"], feed["name"]
    key = "feed:" + uid(url)
    moment = now()
    with db() as conn:
        cached = get(conn, key, {})
    raw, headers = fetch(url, cached)
    alerts = []
    initial = not cached
    count = 0
    with db() as conn:
        if raw:
            for ident, title, link, date, hits in feed_entries(raw, name, rules):
                added = conn.execute(
                    """INSERT OR IGNORE INTO feeds VALUES(?,?,?,?,?,?,?,
                  (SELECT id FROM stories WHERE title=? ORDER BY last DESC LIMIT 1),?)""",
                    (ident, name, title, link, moment.isoformat(), date, dump(hits), title, initial),
                ).rowcount
                count += added
                recent = not date or date >= (moment - timedelta(hours=24)).isoformat()
                if cfg["topics"] and added and hits and not initial and recent:
                    alerts.append(
                        dict(
                            id=ident,
                            title=title,
                            words=hits,
                            reason="命中 " + "、".join(hits),
                            burst=False,
                            feed=True,
                            reports=[dict(source=name, url=link)],
                        )
                    )
        if count:
            store.touch(conn, "feeds")
        put(conn, key, dict(headers, loaded=True))
        log(
            conn,
            name,
            ("首次收录 " if initial else "新增 ") + str(count) + " 条" + ("，静默建档" if initial else ""),
        )
    if alerts:
        channels(cfg, alerts, moment.isoformat(), early=True)


def attempt(label, action):
    try:
        action()
    except Exception as exc:
        detail = "HTTP " + str(exc.code) if isinstance(exc, HTTPError) else type(exc).__name__
        with db() as conn:
            log(conn, label, f"采集未完成 · {detail}，保留最近数据", "error")


def pending(cfg, checks, tick, force=False):
    jobs = {"news": cfg["minutes"]}
    jobs.update({uid(f["url"]): f["minutes"] for f in cfg["feeds"] if f["enabled"]})
    return {key for key, interval in jobs.items() if force or tick - checks.get(key, 0) >= interval * 60}


def run_once(force=False):
    with db() as conn:
        cfg = get(conn, "config")
        force = force or get(conn, "request", False)
        if cfg["paused"] and not force:
            return
        tick = now().timestamp()
        checks = get(conn, "checks", {})
        due = pending(cfg, checks, tick, force)
        if not due:
            return
        put(conn, "request", False)
        put(conn, "running", now().isoformat())
    rules = main.parse_frequency_words(cfg["words"])
    for feed in cfg["feeds"]:
        if feed["enabled"] and uid(feed["url"]) in due:
            attempt(feed["name"], partial(update_feed, feed, cfg, rules))
    if "news" in due:
        attempt("热榜", partial(update_news, cfg, rules))
        if cfg["mode"] == "github" and not cfg["ai"]:
            attempt("事件追踪", sync_published_events)
    with db() as conn:
        if get(conn, "pruned") != now().date().isoformat():
            store.prune(conn)
            put(conn, "pruned", now().date().isoformat())
            for folder in (DATA / "output").glob("????年??月??日"):
                if folder.name < (now() - timedelta(days=1)).strftime("%Y年%m月%d日"):
                    for file in folder.glob("txt/*.txt"):
                        file.unlink()
        put(conn, "checks", {**checks, **dict.fromkeys(due, tick)})
        put(conn, "running", None)
        put(conn, "lastRun", now().isoformat())


def loop():
    init_archive()
    with (DATA / "collector.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with db() as conn:
            put(conn, "running", None)
        while True:
            run_once()
            time.sleep(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", action="store_true")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if args.seed or args.once:
        init_archive()
        if args.once:
            run_once(True)
    else:
        loop()
