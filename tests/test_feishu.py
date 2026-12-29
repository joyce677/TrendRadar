import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import requests
import yaml

import feishu
import main

ROOT = Path(__file__).resolve().parents[1]
WEBHOOK = "https://open.feishu.cn/open-apis/bot/v2/hook/offline-only"
APP = {"FEISHU_APP_ID": "cli_offline", "FEISHU_APP_SECRET": "test-only-app-secret",
       "FEISHU_OPEN_ID": "ou_only_for_tests"}
TOKEN = "example-ephemeral-token"


def ok(**fields):
    return Mock(status_code=200, json=Mock(return_value={"code": 0, **fields}))


def snapshot(size=3):
    titles = [
        {"source": f"来源{i}", "title": f"消息{i:03d}🔖", "url": f"https://example.org/{i}",
         "ranks": [i], "current_rank": i if i > 1 else None, "is_new": i == 3}
        for i in range(1, size + 1)
    ]
    return {
        "generated_at": "2026-12-29T00:54:08+00:00", "total_titles_processed": 399,
        "total_new_titles": 49, "report_image_url": "https://example.org/img/news.jpg?v=1",
        "failed_sources": ["weibo"], "trends": [{"keyword_group": "科技", "titles": titles}],
    }


def rows_of(card):
    for block in card["body"]["elements"]:
        if block["tag"] == "column_set" and block["columns"][0]["width"].endswith("px"):
            number, content = block["columns"]
            yield (number["elements"][0]["content"], *(e["content"] for e in content["elements"]))


