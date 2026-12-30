import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytz
from playwright.sync_api import sync_playwright

from main import (
    _report_image_area,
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

        # 直接走解析、关键词匹配和 API 生成，避免手工模拟统计结果与真实输入不一致。
        day = datetime.fromisoformat("2026-12-28T20:00:00+08:00")
        with tempfile.TemporaryDirectory() as tmp:
            original_cwd = os.getcwd()
            try:
                os.chdir(tmp)
                folder = Path("output/2026年12月28日/txt")
                folder.mkdir(parents=True)
                (folder / "20时00分.txt").write_text(
                    "custom-source | 自定义来源\n1. 新模型发布 [URL:https://example.com/model]\n2. 市场行情\n\n"
                    "excluded | 未配置来源\n1. 新模型发布\n", encoding="utf-8",
                )
                Path("keywords.txt").write_text("新模型", encoding="utf-8")
                with patch.dict(os.environ, {"FREQUENCY_WORDS_PATH": "keywords.txt"}):
                    api_data, _, _, failed_ids, _ = generate_api_data(
                        Analyzer(), {"custom-source": "自定义来源"}, ["other-source"], day
                    )
            finally:
                os.chdir(original_cwd)

        self.assertEqual(api_data["total_titles_processed"], 2)
        self.assertEqual(api_data["total_new_titles"], 0)
        self.assertIsNone(api_data["compared_at"])
        self.assertEqual(api_data["keyword_groups"], ["新模型"])
        self.assertEqual(failed_ids, ["other-source"])
        self.assertEqual(api_data["trends"][0]["keyword_group"], "新模型")
        article = api_data["trends"][0]["titles"][0]
        self.assertEqual(article["url"], "https://example.com/model")
        self.assertTrue({"title", "url", "source", "ranks", "is_new", "appearance_count", "time_info"} <= article.keys())
        self.assertEqual([t["title"] for t in api_data["other_titles"]], ["市场行情"])

    def test_generates_page_history_and_image_from_one_crawl_without_matches(self):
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
            "total_new_titles": 0,
            "keyword_groups": ["人工智能"],
            "failed_sources": [],
            "trends": [],
        }
        stats = [{"word": "人工智能", "count": 0, "titles": []}]

        with tempfile.TemporaryDirectory() as temp_dir:
            original_cwd = os.getcwd()
            try:
                os.chdir(temp_dir)
                with patch(
                    "main.generate_api_data",
                    return_value=(api_data, stats, 0, [], {"custom-source": "自定义来源"}),
                ) as generate_api_data:
                    generate_static_api_files(analyzer)

                with open(os.path.join(temp_dir, "api", "trends.json"), encoding="utf-8") as f:
                    saved_api = json.load(f)
                with open(os.path.join(temp_dir, "api", "history.json"), encoding="utf-8") as f:
                    saved_history = json.load(f)
                with open(os.path.join(temp_dir, "index.html"), encoding="utf-8") as f:
                    saved_page = f.read()
                daily = Path("output/2026年12月28日/html/当日汇总.html").read_text(encoding="utf-8")
                self.assertEqual(daily, render_dashboard_html(saved_api, {}, daily=True))
                self.assertTrue(Path("img/news.jpg").read_bytes().startswith(b"\xff\xd8\xff"))
            finally:
                os.chdir(original_cwd)

            self.assertEqual(analyzer.crawl_count, 1)
            self.assertEqual(saved_api["total_titles_processed"], 0)
            self.assertEqual(saved_history["series"][0]["keyword_group"], "人工智能")
            self.assertEqual(saved_page, render_dashboard_html(saved_api, saved_history))
            self.assertTrue(saved_api["report_image_url"].endswith("/img/news.jpg?v=20261228200000"))

        generate_api_data.assert_called_once_with(
            analyzer, {"custom-source": "自定义来源"}, []
        )


