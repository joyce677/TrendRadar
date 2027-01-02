"""TrendRadar Web 服务。公开页面只读，私人数据和所有管理操作需要登录。"""

from datetime import timedelta
from functools import wraps
import hmac
from html import escape
import json
import os
import re
import secrets
from urllib.parse import urlsplit

from flask import Flask, abort, jsonify, redirect, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

import main
import store
import topics
from collector import PREVIEW, valid_url
from store import db, get, log, now, put
from topics import ROOT, dump


def admin_only(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return {"error": "请先登录管理员"}, 401
        return fn(*args, **kwargs)

    return wrapped


def payload():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    return data


def number(name, default, maximum):
    return max(0, min(maximum, request.args.get(name, default=default, type=int)))


def valid_config(data, current):
    platforms = [dict(p, enabled=p["id"] in data["platforms"]) for p in current["platforms"]]
    if not any(p["enabled"] for p in platforms):
        raise ValueError("至少启用一个平台")
    if data["mode"] not in ("github", "direct") or not 5 <= int(data["minutes"]) <= 1440:
        raise ValueError("采集周期应为 5–1440 分钟")
    if not isinstance(data["words"], str) or len(data["words"]) > 12000:
        raise ValueError("关键词配置过长")
    feeds = []
    for f in data["feeds"]:
        name, url = f["name"].strip(), f["url"].strip()
        valid_url(url)
        if not 1 <= len(name) <= 40 or not 5 <= int(f["minutes"]) <= 1440:
            raise ValueError("检查订阅名称和周期")
        if len(feeds) >= 35 or any(x["url"] == url or x["name"] == name for x in feeds):
            raise ValueError("订阅名称和地址须唯一，最多 35 个")
        feeds.append(dict(name=name, url=url, enabled=bool(f["enabled"]), minutes=int(f["minutes"])))
    return dict(
        platforms=platforms,
        feeds=feeds,
        words=data["words"],
        mode=data["mode"],
        minutes=int(data["minutes"]),
        paused=bool(data["paused"]),
        topics=data.get("topics") is True,
        ai=not PREVIEW and bool(data["ai"]),
        push=not PREVIEW and data.get("topics") is True and bool(data["push"]),
        routes={key: str(data["routes"][key])[:500] for key in ("group", "private")},
    )


def create_app():
    store.init()
    app = Flask(__name__, static_folder=None)
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO state VALUES ('secret',?)", (dump(secrets.token_hex(32)),))
        app.secret_key = get(conn, "secret")
    app.config.update(
        SESSION_COOKIE_NAME="trendradar_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_SECURE=os.getenv("RADAR_HTTPS") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(days=14),
        MAX_CONTENT_LENGTH=200_000,
    )
    password = os.getenv("RADAR_ADMIN_PASSWORD", "")
    if not PREVIEW and len(password) < 10:
        raise RuntimeError("请设置至少 10 位的 RADAR_ADMIN_PASSWORD")

    @app.before_request
    def same_site():
        if PREVIEW and request.host.split(":")[0] not in ("127.0.0.1", "localhost"):
            abort(403)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            if not request.is_json or request.headers.get("X-TrendRadar") != "studio":
                abort(403)
            if request.origin and urlsplit(request.origin).netloc != request.host:
                abort(403)

    @app.after_request
    def policy(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    def revisions(conn):
        return store.revisions(conn, bool(session.get("admin")))

    def live_page(html, conn):
        # 页面和初始版本号共用 SQLite 读快照。静态发布不注入同步脚本。
        marker = escape(dump(revisions(conn)), quote=True)
        assets = (
            '<link rel="stylesheet" href="/templates/live.css">'
            f'<script src="/templates/live.js" data-state="{marker}"></script>'
        )
        return html.replace("</head>", assets + "</head>", 1)

    @app.get("/api/live")
    def changes():
        with db() as conn:
            return revisions(conn)

    @app.get("/topics.html")
    @app.get("/early")
    @app.get("/history")
    @app.get("/admin")
    def home():
        with db() as conn:
            conn.execute("BEGIN")
            enabled = get(conn, "config")["topics"]
            if request.path == "/topics.html":
                if not enabled:
                    return redirect("/index.html")
                data = store.selection(conn)
            else:
                data = dict(scans=[], events=revisions(conn)["hasEvents"])
            return live_page(topics.render(dict(data, topicsEnabled=enabled), server=True), conn)

    @app.get("/templates/<name>")
    def assets(name):
        if name not in (
            "studio.css",
            "studio.js",
            "event-landscape.webp",
            "events.css",
            "events.js",
            "live.css",
            "live.js",
        ):
            abort(404)
        return send_from_directory(ROOT / "templates", name)

    @app.get("/")
    @app.get("/index.html")
    @app.get("/api/live/news")
    def dashboard():
        with db() as conn:
            conn.execute("BEGIN")
            data = get(conn, "trends") or dict(
                keyword_groups=[],
                trends=[],
                other_titles=[],
                total_titles_processed=0,
                total_new_titles=0,
                generated_at="",
                failed_sources=[],
            )
            history = get(conn, "history", {})
            if request.path == "/api/live/news":
                return dict(trends=data, history=history)
            state = revisions(conn)
            html = main.render_dashboard_html(
                data,
                history,
                events_enabled=state["hasEvents"],
                topics_enabled=state["topicsEnabled"],
                server=True,
            )
            return live_page(html.replace("每小时更新", "自动更新", 1), conn)

    @app.get("/events.html")
    @app.get("/api/live/events")
    def events():
        with db() as conn:
            conn.execute("BEGIN")
            archive = get(conn, "events")
            if not archive or not archive["scans"]:
                if request.path == "/api/live/events":
                    abort(404)
                return redirect("/index.html")
            latest = get(conn, "trends")["generated_at"]
            cfg = get(conn, "config")
            data = dict(
                scans=archive["scans"],
                events=archive["events"],
                stale=latest[:16] != archive["scans"][-1]["at"][:16],
                platforms={p["id"]: p["name"] for p in cfg["platforms"]},
            )
            if request.path == "/api/live/events":
                return data
            return live_page(main.render_events_html(data, topics_enabled=cfg["topics"], server=True), conn)

    @app.get("/api/trends")
    @app.get("/api/<name>.json")
    def api(name="trends"):
        with db() as conn:
            if name == "topics":
                if not get(conn, "config")["topics"]:
                    abort(404)
                return store.selection(conn, request.args.get("at", ""))
            if name not in ("events", "trends", "history"):
                abort(404)
            data = get(conn, name)
            if not data:
                abort(404)
            return jsonify(data)

    @app.get("/api/session")
    def user():
        with db() as conn:
            return dict(
                admin=bool(session.get("admin")),
                setup=bool(PREVIEW and not get(conn, "password")),
                preview=PREVIEW,
            )

    @app.post("/api/session")
    def login():
        value = payload().get("password", "")
        if not isinstance(value, str) or not 10 <= len(value) <= 128:
            return {"error": "管理员密码需要 10–128 个字符"}, 400
        if PREVIEW:
            with db() as conn:
                if not get(conn, "password") and payload().get("setup") is True:
                    conn.execute(
                        "INSERT OR IGNORE INTO state VALUES ('password',?)",
                        (dump(generate_password_hash(value)),),
                    )
                stored = get(conn, "password")
            ok = stored and check_password_hash(stored, value)
        else:
            ok = hmac.compare_digest(password.encode(), value.encode())
        if not ok:
            return {"error": "密码不正确，请重试"}, 401
        session.clear()
        session.permanent = True
        session["admin"] = True
        return user()

    @app.delete("/api/session")
    def logout():
        session.clear()
        return user()

    @app.route("/api/saved", methods=["GET", "PUT", "DELETE"])
    @admin_only
    def saved():
        with db() as conn:
            if not get(conn, "config")["topics"]:
                abort(404)
            if request.method != "GET":
                item = payload()
                ident = str(item.get("id", ""))
                if not re.fullmatch("[a-f0-9]{20}", ident):
                    abort(400)
                if request.method == "DELETE":
                    conn.execute("DELETE FROM saved WHERE id=?", (ident,))
                else:
                    if item.get("status") not in ("待研究", "准备创作", "已发布", "已放弃"):
                        abort(400)
                    if not isinstance(item.get("card"), dict) or item["card"].get("id") != ident:
                        abort(400)
                    conn.execute(
                        "INSERT OR REPLACE INTO saved VALUES (?,?,?)", (ident, dump(item), now().isoformat())
                    )
                store.touch(conn, "saved")
            result = []
            for row in conn.execute("""SELECT saved.body, stories.body AS current FROM saved
                LEFT JOIN stories ON stories.id=saved.id ORDER BY updated DESC"""):
                item = json.loads(row["body"])
                if row["current"]:
                    item["latest"] = json.loads(row["current"])
                result.append(item)
            updates = [item["latest"] for item in result if "latest" in item]
            if updates:
                for c in updates:
                    c.setdefault("reason", f"最近一次在 {c['count']} 家平台上榜")
                topics.enrich(
                    {"scans": [{"at": c["at"], "cards": [c]} for c in updates]},
                    get(conn, "events"),
                    use_ai=get(conn, "config")["ai"],
                )
            return jsonify(result)

    @app.get("/api/feeds")
    def feeds():
        term = request.args.get("q", "")
        page = number("page", 0, 10000)
        with db() as conn:
            cfg = get(conn, "config")
            sources = [r["name"] for r in cfg["feeds"] if r["enabled"]]
            source = request.args.get("source", "")
            where = " FROM feeds WHERE instr(lower(title),lower(?))>0 AND source IN (SELECT value FROM json_each(?))"
            if request.args.get("match") == "1":
                where += " AND words!='[]'"
            args = (term, dump([source] if source in sources else sources))
            total = conn.execute("SELECT COUNT(*)" + where, args).fetchone()[0]
            records = conn.execute(
                "SELECT *"
                + where
                + " ORDER BY coalesce(nullif(published,''),seen) DESC,id LIMIT 30 OFFSET ?",
                (*args, 30 * page),
            )
            rows = []
            for r in records:
                row = dict(r, words=json.loads(r["words"]))
                rows.append(row)
            return dict(sources=sources, total=total, rows=rows)

    @app.put("/api/link")
    @admin_only
    def link():
        data = payload()
        with db() as conn:
            if (
                data.get("topic")
                and not conn.execute("SELECT 1 FROM stories WHERE id=?", (data["topic"],)).fetchone()
            ):
                abort(404)
            if not conn.execute(
                "UPDATE feeds SET topic=? WHERE id=?", (data.get("topic"), data["id"])
            ).rowcount:
                abort(404)
            store.touch(conn, "feeds")
        return {"ok": True}

    @app.get("/api/history")
    def search():
        with db() as conn:
            return store.history(
                conn, request.args.get("q", ""), max(1, number("days", 90, 90)), number("page", 0, 100000)
            )

    @app.get("/api/history/<ident>")
    def detail(ident):
        with db() as conn:
            return store.story(conn, ident) or ({"error": "暂无历史记录"}, 404)

    @app.get("/api/week")
    def week():
        with db() as conn:
            if not get(conn, "config")["topics"]:
                abort(404)
            return store.recap(conn)

    @app.route("/api/admin", methods=["GET", "PUT"])
    @admin_only
    def settings():
        with db() as conn:
            cfg = get(conn, "config")
            if request.method == "PUT":
                try:
                    cfg = valid_config(payload(), cfg)
                except (KeyError, TypeError, ValueError, AttributeError) as exc:
                    return {"error": str(exc) if isinstance(exc, ValueError) else "配置格式不正确"}, 400
                put(conn, "config", cfg)
                rules = main.parse_frequency_words(cfg["words"])
                for row in conn.execute("SELECT id,title FROM feeds").fetchall():
                    conn.execute(
                        "UPDATE feeds SET words=? WHERE id=?",
                        (dump(topics.keyword_hits(row["title"], rules)), row["id"]),
                    )
                log(conn, "配置", "已更新监控规则")
            logs = [dict(r) for r in conn.execute("SELECT * FROM logs ORDER BY seq DESC LIMIT 50")]
            return dict(
                config=cfg,
                logs=logs,
                lastRun=get(conn, "lastRun"),
                running=get(conn, "running"),
                queued=get(conn, "request"),
                preview=PREVIEW,
                group=os.getenv("RADAR_GROUP_READY") == "1" or bool(main.CONFIG.get("FEISHU_WEBHOOK_URL")),
                private=os.getenv("RADAR_PRIVATE_READY") == "1"
                or all(main.CONFIG.get(k) for k in main.FEISHU_APP_KEYS),
            )

    @app.post("/api/admin/run")
    @admin_only
    def run():
        with db() as conn:
            if not get(conn, "running"):
                put(conn, "request", True)
        return {"ok": True}, 202

    @app.post("/api/admin/test")
    @admin_only
    def test_card():
        from feishu import selection_card

        with db() as conn:
            if not get(conn, "config")["topics"]:
                abort(404)
            data = store.selection(conn)
        picks = data["scans"][-1]["cards"][:3] if data["scans"] else []
        return selection_card(picks, "选题预览", os.getenv("RADAR_BASE_URL", ""))

    return app
