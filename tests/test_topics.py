from datetime import datetime, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect

import main
import events
import topics
import json


def rows(*values, title="特斯拉第三代人形机器人亮相"):
    return [
        dict(title=title, source=name, platform=name, rank=n, url="https://example.org/news")
        for name, n in values
    ]


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.rules = main.parse_frequency_words("机器人\n\n电影\n!虚构")
        self.engine = topics.Engine()
        self.start = datetime(2027, 1, 1, 8, 55, tzinfo=topics.TZ)

    def scan(self, minute, data, failed=()):
        return self.engine.scan(self.start + timedelta(minutes=minute), data, list(failed), self.rules)[0]

    def test_cross_platform_momentum_is_not_the_best_rank(self):
        seed = rows(("微博", 4)) + rows(("百度", 1), ("哔", 2), title="早期报道")
        a = self.scan(0, seed)
        self.assertFalse(any(t["burst"] for t in a["cards"]))
        later = self.scan(50, rows(("微博", 5), ("百度", 8), ("哔", 3)))
        c = later["cards"][0]
        self.assertTrue(c["burst"])
        self.assertIn("50 分钟内新增 2 家", c["reason"])
        self.assertEqual(c["words"], ["机器人"])
        other = self.scan(95, rows(("哔", 2), ("百度", 3), ("微博", 6)))
        self.assertEqual(c["id"], other["cards"][0]["id"])
        self.assertFalse(other["cards"][0]["burst"])

    def test_stale_failed_and_rolling_window(self):
        self.scan(0, rows(("甲", 22), ("乙", 17)))
        s = self.scan(20, rows(("甲", 2)), ["乙"])
        self.assertEqual(s["cards"][0]["tags"], ["快速崛起"])
        self.assertFalse(self.scan(60, rows(("乙", 1), title="新电影"))["cards"])
        late = self.scan(210, rows(("乙", 1), ("甲", 3), title="新电影发布"))
        self.assertEqual(late["cards"][0]["tags"], ["跨平台扩散"])
        self.assertFalse(late["timely"])
        self.assertFalse(self.scan(260, rows(("甲", 1)))["cards"])

    def test_ideas_require_selected_headlines_and_valid_model_output(self):
        scan = self.scan(0, rows(("甲", 4), ("乙", 3)))
        data = {"scans": [scan]}
        card = scan["cards"][0]
        for key in ("angles", "verify", "ai_ideas"):
            card[key] = "旧模板"
        topics.enrich(data, None)
        self.assertNotIn("ideas", card)
        self.assertNotIn("旧模板", topics.dump(data))
        choices = [
            dict(
                format="对比评测",
                title="第三代机器人升级了什么？",
                angle="对比两代机器人能完成的动作",
                difference="只对比相同测试环境下的动作",
                outline=["对齐演示条件", "逐项比较动作", "说明证据限制"],
            ),
            dict(
                format="场景拆解",
                title="机器人离工厂应用有多远？",
                angle="面向工厂管理者评估搬运工序",
                difference="记录人工接管次数",
                outline=["说明搬运任务", "核对原始视频", "列出待验证项目"],
            ),
        ]
        group = dict(
            id="", title=card["title"], label="新品亮相", brief="机器人亮相", articles=[1, 2], ideas=choices
        )
        trends = dict(
            generated_at=scan["at"],
            failed_sources=[],
            trends=[],
            other_titles=[dict(r, current_rank=r["rank"]) for r in card["reports"]],
        )
        for provider in ("openai", "cloudflare"):
            config = events.ModelConfig(provider, "https://example.org/v1", "test-only", "test")
            for selected, valid in ((True, True), (False, True), (True, False)):
                text = json.dumps(
                    {
                        "events": [
                            dict(
                                group,
                                ideas=choices if valid else [dict(choices[0], outline="无效"), choices[1]],
                            )
                        ]
                    }
                )
                response = {
                    "output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}],
                    "choices": [{"finish_reason": "stop", "message": {"content": text}}],
                }
                with patch("events.requests.Session.post") as send:
                    send.return_value.status_code = 200
                    send.return_value.json.return_value = response
                    archive = events.advance({}, trends, config, [card] if selected else [])
                    send.assert_called_once()
                    self.assertEqual("difference" in str(send.call_args.kwargs["json"]), selected)
                topics.enrich(data, archive)
                self.assertEqual(card["event"]["brief"], "机器人亮相")
                self.assertEqual(card.get("ideas"), choices if selected and valid else None)
                topics.enrich(data, archive, use_ai=False)
                self.assertNotIn("ideas", card)
                self.assertNotIn("event", card)

    def test_delivery_is_independent_and_cannot_leak_secrets(self):
        cfg = dict(
            main.CONFIG,
            TOPICS_ENABLED=True,
            TOPIC_PUSH=True,
            ENABLE_NOTIFICATION=True,
            FEISHU_WEBHOOK_URL="https://example.org/open-apis/bot/secret",
            FEISHU_APP_ID="mock",
            FEISHU_APP_SECRET="private-value",
            FEISHU_OPEN_ID="recipient",
        )
        scan = self.scan(30, rows(("甲", 4), ("乙", 1)))
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("feishu._deliver", side_effect=[True, False, True]) as send,
        ):
            state = Path(tmp) / "sent.json"
            self.assertEqual(
                topics.dispatch(scan, cfg, state), {"topics_group": True, "topics_private": False}
            )
            self.assertEqual(topics.dispatch(scan, cfg, state), {"topics_private": True})
            scan["at"] = self.start.replace(hour=19).isoformat()
            self.assertEqual(topics.dispatch(scan, cfg, state), {})
            self.assertEqual(send.call_count, 3)
            for key in ["secret", "private-value", "recipient"]:
                self.assertNotIn(key, state.read_text())

    def test_disabled_static_skips_generation_and_cleans_previous_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            topics.generate(self.start, [], enabled=True, folder=root)
            self.assertTrue((root / "topics.html").exists())
            self.assertTrue((root / "api/topics.json").exists())
            with patch("topics.replay") as replay:
                topics.generate(self.start, [], enabled=False, folder=root)
                topics.generate(self.start, [], enabled=False, folder=root)
                replay.assert_not_called()
            self.assertFalse((root / "topics.html").exists())
            self.assertFalse((root / "api/topics.json").exists())
        for enabled in (False, True):
            with patch.dict(main.CONFIG, TOPICS_ENABLED=enabled):
                self.assertEqual('href="topics.html"' in main.render_dashboard_html({}, {}), enabled)
                self.assertEqual(
                    'href="topics.html"' in main.render_events_html({}, topics_enabled=enabled), enabled
                )
                self.assertNotIn('href="topics.html"', main.render_dashboard_html({}, {}, daily=True))
        disabled = dict(main.CONFIG, TOPICS_ENABLED=False, TOPIC_PUSH=True, ENABLE_NOTIFICATION=True)
        self.assertEqual(topics.dispatch({"at": "disabled"}, disabled), {})

    def test_static_in_browser(self):
        data = topics.enrich({"scans": [self.scan(0, rows(("甲", 3), ("乙", 4)))], "tracks": {}}, None)
        data["scans"][0]["cards"][0]["title"] += "</script><script>window.bad=1</script>"
        errors = []
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            root = Path(tmp)
            (root / "templates").symlink_to(topics.ROOT / "templates", target_is_directory=True)
            topics.publish(data, root)
            b = pw.chromium.launch()
            p = b.new_page(viewport={"width": 320, "height": 490}, offline=True)
            p.set_default_timeout(4000)
            p.on("pageerror", lambda exc: errors.append(str(exc)))
            p.goto((root / "topics.html").as_uri())
            self.assertFalse(p.evaluate("window.bad"))
            p.locator(".pick").click()
            expect(p.locator("dialog .pitch")).to_have_count(0)
            expect(p.locator("dialog [data-prompt]")).to_be_visible()
            self.assertNotIn("live.js", p.content())
            self.assertNotIn("标题延展", p.locator("dialog").inner_text())
            p.locator("dialog .primary").click()
            expect(p.locator("#edit")).to_be_visible()
            sizes = p.locator("dialog").evaluate(
                "d=>[d.offsetHeight,d.scrollHeight,d.scrollWidth,d.offsetWidth]"
            )
            self.assertEqual(sizes[0], sizes[1])
            self.assertLessEqual(sizes[2], sizes[3])
            self.assertTrue(p.locator(".edit-scroll").evaluate("s=>s.scrollHeight>s.clientHeight"))
            p.locator("#edit select").select_option("准备创作")
            p.locator("#edit textarea").fill("私人备注 <script>")
            p.locator("#edit [type=submit]").click()
            p.locator(".library").click()
            expect(p.locator(".entry")).to_contain_text("私人备注")
            p.reload()
            expect(p.locator(".pill")).to_have_text("准备创作")
            with p.expect_download() as download:
                p.locator(".entry [data-download]").click()
            contents = Path(download.value.path()).read_text()
            self.assertIn("创作提示词", contents)
            self.assertIn("https://example.org/news", contents)
            self.assertNotIn("undefined", contents)
            self.assertNotIn("## AI 选题建议", contents)
            p.locator(".entry [data-remove]").click()
            p.locator('[data-action="cancel"]').click()
            expect(p.locator(".entry")).to_have_count(1)
            p.locator(".entry [data-remove]").click()
            p.locator("#confirm-delete").click()
            expect(p.locator(".entry")).to_have_count(0)
            self.assertEqual(errors, [])
            b.close()