class DashboardBrowserTests(unittest.TestCase):
    def setUp(self):
        self.trends = {
            "generated_at": "2026-12-28T20:00:00+08:00",
            "total_titles_processed": 3,
            "failed_sources": ["weibo"],
            "keyword_groups": ["人工智能", "财经", "教育"],
            "total_new_titles": 1,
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

    def test_daily_report_and_image_share_overview_and_complete_following(self):
        self.trends["other_titles"] = [
            {"title": "未关注的热点", "source": "站点丙", "previous_rank": 8, "current_rank": 1}
        ]
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
            path = Path(tmp) / "当日汇总.html"
            html = render_dashboard_html(self.trends, {}, daily=True)
            self.assertNotIn("未关注的热点", html)
            path.write_text(html, encoding="utf-8")
            browser = playwright.chromium.launch()
            area = _report_image_area(browser, str(path))
            overview = area.locator(".summary-card").bounding_box()
            ranking = area.locator(".ranking-panel").bounding_box()
            self.assertLess(overview["y"] + overview["height"], ranking["y"])
            self.assertEqual(area.locator(".view:visible").all_inner_texts(), ["我的关注"])
            self.assertCountEqual(area.locator(".trend-heading h3").all_inner_texts(), ["人工智能", "财经"])
            text = area.inner_text()
            for value in (
                "今日概览", "本次新增新闻", "北京时间", "20:00:00", "2026.12.28",
                "新模型发布", "NEW", "20时00分",
            ):
                self.assertIn(value, text)
            self.assertNotIn("未关注的热点", text)
            for selector in (
                "#search", ".filter-row", ".results-toolbar", ".keyword-sidebar",
                ".merge-control", "#history-panel", "#rise-preview",
            ):
                self.assertTrue(area.locator(selector).is_hidden(), selector)
            page = browser.new_page(offline=True)
            page.add_init_script("""localStorage.setItem('trendradar.navigation-keywords', '{"ids":[]}')""")
            page.goto(path.as_uri() + "#all")
            self.assertEqual(page.title(), "当日汇总 · TrendRadar")
            self.assertEqual(page.locator(".dashboard-grid").inner_text(), text)
            self.assertNotIn("超过 3 小时", text)
            self.assertIn("部分来源失败：weibo", text)
            self.assertEqual(page.get_by_role("link", name="新模型发布").get_attribute("href"), "https://example.com/model")
            self.assertFalse(page.evaluate("Boolean(window.xss)"))
            for width in (1440, 1024, 390, 320):
                page.set_viewport_size({"width": width, "height": 844})
                self.assertEqual(page.locator(".hero:visible, .site-header:visible, .site-footer:visible").count(), 0)
                self.assertEqual(page.locator(".view:visible").all_inner_texts(), ["我的关注"])
                self.assertEqual(page.evaluate("document.documentElement.scrollWidth"), width)
                self.assertEqual(page.locator(".summary-card").bounding_box()["x"],
                                 page.locator(".ranking-panel").bounding_box()["x"])
                self.assertLess(page.locator(".summary-card").bounding_box()["y"],
                                page.locator(".ranking-panel").bounding_box()["y"])
            browser.close()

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

            self.assertFalse(page.locator("#history-panel").get_attribute("open"))
            self.assertEqual(page.locator("#history-chart circle").count(), 0)
            self.assertFalse(page.locator("#history-chart").is_visible())
            page.locator("#history-panel summary").click()
            page.locator("#history-keyword").select_option(label="财经")
            self.assertEqual(page.locator("#history-chart circle").count(), 7)
            self.assertTrue(page.locator("#history-panel").get_attribute("open") is not None)
            self.assertIn("财经近七天", page.locator("#history-chart").get_attribute("aria-label"))
            self.assertIsNone(page.evaluate("window.xss"))
            self.assertNotIn("javascript:", page.locator("#trend-list").inner_html())

            page.set_viewport_size({"width": 390, "height": 844})
            layout = page.locator("body").evaluate(
                "element => ({scrollWidth: element.scrollWidth, clientWidth: element.clientWidth})"
            )
            self.assertEqual(layout["scrollWidth"], layout["clientWidth"])
            browser.close()

    def test_fire_uses_best_platform_rank_not_list_position(self):
        titles = self.trends["trends"][0]["titles"]
        titles[0]["ranks"] = [5, 1, 3]
        titles[0]["current_rank"] = 3
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page()
            page.set_content(render_dashboard_html(self.trends, self.history))
            self.assertEqual(page.locator(".news-title .rank-fire").count(), 1)
            top = page.locator(".news-title", has_text="新模型发布")
            self.assertEqual(top.locator("a:last-of-type .rank-fire path").get_attribute("fill"), "#F4420A")
            self.assertEqual(top.locator("a + .new-badge").count(), 1)
            page.locator("#search").fill("行业观察")
            self.assertEqual(page.locator(".news-rank").inner_text(), "1")
            self.assertEqual(page.locator(".news-title .rank-fire").count(), 0)
            browser.close()

    def test_keyword_selection_updates_news_and_overview(self):
        self.trends.update(total_titles_processed=12, total_new_titles=4)
        with tempfile.TemporaryDirectory() as temp_dir, sync_playwright() as playwright:
            path = Path(temp_dir) / "index.html"
            path.write_text(render_dashboard_html(self.trends, self.history), encoding="utf-8")
            browser = playwright.chromium.launch()
            page = browser.new_page(reduced_motion="reduce")
            page.goto(path.as_uri())

            def overview():
                return [page.locator(f"#{key}").inner_text() for key in (
                    "total-titles", "new-titles", "matched-keywords", "matched-titles"
                )]

            page.locator("#source-filter").select_option(label="站点乙")
            page.locator("#customize-keywords").click()
            ai = page.locator('#keyword-options input[value="人工智能"]')
            ai.uncheck()
            self.assertEqual(page.locator("#source-filter").input_value(), "")
            self.assertNotIn("站点乙", page.locator("#source-filter").inner_text())
            self.assertEqual(page.locator("#trend-list h3").all_text_contents(), ["财经"])
            self.assertEqual(page.locator("#results-summary").inner_text(), "共 2 条新闻 · 1 个关键词")
            self.assertEqual(overview(), ["2", "0", "1 / 2", "2 条"])

            page.locator("#new-only").check()
            self.assertTrue(page.locator("#empty-state").is_visible())
            page.locator("#reset-filters").click()
            self.assertNotIn("新模型发布", page.locator("#trend-list").inner_text())
            page.reload()
            self.assertEqual(page.locator("#trend-list h3").all_text_contents(), ["财经"])
            self.assertEqual(overview(), ["2", "0", "1 / 2", "2 条"])

            page.locator("#customize-keywords").click()
            page.locator('#keyword-options input[value="财经"]').uncheck()
            self.assertEqual(overview(), ["0", "0", "0 / 1", "0 条"])
            page.locator('#keyword-options input[value="教育"]').uncheck()
            self.assertEqual(overview(), ["0", "0", "0 / 0", "0 条"])
            self.assertIn("自选", page.locator("#empty-state").inner_text())
            ai.check()
            self.assertEqual(overview(), ["2", "1", "1 / 1", "2 条"])
            self.assertEqual(page.locator("#trend-list h3").all_text_contents(), ["人工智能"])
            page.locator("#select-all-keywords").click()
            self.assertEqual(overview(), ["12", "4", "2 / 3", "4 条"])
            self.assertEqual(page.locator("#trend-list .news-item").count(), 4)
            browser.close()

    def test_keyword_scrollbar_stays_outside_navigation(self):
        self.trends["keyword_groups"].extend(["谷歌 google gemini", "黄金", "美股", "美债", "美元"])
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 1024, "height": 900})
            page.set_content(render_dashboard_html(self.trends, self.history))
            nav = page.locator("#keyword-nav")
            scrollbar = page.locator(".keyword-scrollbar")
            width = nav.bounding_box()["width"]
            self.assertTrue(scrollbar.is_hidden())

            page.set_viewport_size({"width": 1024, "height": 540})
            scrollbar.wait_for(state="visible")
            bounds = nav.bounding_box()
            bar = scrollbar.bounding_box()
            self.assertEqual(bounds["width"], width)
            self.assertGreaterEqual(bar["x"], bounds["x"] + width)
            self.assertLessEqual(bar["x"] + bar["width"], page.locator(".news-column").bounding_box()["x"])

            scrollbar.press("End")
            area = page.locator("#keyword-scroll")
            self.assertTrue(area.evaluate("el => el.scrollTop > 0 && el.scrollTop + el.clientHeight === el.scrollHeight"))
            area.evaluate("el => el.scrollTop = 0")
            page.wait_for_function("document.querySelector('.keyword-scrollbar').valueAsNumber === 0")

            page.set_viewport_size({"width": 390, "height": 844})
            self.assertTrue(scrollbar.is_hidden())
            self.assertTrue(nav.evaluate("el => el.scrollWidth > el.clientWidth"))
            self.assertEqual(nav.evaluate("el => getComputedStyle(el).scrollbarWidth"), "none")
            self.assertEqual(nav.evaluate("el => getComputedStyle(el).overflowX"), "auto")
            nav.hover()
            page.mouse.wheel(300, 0)
            page.wait_for_function("document.getElementById('keyword-nav').scrollLeft > 0", timeout=3000)
            browser.close()

    def test_keyword_navigation_settings_filter_reset_and_stats(self):
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 920})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            html_path = Path(tempfile.mktemp(suffix=".html"))
            html_path.write_text(render_dashboard_html(self.trends, self.history), encoding="utf-8")
            page.goto(html_path.as_uri())

            self.assertEqual(page.locator("#keyword-nav .keyword-link").count(), 3)
            self.assertEqual(page.locator("#total-titles").inner_text(), "3")
            self.assertEqual(page.locator("#new-titles").inner_text(), "1")
            self.assertEqual(page.locator("#generated-at").inner_text(), "20:00:00")
            self.assertEqual(page.locator("#matched-keywords").inner_text(), "2 / 3")
            self.assertTrue(page.locator("#trend-list .new-badge").is_visible())
            self.assertEqual(page.locator(".keyword-sidebar").evaluate("el => getComputedStyle(el).position"), "sticky")
            self.assertEqual(page.locator(".summary-sidebar").evaluate("el => getComputedStyle(el).position"), "sticky")
            self.assertEqual(page.locator(".site-header").evaluate("el => getComputedStyle(el).position"), "fixed")
            self.assertEqual(page.locator(".hero-art circle").count(), 0)
            artwork = page.locator(".hero-art").bounding_box()
            overview = page.locator(".summary-card").bounding_box()
            self.assertLess(artwork["y"] + artwork["height"], overview["y"])
            self.assertAlmostEqual(
                artwork["x"] + artwork["width"], overview["x"] + overview["width"], delta=1
            )
            self.assertEqual(
                page.locator(".hero-art").evaluate("el => getComputedStyle(el).borderBottomRightRadius"),
                page.locator(".summary-card").evaluate("el => getComputedStyle(el).borderTopRightRadius"),
            )
            self.assertEqual(page.locator(".ranking-panel").evaluate("el => getComputedStyle(el).borderTopLeftRadius"), "18px")

            page.locator("#keyword-nav a", has_text="财经").click()
            self.assertEqual(page.locator(".keyword-link[aria-current='location']").get_attribute("data-keyword"), "财经")

            page.locator("#new-only").check()
            self.assertFalse(page.locator("#trend-list [data-keyword='财经']").count())
            page.locator("#keyword-nav a", has_text="财经").click()
            self.assertTrue(page.locator("#trend-list [data-keyword='财经']").is_visible())
            self.assertFalse(page.locator("#new-only").is_checked())
            self.assertEqual(page.evaluate("location.hash"), "#keyword-1")

            page.locator("#customize-keywords").click()
            page.locator("#keyword-settings input").nth(2).uncheck()
            self.assertEqual(page.locator("#keyword-nav .keyword-link").count(), 2)
            self.assertNotIn("教育", page.evaluate("localStorage.getItem('trendradar.navigation-keywords')"))
            page.reload()
            self.assertEqual(page.locator("#keyword-nav .keyword-link").count(), 2)
            page.set_viewport_size({"width": 390, "height": 844})
            body = page.locator("body").evaluate("el => ({width: el.scrollWidth, viewport: document.documentElement.clientWidth})")
            self.assertEqual(body["width"], body["viewport"])
            self.assertEqual(page.locator(".keyword-sidebar").evaluate("el => getComputedStyle(el).position"), "static")
            self.assertEqual(page.locator(".site-header").evaluate("el => getComputedStyle(el).position"), "fixed")
            self.assertEqual(page.locator(".hero-description").evaluate("el => getComputedStyle(el).whiteSpace"), "normal")
            self.assertLessEqual(
                page.locator(".hero-description").evaluate(
                    "el => el.scrollHeight / parseFloat(getComputedStyle(el).lineHeight)"
                ),
                1.1,
            )
            page.set_viewport_size({"width": 320, "height": 780})
            narrow_layout = page.locator("body").evaluate(
                "element => ({scrollWidth: element.scrollWidth, clientWidth: document.documentElement.clientWidth})"
            )
            self.assertEqual(narrow_layout["scrollWidth"], narrow_layout["clientWidth"])
            self.assertTrue(page.locator(".sync-zone").is_hidden())
            self.assertFalse(errors, errors)
            browser.close()
            html_path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
