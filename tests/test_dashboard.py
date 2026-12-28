import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import pytz
from playwright.sync_api import sync_playwright

from main import (
    generate_api_data,
    generate_static_api_files,
    render_dashboard_html,
    update_history_data,
)


class HistoryDataTests(unittest.TestCase):
    def test_upserts_today_and_keeps_seven_days(self):
        timezone = pytz.timezone("Asia/Shanghai")
        today = timezone.localize(datetime(2026, 12, 28, 20, 0))
        old_points = [
            {
                "date": (today.date() - timedelta(days=offset)).isoformat(),
                "match_count": offset,
                "complete": True,
                "failed_sources": [],
            }
            for offset in range(8, 0, -1)
        ]
        history = {
            "series": [{"keyword_group": "人工智能", "points": old_points}]
        }

        updated = update_history_data(
            history, [{"word": "人工智能", "count": 12}], [], today
        )
        points = updated["series"][0]["points"]

        self.assertEqual(updated["window_days"], 7)
        self.assertEqual(len(points), 7)
        self.assertEqual(points[0]["date"], "2026-12-22")
        self.assertEqual(points[-1]["date"], "2026-12-28")
        self.assertEqual(points[-1]["match_count"], 12)

        updated_again = update_history_data(
            updated, [{"word": "人工智能", "count": 15}], [], today
        )
        self.assertEqual(len(updated_again["series"][0]["points"]), 7)
        self.assertEqual(updated_again["series"][0]["points"][-1]["match_count"], 15)

    def test_marks_partial_source_failures(self):
        timezone = pytz.timezone("Asia/Shanghai")
        updated = update_history_data(
            {},
            [{"word": "黄金", "count": 3}],
            ["baidu", "weibo", "baidu"],
            timezone.localize(datetime(2026, 12, 28, 8, 0)),
        )

        point = updated["series"][0]["points"][0]
        self.assertFalse(point["complete"])
        self.assertEqual(point["failed_sources"], ["baidu", "weibo"])


class StaticGenerationTests(unittest.TestCase):
    def test_api_uses_configured_platforms_and_keeps_existing_shape(self):
        class Analyzer:
            rank_threshold = 5

        stats = [
            {
                "word": "人工智能",
                "count": 1,
                "titles": [
                    {
                        "title": "新模型发布",
                        "source_name": "自定义来源",
                        "mobileUrl": "",
                        "url": "https://example.com/model",
                        "ranks": [1],
                        "is_new": True,
                        "count": 1,
                        "time_display": "20时00分",
                    }
                ],
            }
        ]

        with (
            patch("main.read_all_today_titles", return_value=({}, {}, {})) as read_titles,
            patch("main.detect_latest_new_titles", return_value={}) as detect_new,
            patch("main.load_frequency_words", return_value=([], [])),
            patch("main.count_word_frequency", return_value=(stats, 1)),
        ):
            api_data, _, _, failed_ids, _ = generate_api_data(
                Analyzer(), {"custom-source": "自定义来源"}, ["other-source"]
            )

        read_titles.assert_called_once_with(["custom-source"])
        detect_new.assert_called_once_with(["custom-source"])
        self.assertEqual(
            set(api_data),
            {"generated_at", "total_titles_processed", "failed_sources", "trends"},
        )
        self.assertEqual(failed_ids, ["other-source"])
        self.assertEqual(api_data["trends"][0]["keyword_group"], "人工智能")

    def test_generates_page_and_history_from_one_crawl(self):
        class Analyzer:
            def __init__(self):
                self.crawl_count = 0

            def _crawl_data(self):
                self.crawl_count += 1
                return {}, {"custom-source": "自定义来源"}, []

        analyzer = Analyzer()
        api_data = {
            "generated_at": "2026-12-28T20:00:00+08:00",
            "total_titles_processed": 0,
            "failed_sources": [],
            "trends": [],
        }
        stats = [{"word": "人工智能", "count": 0, "titles": []}]

        with tempfile.TemporaryDirectory() as temp_dir:
            original_cwd = os.getcwd()
            try:
                os.chdir(temp_dir)
                with (
                    patch(
                        "main.generate_api_data",
                        return_value=(api_data, stats, 0, [], {"custom-source": "自定义来源"}),
                    ) as generate_api_data,
                    patch("main.generate_html_report", return_value="report.html"),
                    patch("main.generate_image_from_html"),
                    patch("main.render_dashboard_html", return_value="dashboard"),
                ):
                    generate_static_api_files(analyzer)

                with open(os.path.join(temp_dir, "api", "trends.json"), encoding="utf-8") as f:
                    saved_api = json.load(f)
                with open(os.path.join(temp_dir, "api", "history.json"), encoding="utf-8") as f:
                    saved_history = json.load(f)
                with open(os.path.join(temp_dir, "index.html"), encoding="utf-8") as f:
                    saved_page = f.read()
            finally:
                os.chdir(original_cwd)

            self.assertEqual(analyzer.crawl_count, 1)
            self.assertEqual(saved_api["total_titles_processed"], 0)
            self.assertEqual(saved_history["series"][0]["keyword_group"], "人工智能")
            self.assertEqual(saved_page, "dashboard")

        generate_api_data.assert_called_once_with(
            analyzer, {"custom-source": "自定义来源"}, []
        )


