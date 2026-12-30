import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

import main
from notifications import following_groups, message_batches, wait_for_publication


def article(title, source, rank, **extra):
    return dict({
        "title": title, "source": source, "url": "https://example.org/news",
        "ranks": [rank], "current_rank": rank, "is_new": False,
        "time_info": "08时54分", "appearance_count": 1,
    }, **extra)


def response(**values):
    return Mock(status_code=200, ok=True, json=Mock(return_value=values))


class NotificationTests(unittest.TestCase):
    def setUp(self):
        self.base = "https://example.org/radar"
        self.data = {
            "generated_at": "2026-12-29T08:54:08+08:00",
            "total_titles_processed": 399, "total_new_titles": 49,
            "failed_sources": ["weibo"],
            "report_image_url": self.base + "/img/news.jpg?v=20261229085408",
            "other_titles": [article("未关注的新闻", "丁", 1)],
            "trends": [{"keyword_group": "人工智能", "match_count": 3, "titles": [
                article("旧报道", "甲", 7, current_rank=None),
                article("同题的另一条报道", "乙", 4, cluster=0, is_new=True),
                article("新模型发布", "丙", 1, cluster=0, appearance_count=2,
                        time_info="[08时04分 ~ 08时54分]"),
            ]}],
        }
        settings = {
            "ENABLE_NOTIFICATION": True, "BASE_URL": self.base + "/",
            "WEWORK_WEBHOOK_URL": "https://example.org/wework",
            "FEISHU_WEBHOOK_URL": "https://example.org/flow",
            "FEISHU_APP_ID": "", "FEISHU_APP_SECRET": "", "FEISHU_OPEN_ID": "",
            "DINGTALK_WEBHOOK_URL": "", "TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": "",
            "BATCH_SEND_INTERVAL": 0, "MESSAGE_BATCH_SIZE": 4000, "SHOW_VERSION_UPDATE": True,
            "SILENT_PUSH": {"ENABLED": False},
        }
        config = patch.dict(main.CONFIG, settings)
        config.start()
        self.addCleanup(config.stop)
        post = patch("notifications.requests.post")
        self.post = post.start()
        self.addCleanup(post.stop)
        self.post.return_value = response(errcode=0, code=0)

    def send(self, mode="daily", **options):
        report_type = main.NewsAnalyzer.MODE_STRATEGIES[mode]["report_type"]
        return main.send_to_webhooks(self.data, report_type, mode, **options)

    def test_both_channels_use_same_overview_merged_headlines_and_versioned_links(self):
        self.assertEqual(self.send(), {"wework": True, "feishu": True})
        wework, feishu = [call.kwargs["json"] for call in self.post.call_args_list]
        self.assertEqual(wework["msgtype"], "markdown")
        self.assertEqual(feishu["msg_type"], "text")
        body = wework["markdown"]["content"]
        self.assertEqual(feishu["content"], {
            "total_titles": 399, "timestamp": "2026-12-29 08:54:08",
            "report_type": "当日汇总", "text": body,
        })
        for text in ("今日概览", "北京时间", "今日新闻总量 399 条", "本次新增 49 条",
                     "我的关注", "3 条匹配新闻 · 合并后 2 条", "人工智能", "🔥 NEW",
                     "最高排名 1", "上榜 2 次", "2 家平台报道", "08时04分 ~ 08时54分",
                     "weibo", self.base + "/?v=20261229085408#following", self.data["report_image_url"]):
            self.assertIn(text, body)
        self.assertLess(body.index("新模型发布"), body.index("旧报道"))
        self.assertEqual(body.count("新模型发布"), 1)
        self.assertNotIn("同题的另一条报道", body)
        self.assertNotIn("未关注的新闻", body)

    def test_mode_filtering_precedes_merging(self):
        self.send("current")
        body = self.post.call_args_list[0].kwargs["json"]["markdown"]["content"]
        self.assertNotIn("旧报道", body)
        self.assertIn("新模型发布", body)
        self.post.reset_mock()
        self.send("incremental")
        body = self.post.call_args_list[0].kwargs["json"]["markdown"]["content"]
        self.assertIn("同题的另一条报道", body)
        self.assertNotIn("新模型发布", body)
        self.post.reset_mock()
        self.data["trends"][0]["titles"][1]["is_new"] = False
        self.assertEqual(self.send("incremental"), {})
        self.post.assert_not_called()

    def test_all_channels_select_the_same_headlines_across_crawls(self):
        main.CONFIG.update(
            ENABLE_CRAWLER=True, PLATFORMS=[{"id": "a", "name": "甲"}], BASE_URL="",
            DINGTALK_WEBHOOK_URL="https://example.org/dingtalk",
            TELEGRAM_BOT_TOKEN="test-bot", TELEGRAM_CHAT_ID="test-chat",
        )
        self.post.return_value = response(errcode=0, code=0, ok=True)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        Path("words.txt").write_text("AI", encoding="utf-8")
        headlines = {"AI 续榜", "AI 首轮新增", "AI 次轮新增", "AI 恢复后上榜"}

        def check(at, titles, mode, expected, added=()):
            main.CONFIG["REPORT_MODE"] = mode
            rows = {title: {"ranks": [i]} for i, title in enumerate(titles, 1)}
            crawl = ({"a": rows} if rows else {}, {"a": "甲"}, [] if rows else ["a"])
            self.post.reset_mock()
            with (
                patch("main.get_beijing_time", return_value=datetime.fromisoformat(at + ":00+08:00")),
                patch.object(main.DataFetcher, "crawl_websites", return_value=crawl) as fetch,
                patch.object(sys, "argv", ["main.py", "--prepare-notifications", "pending.json"]),
            ):
                main.main()
            fetch.assert_called_once()
            self.post.assert_not_called()
            with patch.object(sys, "argv", ["main.py", "--notify-published", "pending.json"]):
                main.main()
            if not expected:
                self.post.assert_not_called()
                return
            self.assertEqual(self.post.call_count, 4)
            wework, feishu, dingtalk, telegram = [call.kwargs["json"] for call in self.post.call_args_list]
            for body, badge in [
                (wework["markdown"]["content"], " NEW"), (feishu["content"]["text"], " NEW"),
                (dingtalk["markdown"]["text"], "🆕 "), (telegram["text"], "🆕 "),
            ]:
                self.assertEqual({title for title in headlines if title in body}, set(expected))
                self.assertEqual({title for title in headlines if any(
                    title in line and badge in line for line in body.splitlines()
                )}, set(added))
                self.assertNotIn("无关内容", body)

        with (
            patch.dict(os.environ, FREQUENCY_WORDS_PATH="words.txt", GITHUB_ACTIONS="true"),
            patch.object(main.NewsAnalyzer, "_check_version_update"),
            patch("main.generate_image_from_html", return_value=None),
            redirect_stdout(None),
        ):
            check("2026-12-28T23:45", ["AI 续榜"], "incremental", [])
            first = ["AI 续榜", "AI 首轮新增"]
            check("2026-12-29T00:10", first, "incremental", first[1:], first[1:])
            check("2026-12-29T00:10", first, "daily", first, first[1:])
            second = ["AI 续榜", "AI 次轮新增"]
            check("2026-12-29T01:10", second, "daily", first + second[1:], second[1:])
            check("2026-12-29T01:10", second, "current", second, second[1:])
            check("2026-12-29T01:10", second, "incremental", second[1:], second[1:])
            check("2026-12-29T02:10", first, "incremental", [])
            check("2026-12-29T03:10", [], "current", [])
            check("2026-12-29T04:10", ["AI 恢复后上榜"], "incremental", [])
            check("2026-12-30T00:10", ["其他"], "daily", [])
            check("2026-12-30T01:10", ["无关内容"], "daily", [])

    @patch("main.wait_for_publication")
    def test_dingtalk_and_telegram_keep_each_source_without_other_channels(self, wait):
        main.CONFIG.update(
            WEWORK_WEBHOOK_URL="", FEISHU_WEBHOOK_URL="",
            DINGTALK_WEBHOOK_URL="https://example.org/dingtalk",
            TELEGRAM_BOT_TOKEN="test-bot", TELEGRAM_CHAT_ID="test-chat",
        )
        self.post.return_value = response(errcode=0, ok=True)
        for mode in ("current", "incremental"):
            with self.subTest(mode=mode):
                self.post.reset_mock()
                self.assertEqual(self.send(mode, wait_for_pages=True), {"dingtalk": True, "telegram": True})
                ding, telegram = [call.kwargs["json"] for call in self.post.call_args_list]
                for body in (ding["markdown"]["text"], telegram["text"]):
                    self.assertNotIn("旧报道", body)
                    self.assertIn("同题的另一条报道", body)
                    self.assertEqual("新模型发布" in body, mode == "current")
                    self.assertEqual("本次新增热点新闻" in body, mode == "current")
        wait.assert_not_called()

    def test_batches_preserve_each_news_once_and_include_headers_in_byte_limit(self):
        titles = [article(f"消息编号{i:03d}🚀", "甲", i) for i in range(1, 53)]
        titles.append(article("最后一条" + "中" * 3000, "乙", 53))
        titles[0]["url"] = "javascript:alert(1)"
        self.data["trends"][0]["titles"] = titles
        groups = following_groups(self.data, "daily")
        batches = message_batches(self.data, groups, "当日汇总", self.base, None, 680)
        self.assertGreater(len(batches), 2)
        for i, batch in enumerate(batches, 1):
            self.assertLessEqual(len(batch.encode()), 680)
            self.assertIn(f"第 {i}/{len(batches)} 批", batch)
            self.assertIn("人工智能", batch)
            self.assertNotIn("�", batch)
        joined = "".join(batches)
        self.assertNotIn("javascript:", joined)
        self.assertIn("最后一条", joined)
        for title in titles[:-1]:
            self.assertEqual(joined.count(title["title"]), 1)

    def test_feishu_group_card_and_application_errors_are_isolated(self):
        main.CONFIG["FEISHU_WEBHOOK_URL"] = "https://example.org/open-apis/bot/v2/hook/test"
        self.post.side_effect = [response(errcode=93000), response(StatusCode=0)]
        self.assertEqual(self.send(), {"wework": False, "feishu": True})
        payload = json.loads(self.post.call_args.kwargs["data"])
        self.assertEqual(payload["msg_type"], "interactive")
        self.assertEqual(payload["card"]["schema"], "2.0")
        self.assertIn("新模型发布", json.dumps(payload["card"]["body"], ensure_ascii=False))
        self.post.side_effect = [response(errcode=0), response(code=19024)]
        self.assertEqual(self.send(), {"wework": True, "feishu": False})

    def test_notify_cli_fails_with_a_summary_instead_of_a_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            pending = Path(tmp) / "pending.json"
            pending.write_text('{"api_data": {}, "report_type": "当日汇总", "mode": "daily"}', encoding="utf-8")
            with (
                patch.dict(main.CONFIG, ENABLE_CRAWLER=True),
                patch.object(sys, "argv", ["main.py", "--notify-published", str(pending)]),
                patch("main.send_to_webhooks", return_value={"feishu": False}) as send,
                self.assertRaisesRegex(SystemExit, "本轮有通知未送达"),
            ):
                main.main()
            send.assert_called_once_with(api_data={}, report_type="当日汇总", mode="daily", wait_for_pages=True)

    @patch("main.PushRecordManager")
    def test_notifications_off_silent_window_and_record_only_success(self, manager):
        main.CONFIG["ENABLE_NOTIFICATION"] = False
        self.assertEqual(self.send(), {})
        main.CONFIG.update(ENABLE_NOTIFICATION=True, SILENT_PUSH={
            "ENABLED": True, "ONCE_PER_DAY": True, "TIME_RANGE": {"START": "08:00", "END": "20:00"},
        })
        record = manager.return_value
        record.is_in_time_range.return_value = False
        self.assertEqual(self.send(), {})
        record.is_in_time_range.return_value = True
        record.has_pushed_today.return_value = True
        self.assertEqual(self.send(), {})
        self.post.assert_not_called()
        record.has_pushed_today.return_value = False
        self.post.side_effect = [response(errcode=1), response(code=1), response(errcode=0), response(code=0)]
        self.send()
        record.record_push.assert_not_called()
        self.send()
        record.record_push.assert_called_once_with("当日汇总")

    @patch("notifications.time.sleep")
    @patch("notifications.requests.get")
    def test_publication_uses_this_snapshot_and_handles_delay(self, get, sleep):
        get.side_effect = [response(generated_at="old"), response(generated_at=self.data["generated_at"])]
        self.assertTrue(wait_for_publication(self.base, self.data["generated_at"]))
        sleep.assert_called_once()
        get.side_effect = None
        get.return_value = response(generated_at="old")
        self.send(wait_for_pages=True)
        self.assertIn("链接内容可能稍有延迟", self.post.call_args.kwargs["json"]["content"]["text"])

    def test_local_report_without_image_does_not_link_to_old_screenshot(self):
        analyzer = main.NewsAnalyzer.__new__(main.NewsAnalyzer)
        analyzer.report_mode = "daily"
        analyzer.update_info = analyzer.proxy_url = None
        with (
            patch.dict(main.CONFIG, ENABLE_CRAWLER=True),
            patch.object(analyzer, "_crawl_data", return_value=({}, {}, [])),
            patch.object(analyzer, "_generate_reports", return_value=None),
            patch("main.generate_static_api_files", return_value=(self.data, None)),
        ):
            analyzer.run()
        body = self.post.call_args.kwargs["json"]["content"]["text"]
        self.assertIn("新模型发布", body)
        self.assertIn("#following", body)
        self.assertNotIn("img/news.jpg", body)

    def test_actions_crawls_once_and_notifies_despite_model_outage(self):
        stamp = datetime.fromisoformat("2026-12-29T08:54:08+08:00")
        main.CONFIG.update(ENABLE_CRAWLER=True, REPORT_MODE="daily", PLATFORMS=[{"id": "a"}, {"id": "b"}])
        previous = "a | 甲\n3. AI 旧报道\n\nb | 乙\n2. 其他新闻\n"
        results = {"a": {"AI 旧报道": {"ranks": [1]}, "AI 新报道": {"ranks": [2]}}}
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {"FREQUENCY_WORDS_PATH": "keywords.txt", "GITHUB_ACTIONS": "true"}),
            patch.object(main.NewsAnalyzer, "_check_version_update"),
            patch("main.get_beijing_time", return_value=stamp),
            patch.object(main.DataFetcher, "crawl_websites",
                         return_value=(results, {"a": "甲", "b": "乙"}, ["b"])) as crawl,
            patch("notifications.requests.get", return_value=response(generated_at=stamp.isoformat())),
        ):
            cwd = os.getcwd()
            try:
                os.chdir(tmp)
                folder = Path("output/2026年12月28日/txt")
                folder.mkdir(parents=True)
                (folder / "23时48分.txt").write_text(previous, encoding="utf-8")
                Path("keywords.txt").write_text("AI", encoding="utf-8")
                with patch.object(sys, "argv", ["main.py", "--prepare-notifications", "pending.json"]):
                    main.main()
                self.post.assert_not_called()
                self.assertTrue(Path("img/news.jpg").exists())
                pending = Path("pending.json").read_text(encoding="utf-8")
                self.assertNotIn(main.CONFIG["WEWORK_WEBHOOK_URL"], pending)
                data = json.loads(Path("api/trends.json").read_text(encoding="utf-8"))
                self.assertEqual(data["total_new_titles"], 1)
                with (
                    patch.dict(os.environ, EVENT_API_URL="https://example.org/v1",
                               EVENT_API_KEY="test-only", EVENT_MODEL_ID="test-model"),
                    patch("events.requests.Session.post", return_value=Mock(status_code=503)) as model,
                    patch("events._warn") as warn,
                    patch.object(sys, "argv", ["main.py", "--update-events"]),
                ):
                    main.main()
                model.assert_called_once()
                warn.assert_called_once()
                self.assertIn("模型服务返回 HTTP 503。模型服务暂不可用。", warn.call_args.args[0])
                self.assertIn("AI 新报道", Path("index.html").read_text(encoding="utf-8"))
                self.assertEqual(pending, Path("pending.json").read_text(encoding="utf-8"))
                with patch.object(sys, "argv", ["main.py", "--notify-published", "pending.json"]):
                    main.main()
                crawl.assert_called_once()
                self.assertEqual(self.post.call_count, 2)
                body = self.post.call_args.kwargs["json"]["content"]["text"]
                self.assertIn(data["report_image_url"], body)
                self.assertIn("AI 旧报道", body)
                self.assertIn("AI 新报道", body)
                self.assertIn("未更新来源 b", body)
                self.assertEqual(body.count("NEW"), 1)
            finally:
                os.chdir(cwd)
