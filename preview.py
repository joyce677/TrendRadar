"""本机同时预览 GitHub Pages 和服务器版，独立于正式输出及外部推送。"""

import os
import shutil
import signal
import subprocess
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from topics import ROOT, read_json, write, generate

PUBLIC = ROOT / ".radar/pages"


def build():
    from datetime import datetime
    import main

    dashboard = read_json(ROOT / "api/trends.json")
    history = read_json(ROOT / "api/history.json")
    archive = read_json(ROOT / "api/events.json")
    at = datetime.fromisoformat(dashboard["generated_at"])
    enabled = main.CONFIG["TOPICS_ENABLED"]
    for pattern in ("templates/*.css", "templates/*.js", "templates/*.webp", "api/*.json", "img/news.jpg"):
        for f in ROOT.glob(pattern):
            if f.name in ("topics.json", "live.js", "live.css"):
                continue
            dst = PUBLIC / f.relative_to(ROOT)
            dst.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(f, dst)
    generate(at, main.CONFIG["PLATFORMS"], enabled=enabled, folder=PUBLIC, events=archive)
    write(PUBLIC / "index.html", main.render_dashboard_html(dashboard, history, events_enabled=bool(archive)))
    if archive:
        payload = dict(
            events=archive["events"],
            scans=archive["scans"],
            stale=archive["scans"][-1]["at"] != dashboard["generated_at"],
            platforms={p["id"]: p["name"] for p in main.CONFIG["PLATFORMS"]},
        )
        write(
            PUBLIC / "events.html",
            main.render_events_html(payload, topics_enabled=enabled),
        )
    print("静态预览已更新", PUBLIC, flush=True)


class Pages(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def run():
    os.chdir(ROOT)
    os.environ.update(RADAR_PREVIEW="1", RADAR_SOURCE="github", RADAR_DATA=str(ROOT / ".radar/server"))
    for k in list(os.environ):
        if k.startswith(("EVENT_", "FEISHU_", "DINGTALK_", "TELEGRAM_", "WEWORK_")):
            del os.environ[k]
    build()
    if "--build" in sys.argv:
        return
    from collector import init_archive

    init_archive()
    http = ThreadingHTTPServer(("127.0.0.1", 8765), Pages)
    http.timeout = 1
    procs = []
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        for command in [
            [
                "-m",
                "gunicorn",
                "--no-control-socket",
                "-b",
                "127.0.0.1:8766",
                "--threads",
                "4",
                "server:create_app()",
            ],
            ["-u", "collector.py"],
        ]:
            procs.append(subprocess.Popen([sys.executable, *command]))
        print("GitHub   http://127.0.0.1:8765/\nServer   http://127.0.0.1:8766/", flush=True)
        while all(p.poll() is None for p in procs):
            http.handle_request()
        raise SystemExit("预览进程退出，请检查端口和日志")
    finally:
        http.server_close()
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            p.wait(timeout=15)


if __name__ == "__main__":
    run()