class DashboardBrowserTests(unittest.TestCase):
    def setUp(self):
        self.trends = {
            "generated_at": "2026-12-28T20:00:00+08:00",
            "total_titles_processed": 3,
            "failed_sources": ["weibo"],
            "trends": [
                {
                    "keyword_group": "人工智能",
                    "match_count": 2,
                    "titles": [
                        {
                            "title": "新模型发布",
                            "source": "站点甲",
                            "url": "https://example.com/model",
                            "ranks": [1],
                            "is_new": True,
                            "appearance_count": 2,
                            "time_info": "20时00分",
                        },
                        {
                            "title": "行业观察",
                            "source": "站点乙",
                            "url": "https://example.com/industry",
                            "ranks": [5],
                            "is_new": False,
                            "appearance_count": 1,
                            "time_info": "19时00分",
                        },
                    ],
                },
                {
                    "keyword_group": "财经",
                    "match_count": 1,
                    "titles": [
                        {
                            "title": "市场消息",
                            "source": "站点甲",
                            "url": "https://example.com/market",
                            "ranks": [2],
                            "is_new": False,
                            "appearance_count": 1,
                            "time_info": "18时00分",
                        },
                        {
                            "title": "</script><script>window.xss = true</script>",
                            "source": "站点甲",
                            "url": "javascript:alert(1)",
                            "ranks": [],
                            "is_new": False,
                            "appearance_count": 1,
                            "time_info": "18时00分",
                        },
                    ],
                },
            ],
        }
        self.history = {
            "generated_at": "2026-12-28T20:00:00+08:00",
            "window_days": 7,
            "time_zone": "Asia/Shanghai",
            "series": [
                {
                    "keyword_group": group,
                    "points": [
                        {
                            "date": (datetime(2026, 12, 28).date() - timedelta(days=offset)).isoformat(),
                            "match_count": count + offset,
                            "complete": offset != 2,
                            "failed_sources": ["weibo"] if offset == 2 else [],
                        }
                        for offset in range(6, -1, -1)
                    ],
                }
                for group, count in (("人工智能", 10), ("财经", 2))
            ],
        }

    def test_search_source_new_filter_and_history_chart(self):
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page()
            page.set_content(render_dashboard_html(self.trends, self.history))

            self.assertEqual(page.locator("#trend-list .news-item").count(), 4)
            self.assertIn("部分来源失败：weibo", page.locator("#data-status").inner_text())

            page.locator("#search").fill("模型")
            self.assertEqual(page.locator("#trend-list .news-item").count(), 1)
            self.assertIn("新模型发布", page.locator("#trend-list").inner_text())

            page.locator("#search").fill("")
            page.locator("#source-filter").select_option(label="站点乙")
            self.assertEqual(page.locator("#trend-list .news-item").count(), 1)

            page.locator("#source-filter").select_option("")
            page.locator("#new-only").check()
            self.assertEqual(page.locator("#trend-list .news-item").count(), 1)

            self.assertEqual(page.locator("#history-chart circle").count(), 7)
            page.locator("#history-keyword").select_option(label="财经")
            self.assertEqual(page.locator("#history-chart circle").count(), 7)
            self.assertIsNone(page.evaluate("window.xss"))
            self.assertNotIn("javascript:", page.locator("#trend-list").inner_html())

            page.set_viewport_size({"width": 390, "height": 844})
            layout = page.locator("body").evaluate(
                "element => ({scrollWidth: element.scrollWidth, clientWidth: element.clientWidth})"
            )
            self.assertEqual(layout["scrollWidth"], layout["clientWidth"])
            browser.close()


if __name__ == "__main__":
    unittest.main()
