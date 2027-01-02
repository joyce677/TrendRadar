import importlib.util
from datetime import timedelta
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

import main
import topics

SERVER_DEPS = all(importlib.util.find_spec(p) for p in ("flask", "feedparser"))
if SERVER_DEPS:
    import collector
    import server
    import store
    from werkzeug.serving import make_server

HEADERS = {"X-TrendRadar": "studio"}
RSS = """<rss version="2.0"><channel><title>试验源</title><item>
<title>OpenAI 发布更新</title><guid>feature</guid><link>https://example.org/news</link>
<pubDate>Tue, 22 Dec 2026 12:00:00 GMT</pubDate></item></channel></rss>""".encode()


@unittest.skipUnless(SERVER_DEPS, "服务器测试需要 requirements-server.txt")
class ServiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for mod in (store, collector):
            ctx = patch.object(mod, "DATA", self.root)
            ctx.start()
            self.addCleanup(ctx.stop)
        for mod in (collector, server):
            ctx = patch.object(mod, "PREVIEW", True)
            ctx.start()
            self.addCleanup(ctx.stop)
        self.app = server.create_app()
        self.app.testing = True
        self.client = self.app.test_client()
        self.pwd = {"password": "preview-only", "setup": True}
        with store.db() as conn:
            self.cfg = store.get(conn, "config")
            self.cfg.update(mode="github", topics=True)
            self.cfg["feeds"] = self.cfg["feeds"][:1]
            store.put(conn, "config", self.cfg)
        self.rules = main.parse_frequency_words("OpenAI")
        self.title = "OpenAI 发布更新"
        self.stamp = store.now().replace(second=0)
        self.news = {
            "generated_at": self.stamp.isoformat(),
            "trends": [],
            "failed_sources": [],
            "other_titles": [
                dict(source=s, title=self.title, current_rank=rank, url="https://example.org/")
                for s, rank in [("微博", 2), ("百度热搜", 3)]
            ],
        }

    def collect(self):
        with (
            patch(
                "collector.fetch", side_effect=[(RSS, {}), (topics.dump(self.news).encode(), {}), (None, {})]
            ),
            patch("feishu._deliver") as send,
            patch("events.request_model") as model,
        ):
            collector.run_once(True)
            send.assert_not_called()
            model.assert_not_called()

    def test_github_event_archive_and_live_metadata(self):
        self.collect()
        before = self.client.get("/api/live").json
        self.assertFalse(before["hasEvents"])
        archive = dict(scans=[dict(at=self.news["generated_at"], failed=[])], events=[])
        with patch("collector.fetch", return_value=(topics.dump(archive).encode(), {})) as read:
            collector.sync_published_events()
            collector.sync_published_events()
            read.assert_called_once()
        after = self.client.get("/api/live").json
        self.assertTrue(after["hasEvents"])
        self.assertNotIn("admin", after)
        self.assertNotIn("words", after)
        self.assertNotIn("saved", after)
        self.assertNotEqual(before.get("events"), after.get("events"))
        self.assertEqual(before["trends"], after["trends"])
        self.assertFalse(self.client.get("/api/live/events").json["stale"])
        self.assertIn("live.js", self.client.get("/events.html").text)
        self.assertNotIn("live.js", main.render_events_html(archive, topics_enabled=False))

    def test_independent_intervals(self):
        feed = self.cfg["feeds"][0]
        checks = {"news": 1000, topics.uid(feed["url"]): 1000}
        self.assertEqual(collector.pending(self.cfg, checks, 1301), {"news"})
        self.cfg["minutes"] = 60
        self.assertEqual(collector.pending(self.cfg, checks, 1901), {topics.uid(feed["url"])})
        self.assertEqual(collector.pending(self.cfg, checks, 1080), set())

    def test_session_access_and_restart(self):
        self.assertEqual(self.client.get("/api/admin").status_code, 401)
        self.assertEqual(self.client.post("/api/session", json=self.pwd).status_code, 403)
        self.assertEqual(self.client.post("/api/session", headers=HEADERS, json=self.pwd).status_code, 200)
        data = self.client.get("/api/admin").json["config"]
        data["push"] = data["ai"] = True
        data["platforms"] = ["weibo", "baidu"]
        data["words"] = "OpenAI"
        res = self.client.put("/api/admin", headers=HEADERS, json=data)
        self.assertFalse(res.json["config"]["push"] or res.json["config"]["ai"])
        self.assertEqual(self.client.post("/api/admin/run", headers=HEADERS, json={}).status_code, 202)
        data["feeds"][0]["url"] = "file:///root"
        self.assertEqual(self.client.put("/api/admin", headers=HEADERS, json=data).status_code, 400)
        new = server.create_app().test_client()
        self.assertFalse(new.get("/api/session").json["setup"])
        self.assertEqual(new.post("/api/session", headers=HEADERS, json=self.pwd).status_code, 200)
        self.assertEqual(new.get("/api/admin").json["config"]["words"], "OpenAI")
        self.assertEqual(new.get("/api/saved").json, [])

    def test_snapshot_feeds_and_manual_links(self):
        self.collect()
        self.collect()
        with patch("collector.fetch") as fetched:
            self.assertTrue(self.client.get("/index.html").status_code == 200)
            card = self.client.get("/api/topics.json").json["scans"][0]["cards"][0]
            row = self.client.get("/api/feeds").json["rows"][0]
            fetched.assert_not_called()
        self.assertTrue(row["baseline"])
        self.assertEqual(row["topic"], card["id"])
        self.assertEqual(self.client.get("/api/history?q=openai").json["total"], 1)
        link = "/api/history/" + card["id"]
        self.assertEqual(len(self.client.get(link).json["points"]), 1)
        self.client.post("/api/session", headers=HEADERS, json=self.pwd)
        self.client.put("/api/link", headers=HEADERS, json={"id": row["id"], "topic": None})
        self.assertFalse(self.client.get(link).json["feeds"])
        self.client.put("/api/link", headers=HEADERS, json={"id": row["id"], "topic": card["id"]})
        self.assertEqual(len(self.client.get(link).json["feeds"]), 1)
        self.assertEqual(self.client.get("/api/week").json["total"], 1)
        with store.db() as conn:
            old = (self.stamp - timedelta(days=100)).isoformat()
            conn.execute("INSERT INTO stories VALUES(?,?,?,?,?,?,?)", ("gone", "早期", old, old, 1, 3, "{}"))
            store.prune(conn)
            self.assertIsNone(store.story(conn, "gone"))

    def test_feed_first_run_skip_and_only_matching_new(self):
        atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>News</title>
        <entry><title>OpenAI News</title><id>news2</id><link href="https://example.org/story"/></entry></feed>"""
        with (
            patch("collector.fetch", side_effect=[(RSS, {}), (atom, {}), (atom, {})]),
            patch("collector.channels") as send,
        ):
            for _ in range(3):
                collector.update_feed(self.cfg["feeds"][0], self.cfg, self.rules)
        self.assertEqual([len(c.args[1]) for c in send.call_args_list], [1])

    def test_topics_disabled_keeps_news_feeds_history_and_existing_saved(self):
        self.collect()
        self.client.post("/api/session", headers=HEADERS, json=self.pwd)
        card = self.client.get("/api/topics.json").json["scans"][0]["cards"][0]
        item = dict(card=card, id=card["id"], status="待研究", note="保留这条备注")
        self.client.put("/api/saved", headers=HEADERS, json=item)
        cfg = self.client.get("/api/admin").json["config"]
        cfg.update(topics=False, platforms=["weibo", "baidu"], push=True)
        result = self.client.put("/api/admin", headers=HEADERS, json=cfg)
        self.assertFalse(result.json["config"]["push"])
        self.assertFalse(result.json["config"]["topics"])
        self.assertNotIn('href="topics.html"', self.client.get("/").text)
        self.assertIn("热门新闻榜", self.client.get("/topics.html", follow_redirects=True).text)
        for endpoint in ("/api/topics.json", "/api/saved", "/api/week"):
            self.assertEqual(self.client.get(endpoint).status_code, 404)
        self.assertEqual(self.client.post("/api/admin/test", headers=HEADERS, json={}).status_code, 404)
        self.assertNotIn("ideas", self.client.get("/api/feeds").json["rows"][0])
        self.assertNotIn("ideas", self.client.get("/api/history/" + card["id"]).json["card"])
        self.assertEqual(self.client.get("/api/history").json["total"], 1)
        cfg["topics"] = True
        self.client.put("/api/admin", headers=HEADERS, json=cfg)
        self.assertEqual(self.client.get("/api/saved").json[0]["note"], "保留这条备注")
        self.assertIn('href="topics.html"', self.client.get("/").text)

    def browser_server(self):
        http = make_server("127.0.0.1", 0, self.app, threaded=True)
        self.addCleanup(http.server_close)
        threading.Thread(target=http.serve_forever, daemon=True).start()
        self.addCleanup(http.shutdown)
        return f"http://127.0.0.1:{http.server_port}"

    def test_live_news_feeds_topics_history_and_saved_without_navigation(self):
        self.collect()
        base = self.browser_server()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            p = browser.new_page()
            p.set_default_timeout(5000)
            errors = []
            p.on("pageerror", lambda e: errors.append(str(e)))

            def tick():
                p.evaluate("window.dispatchEvent(new Event('focus'))")

            def advance(title):
                self.stamp += timedelta(minutes=5)
                self.news["generated_at"] = self.stamp.isoformat()
                for row in self.news["other_titles"]:
                    row["title"] = title
                self.collect()

            p.goto(base + "/#all")
            expect(p.locator(".live-sync")).to_have_text("自动更新")
            p.locator("#search").fill("OpenAI")
            p.locator("#source-filter").select_option("微博")
            p.locator("#sort-order").select_option("rank")
            p.evaluate("window.noReload = 1")
            advance("OpenAI 第二轮更新")
            tick()
            expect(p.locator("#trend-list")).to_contain_text("第二轮更新")
            expect(p.locator("#search")).to_have_value("OpenAI")
            expect(p.locator("#source-filter")).to_have_value("微博")
            expect(p.locator("#sort-order")).to_have_value("rank")
            self.assertTrue(p.evaluate("window.noReload"))
            p.goto(base + "/early")
            p.locator(".entry").first.wait_for()
            p.locator("#query").fill("OpenAI")
            raw = RSS.replace(b"feature", b"rss-2").replace("发布更新".encode(), "订阅更新".encode())
            with patch("collector.fetch", return_value=(raw, {})):
                collector.update_feed(self.cfg["feeds"][0], self.cfg, self.rules)
            tick()
            expect(p.locator("#feeds")).to_contain_text("订阅更新")
            p.goto(base + "/history")
            p.locator(".record").first.wait_for()
            advance("OpenAI 复盘更新")
            tick()
            expect(p.locator("#history-list")).to_contain_text("复盘更新")
            p.goto(base + "/topics.html")
            p.locator(".candidate").first.wait_for()
            p.locator("#query").fill("OpenAI")
            advance("OpenAI 选题更新")
            tick()
            expect(p.locator("#results")).to_contain_text("选题更新")
            expect(p.locator("#query")).to_have_value("OpenAI")
            pinned = p.locator("#period option").last.get_attribute("value")
            p.locator("#period").select_option(pinned)
            expect(p.locator("#results")).not_to_contain_text("选题更新")
            advance("OpenAI 更新中")
            tick()
            expect(p.locator("#period option").nth(1)).to_have_attribute("value", self.stamp.isoformat())
            expect(p.locator("#period")).to_have_value(pinned)
            p.goto(base + "/admin")
            p.locator(".gate button").click()
            for field in ("password", "confirm"):
                p.locator(f"[name={field}]").fill(self.pwd["password"])
            p.locator("#login button").click()
            p.locator('[name="words"]').fill("保留未保存的设置")
            with store.db() as conn:
                store.log(conn, "采集任务", "测试已完成")
            tick()
            expect(p.locator("#logs")).to_contain_text("测试已完成")
            expect(p.locator('[name="words"]')).to_have_value("保留未保存的设置")
            p.goto(base + "/topics.html")
            p.locator(".save").first.click()
            p.locator("#edit textarea").fill("保留未保存的备注")
            advance("OpenAI 弹窗期间新数据")
            tick()
            expect(p.locator(".live-sync")).to_have_text("有新数据")
            expect(p.locator("#edit textarea")).to_have_value("保留未保存的备注")
            p.locator("#edit [type=submit]").click()
            expect(p.locator("#results")).to_contain_text("弹窗期间新数据")
            p.locator(".library").click()
            expect(p.locator(".entry")).to_contain_text("保留未保存的备注")
            other = self.client
            other.post("/api/session", headers=HEADERS, json=self.pwd)
            value = other.get("/api/saved").json[0]
            other.put(
                "/api/saved",
                headers=HEADERS,
                json=dict(value, note="来自另一设备"),
            )
            tick()
            expect(p.locator(".entry")).to_contain_text("来自另一设备")
            self.assertNotIn("saved", self.app.test_client().get("/api/live").json)
            self.assertEqual(errors, [])
            browser.close()

    def test_live_events_pin_and_filters(self):
        self.collect()
        scans, steps = [], []

        def event(n):
            at = (self.stamp + timedelta(minutes=n)).isoformat()
            scans.append(dict(at=at, failed=[]))
            report = dict(title=f"新闻 {n}", url="https://example.org/news", source="微博", ranks={at: 1})
            steps.append(
                dict(at=at, label=f"报道 {n}", brief=f"事件进展 {n}", coverage_of=None, reports=[report])
            )
            with store.db() as conn:
                store.put(
                    conn, "events", dict(scans=scans, events=[dict(id="a", title="同一事件", steps=steps)])
                )

        event(0)
        base = self.browser_server()
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            p = browser.new_page()
            p.set_default_timeout(5000)
            errors = []
            p.on("pageerror", lambda exc: errors.append(str(exc)))
            p.goto(base + "/events.html")
            expect(p.locator("#brief")).to_have_text("事件进展 0")
            p.locator("#reports").click()
            p.locator("#platform").select_option("微博")
            event(1)
            p.evaluate("window.dispatchEvent(new Event('focus'))")
            expect(p.locator("#brief")).to_have_text("事件进展 1")
            expect(p.locator("#platform")).to_have_value("微博")
            p.locator("#time").select_option("0")
            event(2)
            p.evaluate("window.dispatchEvent(new Event('focus'))")
            expect(p.locator("#time option")).to_have_count(3)
            expect(p.locator("#time")).to_have_value("0")
            expect(p.locator("#brief")).to_have_text("事件进展 0")
            self.assertEqual(errors, [])
            browser.close()

    def test_server_browser_admin_and_library(self):
        self.collect()
        base = self.browser_server()
        errors = []
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_page()
            page.set_default_timeout(4500)
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(base + "/admin")
            page.locator(".gate button").click()
            for field in ("password", "confirm"):
                page.locator(f"[name={field}]").fill(self.pwd["password"])
            page.locator("#login button").click()
            page.locator('#settings [name="minutes"]').fill("12")
            page.locator("#settings [type=submit]").click()
            expect(page.locator("#toast")).to_contain_text("已保存")
            page.reload()
            expect(page.locator('#settings [name="minutes"]')).to_have_value("12")
            page.locator("[data-action=test]").click()
            expect(page.locator("dialog")).to_contain_text(self.title)
            page.keyboard.press("Escape")
            page.goto(base + "/topics.html")
            page.locator(".candidate .save").first.click()
            page.locator("#edit textarea").fill("只有管理员能看")
            page.locator("#edit [type=submit]").click()
            expect(page.locator(".library b")).to_have_text("1")
            page.locator(".library").click()
            expect(page.locator(".entry")).to_contain_text("只有管理员能看")
            self.assertNotIn("只有管理员能看", self.client.get("/").get_data(as_text=True))
            page.locator(".entry [data-remove]").click()
            page.locator("#confirm-delete").click()
            expect(page.locator(".entry")).to_have_count(0)
            page.goto(base + "/early")
            page.locator(".entry [data-view]").first.click()
            expect(page.locator("dialog .pitch")).to_have_count(0)
            expect(page.locator("dialog [data-prompt]")).to_be_visible()
            page.keyboard.press("Escape")
            page.goto(base + "/history")
            page.locator("[data-story]").first.click()
            expect(page.locator("dialog")).to_contain_text("各平台首次采集")
            page.goto(base + "/admin")
            page.locator('[name="topics"]').uncheck()
            page.locator("#settings [type=submit]").click()
            expect(page.locator("#toast")).to_contain_text("已保存")
            expect(page.locator(".library")).to_have_count(0)
            expect(page.locator("[data-action=test]")).to_be_hidden()
            page.goto(base + "/")
            expect(page.locator(".topic-link")).to_have_count(0)
            page.locator(".server-menu summary").click()
            page.locator('.server-menu [href="/early"]').click()
            expect(page.locator(".entry")).to_have_count(1)
            expect(page.locator(".save,[data-view],.library")).to_have_count(0)
            page.locator('nav [href="/history"]').click()
            page.locator("[data-story]").first.click()
            expect(page.locator("dialog")).to_contain_text("各平台首次采集")
            expect(page.locator(".angles, [data-save], #week")).to_have_count(0)
            page.goto(base + "/admin")
            expect(page.locator('[name="topics"]')).not_to_be_checked()
            page.locator('[name="topics"]').check()
            page.locator("#settings [type=submit]").click()
            expect(page.locator("nav [href='topics.html']")).to_be_visible()
            page.locator("nav [href='topics.html']").click()
            expect(page.locator(".candidate")).to_have_count(1)
            self.assertEqual(errors, [])
            b.close()
