import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from playwright.sync_api import sync_playwright

import main
from radar import mark_related, previous_groups


class DataTests(unittest.TestCase):
    def test_cluster_preserves_platform_and_qualifiers(self):
        articles = [
            {"title": title, "source": platform} for platform, title in [
                ("甲", "发布会上宣布新产品将在五月正式开售！"),
                ("乙", "发布会上宣布新产品将于五月正式开售"),
                ("甲", "发布会上宣布新产品将在五月正式开售"),
                ("丙", "发布会上宣布新产品将不会在五月正式开售"),
                ("甲", "新产品在京公布正式零售价格为 1599 元"),
                ("乙", "新产品在京公布正式零售价格为 1699 元"),
            ]
        ]
        mark_related(articles)
        self.assertEqual(articles[0]["cluster"], articles[1]["cluster"])
        for t in articles[2:]:
            self.assertNotIn("cluster", t)

    def test_no_ambiguous_rename(self):
        self.assertEqual(previous_groups(["GPT 新组"], ["GPT 甲", "GPT 乙"]), {})
        self.assertEqual(previous_groups(["GPT 甲", "GPT 乙"], ["gpt"]), {})

    def test_group_identity_across_renames(self):
        def sync(h, word, day):
            return main.update_history_data(
                h, [{"word": word, "count": day}], [], datetime(2026, 12, day)
            )
        first = sync({}, "chatgpt openai", 26)
        renamed = sync(first, "openai gpt", 27)
        renamed = sync(renamed, "GPT", 28)
        self.assertEqual(renamed["series"][0]["id"], "chatgpt openai")
        self.assertEqual([p["match_count"] for p in renamed["series"][0]["points"]], [26, 27, 28])
        self.assertEqual(renamed["legacy_keywords"], ["chatgpt openai"])

    def test_compare_adjacent_ranks_not_best_or_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            before = root / "output/2026年12月28日/txt"
            today = root / "output/2026年12月29日/txt"
            before.mkdir(parents=True)
            today.mkdir(parents=True)
            (root / "words").write_text("新闻", encoding="utf-8")
            (before / "23时45分.txt").write_text("a | 甲\n12. 新闻A\n", encoding="utf-8")
            (today / "00时04分.txt").write_text("a | 甲\n2. 新闻A\n4. 新闻B\n\nb | 乙\n1. 新闻A\n", encoding="utf-8")

            def snapshot(time):
                data, *_ = main.generate_api_data(
                    SimpleNamespace(rank_threshold=5), {"a": "甲", "b": "乙"}, [],
                    datetime.fromisoformat("2026-12-29T" + time + ":00+08:00"),
                )
                articles = {(a["source"], a["title"]): a for a in data["trends"][0]["titles"]}
                return data, articles

            initial = os.getcwd()
            try:
                os.chdir(root)
                with patch.dict(os.environ, {"FREQUENCY_WORDS_PATH": "words"}):
                    data, rows = snapshot("00:04")
                    self.assertEqual(data["total_new_titles"], 1)
                    self.assertEqual(rows["甲", "新闻A"]["previous_rank"], 12)
                    self.assertIsNone(rows["乙", "新闻A"]["previous_rank"])
                    self.assertTrue(rows["甲", "新闻B"]["is_new"])
                    (today / "01时00分.txt").write_text("a | 甲\n9. 新闻A\n", encoding="utf-8")
                    (today / "02时00分.txt").write_text("a | 甲\n2. 新闻A\n5. 新闻B\n", encoding="utf-8")
                    data, rows = snapshot("02:00")
                    self.assertEqual(rows["甲", "新闻A"]["previous_rank"], 9)
                    self.assertEqual(rows["甲", "新闻A"]["current_rank"], 2)
                    self.assertEqual(rows["甲", "新闻A"]["ranks"], [2, 9])
                    self.assertEqual(rows["甲", "新闻A"]["run"]["samples"], 4)
                    self.assertEqual(rows["甲", "新闻A"]["run"]["since"], "2026-12-28T23:45:00+08:00")
                    self.assertFalse(rows["甲", "新闻B"]["is_new"])
                    self.assertIsNone(rows["乙", "新闻A"]["current_rank"])
            finally:
                os.chdir(initial)


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.tmp.name) / "index.html"
        data = {
            "generated_at": "2026-12-29T00:04:00+08:00",
            "compared_at": "2026-12-28T13:45:00+08:00",
            "total_titles_processed": 5,
            "total_new_titles": 2,
            "keyword_groups": ["openai gpt", "智驾", "金价"],
            "trends": [
                {"keyword_group": "openai gpt", "match_count": 1, "titles": [
                    {"title": "OpenAI 新闻", "source": "甲", "ranks": [1, 2, 10],
                     "current_rank": 2, "previous_rank": 10}]},
                {"keyword_group": "智驾", "match_count": 1, "titles": [
                    {"title": "智驾新闻", "source": "乙", "ranks": [1, 3],
                     "current_rank": 3, "previous_rank": 1}]},
            ],
            "other_titles": [
                {"title": "A股行情", "source": "丙", "url": "https://example.com/1",
                 "is_new": True, "ranks": [3], "cluster": 0},
                {"title": "A股行情", "source": "丁", "url": "https://example.com/2",
                 "is_new": True, "ranks": [4], "cluster": 0},
                {"title": "第五条新闻", "source": "乙", "ranks": [1, 2],
                 "previous_rank": 2, "current_rank": 1},
            ],
        }
        history = {
            "legacy_keywords": ["chatgpt openai", "金价"],
            "series": [{"keyword_group": "openai gpt", "id": "chatgpt openai", "points": []}],
        }
        cls.path.write_text(main.render_dashboard_html(data, history), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.tmp.cleanup()

    def setUp(self):
        self.page = self.browser.new_page(reduced_motion="reduce")
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto(self.path.as_uri())

    def tearDown(self):
        self.page.close()
        self.assertFalse(self.errors)

    def test_saved_all_and_saved_subset(self):
        page = self.page
        for old, current in [(["chatgpt openai", "金价"], ["openai gpt", "智驾", "金价"]),
                             (["chatgpt openai"], ["openai gpt"]), ([], [])]:
            page.evaluate("s => localStorage.setItem('trendradar.navigation-keywords',s)", json.dumps(old))
            page.reload()
            self.assertCountEqual(page.locator("#keyword-nav .nav-label").all_text_contents(), current)
        page.locator("#customize-keywords").click()
        page.locator("#select-all-keywords").click()
        page.reload()
        self.assertEqual(page.locator(".news-item").count(), 2)
        self.assertEqual(page.locator(".nav-label").count(), 3)

    def test_search_and_unmerge(self):
        page = self.page
        page.locator("#search").fill("A股")
        self.assertTrue(page.locator("#empty-state").is_visible())
        page.locator("#search-all").click()
        self.assertEqual(page.locator(".news-item").count(), 1)
        page.locator(".related summary").click()
        self.assertEqual(page.locator(".related li a").count(), 2)
        page.locator("#merge-similar").click()
        self.assertEqual(page.locator(".news-item").count(), 2)
        page.locator("#source-filter").select_option(label="丁")
        page.locator("#merge-similar").click()
        self.assertEqual(page.locator(".news-item").count(), 1)
        self.assertEqual(page.locator(".news-title a").get_attribute("href"), "https://example.com/2")
        self.assertEqual(page.locator(".related").count(), 0)
        page.locator("#reset-filters").click()
        self.assertEqual(page.locator(".news-item").count(), 4)
        page.locator("#new-only").check()
        self.assertEqual(page.locator(".news-item").count(), 1)

    def test_rising_order_deep_link_and_navigation(self):
        page = self.page
        page.goto(self.path.as_uri() + "#rising")
        page.locator(".news-item .delta").first.wait_for()
        self.assertEqual(page.locator(".news-item .delta").all_text_contents(), ["8", "1"])
        page.locator("#sort-order").select_option("rank")
        self.assertEqual(page.locator(".news-item .delta").all_text_contents(), ["1", "8"])
        page.locator("#keyword-nav a", has_text="智驾").click()
        self.assertEqual(page.locator('.view[aria-pressed="true"]').get_attribute("data-view"), "following")
        self.assertIn("智驾新闻", page.locator("#trend-list").inner_text())