class FeishuTests(unittest.TestCase):
    def setUp(self):
        config = patch.dict(main.CONFIG, **APP, FEISHU_WEBHOOK_URL=WEBHOOK, ENABLE_NOTIFICATION=True,
                            WEWORK_WEBHOOK_URL="", DINGTALK_WEBHOOK_URL="", TELEGRAM_BOT_TOKEN="",
                            TELEGRAM_CHAT_ID="", SILENT_PUSH={"ENABLED": False}, BATCH_SEND_INTERVAL=0,
                            BASE_URL="https://example.org/radar/")
        config.start()
        self.addCleanup(config.stop)
        post = patch("requests.post", side_effect=self.reply)
        self.post = post.start()
        self.addCleanup(post.stop)
        offline = patch("requests.sessions.Session.request", side_effect=AssertionError("禁止联网"))
        offline.start()
        self.addCleanup(offline.stop)

    def reply(self, url, **kwargs):
        return ok(access_token=TOKEN) if url == feishu.TOKEN_URL else ok()

    def send(self, data, mode="daily", **kwargs):
        return main.send_to_webhooks(data, main.NewsAnalyzer.MODE_STRATEGIES[mode]["report_type"], mode, **kwargs)

    def direct_cards(self):
        webhook, direct, tokens = [], [], []
        for call in self.post.call_args_list:
            url, opts = call.args[0], call.kwargs
            self.assertFalse(opts["allow_redirects"])
            if url == feishu.TOKEN_URL:
                tokens.append(opts["data"])
                continue
            payload = json.loads(opts["data"])
            self.assertEqual(payload["msg_type"], "interactive")
            if url == WEBHOOK:
                self.assertLessEqual(len(opts["data"]), 20000)
                self.assertNotIn("Authorization", opts["headers"])
                self.assertNotIn("receive_id", payload)
                webhook.append(payload["card"])
            else:
                self.assertEqual(url, "https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=open_id")
                self.assertLessEqual(len(opts["data"]), 30000)
                self.assertEqual(opts["headers"]["Authorization"], "Bearer " + TOKEN)
                self.assertEqual(payload["receive_id"], APP["FEISHU_OPEN_ID"])
                direct.append(json.loads(payload["content"]))
        self.assertEqual(tokens, [{"grant_type": "client_credentials", "client_id": APP["FEISHU_APP_ID"],
                                   "client_secret": APP["FEISHU_APP_SECRET"], "scope": "im:message:send_as_bot"}])
        self.assertEqual(webhook, direct)
        return direct

    def test_same_card_in_both_chats_all_modes_and_each_source(self):
        data = snapshot()
        for item in data["trends"][0]["titles"][1:]:
            item["cluster"] = 0
        for mode, expected in [("daily", [1, 2, 3]), ("current", [2, 3]), ("incremental", [3])]:
            with self.subTest(mode=mode):
                self.post.reset_mock()
                self.assertEqual(self.send(data, mode), {"feishu": True, "feishu_private": True})
                card, = self.direct_cards()
                self.assertEqual(card["schema"], "2.0")
                self.assertEqual(card["body"]["elements"][0]["img_key"], feishu.BANNER)
                rows = list(rows_of(card))
                self.assertEqual(len(rows), len(expected))
                for (_, link, meta), i in zip(rows, expected):
                    self.assertIn(f"[消息{i:03d}🔖](https://example.org/{i})", link)
                    self.assertIn(f"科技 · 来源{i} · 最高排名 {i}", meta)
                    self.assertEqual("NEW" in meta, i == 3)
                detail = json.dumps(card, ensure_ascii=False)
                for value in ["**399**", "**+49**", "12 月 29 日  08:54", "未更新来源 weibo",
                              "https://example.org/radar/?v=20261229085408#following", data["report_image_url"]]:
                    self.assertIn(value, detail)
                for private in [*APP.values(), WEBHOOK, TOKEN]:
                    self.assertNotIn(private, detail)

    def test_batches_fit_wire_limits_and_preserve_global_numbering(self):
        for count, length in [(25, 5), (12, 4500)]:
            with self.subTest(length=length):
                self.post.reset_mock()
                data = snapshot(count)
                for row in data["trends"][0]["titles"]:
                    row["url"] += "/" + "x" * length
                self.send(data)
                cards = self.direct_cards()
                self.assertGreater(len(cards), 1)
                titles = []
                for i, card in enumerate(cards, 1):
                    self.assertIn(f"第 {i} / {len(cards)} 批", card["config"]["summary"]["content"])
                    items = list(rows_of(card))
                    self.assertTrue(0 < len(items) <= 10)
                    for number, title, _ in items:
                        titles.append(title)
                        self.assertIn(f"**{len(titles):02d}**", number)
                        self.assertIn(f"消息{len(titles):03}🔖", title)
                        self.assertIn("x" * length, title)
                self.assertEqual(len(titles), count)

    def test_private_alone_uses_publication_check_and_published_links(self):
        main.CONFIG["FEISHU_WEBHOOK_URL"] = ""
        data = snapshot()
        del data["report_image_url"]
        with patch("main.wait_for_publication", return_value=False) as wait, patch("feishu.Path.is_file", return_value=False):
            self.assertEqual(self.send(data, wait_for_pages=True), {"feishu_private": True})
        wait.assert_called_once_with(main.CONFIG["BASE_URL"], data["generated_at"])
        body = json.loads(self.post.call_args.kwargs["data"])["content"]
        self.assertIn("链接内容可能稍有延迟", body)
        self.assertNotIn("events.html", body)
        self.assertNotIn("查看长图", body)
        with patch("feishu.Path.is_file", return_value=True):
            self.send(data)
        self.assertIn("https://example.org/radar/events.html", json.loads(self.post.call_args.kwargs["data"])["content"])

    def test_extreme_article_does_not_drop_the_rest_or_inject_card_markup(self):
        data = snapshot()
        first, second, _ = data["trends"][0]["titles"]
        first.update(title="第一条<at id=all></at>" + "新" * 9000, url="https://example.org/" + "a" * 25000)
        second["url"] = "javascript:alert(1)"
        self.send(data)
        cards = self.direct_cards()
        rows = [row for card in cards for row in rows_of(card)]
        self.assertEqual(len(rows), 3)
        self.assertIn("第一条", rows[0][1])
        self.assertIn("消息003", rows[2][1])
        for unsafe in ("javascript:", "<at id=", "�"):
            self.assertNotIn(unsafe, str(rows))

    def test_no_matches_no_requests_and_partial_app_keeps_group(self):
        self.assertEqual(self.send(snapshot(2), "incremental"), {})
        self.post.assert_not_called()
        main.CONFIG["FEISHU_APP_SECRET"] = ""
        self.assertEqual(self.send(snapshot()), {"feishu": True})
        self.post.assert_called_once()
        self.assertEqual(self.post.call_args.args[0], WEBHOOK)

    def test_channel_failures_are_isolated_and_redacted(self):
        secret = " ".join([*APP.values(), TOKEN, WEBHOOK])
        for replies, expected in [
            ([requests.Timeout(secret), ok(access_token=TOKEN), ok()], (False, True)),
            ([ok(), ok(code=20068, error_description=secret)], (True, False)),
            ([ok(), ok()], (True, False)),
            ([ok(), ok(access_token=TOKEN), ok(code=230013, msg=secret)], (True, False)),
            ([ok(), Mock(status_code=307)], (True, False)),
        ]:
            self.post.side_effect = replies
            with redirect_stdout(io.StringIO()) as log:
                result = self.send(snapshot())
            self.assertEqual(result, dict(zip(["feishu", "feishu_private"], expected)))
            for private in [*APP.values(), TOKEN, WEBHOOK]:
                self.assertNotIn(private, log.getvalue())

    def test_secrets_only_in_notify_step_not_in_pending_report(self):
        steps = yaml.safe_load((ROOT / ".github/workflows/crawler.yml").read_text())["jobs"]["crawl"]["steps"]
        for key in [*APP, "FEISHU_WEBHOOK_URL"]:
            step, = [s for s in steps if key in str(s)]
            self.assertEqual(step["id"], "notify")
            self.assertEqual(step["env"][key], "${{ secrets." + key + " }}")
        with patch.dict(os.environ, **APP, FEISHU_WEBHOOK_URL=WEBHOOK), redirect_stdout(io.StringIO()) as log:
            loaded = main.load_config()
        self.assertEqual({k: loaded[k] for k in APP}, APP)
        data = dict(snapshot(), other_titles=[])
        with (tempfile.TemporaryDirectory() as tmp, patch.dict(main.CONFIG, ENABLE_CRAWLER=True),
              patch.object(main.NewsAnalyzer, "_check_version_update"),
              patch.object(main.NewsAnalyzer, "_crawl_data", return_value=({}, {}, [])),
              patch.object(main.NewsAnalyzer, "_generate_reports"),
              patch("main.generate_static_api_files", return_value=(data, None))):
            pending = Path(tmp) / "report.json"
            main.NewsAnalyzer().run(pending)
            for private in [*APP.values(), TOKEN, WEBHOOK]:
                self.assertNotIn(private, log.getvalue() + pending.read_text())
        self.post.assert_not_called()
