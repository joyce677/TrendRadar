import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import requests
import yaml
from playwright.sync_api import expect, sync_playwright

import events
import main

ROOT = Path(__file__).resolve().parents[1]
CONFIG = {
    "EVENT_API_KEY": "test-only-private-value",
    "EVENT_API_URL": "https://relay.example/v1/",
    "EVENT_MODEL_ID": "test-model",
}
CF_CONFIG = {
    "EVENT_PROVIDER": "cloudflare",
    "EVENT_CF_ACCOUNT_ID": "ab" * 16,
    "EVENT_CF_API_TOKEN": "test-only-cf-token",
    "EVENT_CF_MODEL_ID": "@cf/zai-org/glm-4.7-flash",
}
ARCHIVE = Path("api/events.json")


def item(title, source="甲", rank=1, url="https://example.org/a?a=1&amp;b=2"):
    return dict(source=source, title=title, current_rank=rank, url=url, ranks=[rank])


def snapshot(at, *rows):
    return {"generated_at": "2026-12-" + at + ":00+08:00", "failed_sources": [],
            "keyword_groups": ["交通"], "total_new_titles": 0, "total_titles_processed": len(rows),
            "trends": [{"keyword_group": "交通", "match_count": 1, "titles": list(rows[:1])}],
            "other_titles": list(rows[1:])}


def group(numbers, event_id="", title="京沪高铁一站直达", label="新车次公布", brief="京沪高铁开通一站直达车次",
          same_as=0):
    return dict(id=event_id, title=title, label=label, brief=brief, articles=numbers, same_as=same_as)


def response(*groups):
    result = {"status": "completed", "output": [
        {"type": "reasoning"}, {"type": "message", "content": [
            {"type": "output_text", "text": json.dumps({"events": groups}, ensure_ascii=False)}
        ]},
    ]}
    return Mock(status_code=200, json=Mock(return_value=result))


def chat_response(*groups, finish="stop"):
    content = json.dumps({"events": groups}, ensure_ascii=False)
    result = {"choices": [{"finish_reason": finish, "message": {"content": content}}]}
    return Mock(status_code=200, json=Mock(return_value=result))


class EventTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        Path("api").mkdir()
        Path("api/history.json").write_text('{"series":[]}')
        self.api = Path("api/trends.json")
        self.page = Path("events.html")
        self.home = Path("index.html")
        self.first = snapshot("28T23:15", item("京沪高铁可直达"), item("车次开通", "乙", 4),
                              item("旧闻", rank=None), item("无关标题", "丙"))
        env = patch.dict(os.environ, CONFIG, GITHUB_ACTIONS="false")
        env.start()
        self.addCleanup(env.stop)
        for name in CF_CONFIG:
            os.environ.pop(name, None)
        post = patch("events.requests.Session.post", return_value=response(group([1, 2])))
        self.post = post.start()
        self.addCleanup(post.stop)

    def publish(self, data):
        self.api.write_text(json.dumps(data))
        main.publish_events()

    def test_workflow_isolates_event_failures_and_secrets(self):
        steps = yaml.safe_load((ROOT / ".github/workflows/crawler.yml").read_text())["jobs"]["crawl"]["steps"]
        names = CONFIG.keys() | CF_CONFIG.keys()
        update, = [step for step in steps if any(name in str(step) for name in names)]
        self.assertEqual(update["env"], {name: "${{ secrets." + name + " }}" for name in names})
        self.assertEqual(update["run"], "python -u main.py --update-events")
        self.assertIn("事件追踪", update["name"])
        self.assertEqual(update["id"], "events")
        self.assertIn("default_branch", update["if"])
        self.assertEqual([step for step in steps if step.get("continue-on-error")], [update])
        self.assertEqual(update["timeout-minutes"], 5)
        interrupted, publish, notify, record, *_ = steps[steps.index(update) + 1:]
        self.assertIn("always() && steps.events.outcome != 'success'", interrupted["if"])
        self.assertIn("GITHUB_STEP_SUMMARY", interrupted["run"])
        tests, = [step for step in steps if "unittest discover" in step.get("run", "")]
        self.assertIn("env -u GITHUB_STEP_SUMMARY", tests["run"])
        self.assertIn("events.html", publish["run"])
        self.assertIn("--notify-published", notify["run"])
        for step in (publish, record):
            script = step["run"]
            sync = script.index('git pull --rebase origin "$GITHUB_REF_NAME"')
            self.assertLess(script.index("git commit"), sync)
            self.assertLess(sync, script.index("git push"))
        self.assertNotIn("if", publish)
        self.assertNotIn("if", notify)

    def test_actions_warns_only_for_incomplete_configuration_without_values(self):
        with patch.dict(os.environ, GITHUB_ACTIONS="true", EVENT_API_URL="", EVENT_MODEL_ID=" "):
            with redirect_stdout(io.StringIO()) as logs:
                self.publish(self.first)
            self.assertIn("::warning title=事件追踪::", logs.getvalue())
            self.assertIn("EVENT_API_URL、EVENT_MODEL_ID", logs.getvalue())
            self.assertNotIn(CONFIG["EVENT_API_KEY"], logs.getvalue())
            with patch.dict(os.environ, EVENT_API_KEY=""), redirect_stdout(io.StringIO()) as logs:
                self.publish(self.first)
            self.assertNotIn("::warning", logs.getvalue())
            self.assertIn("未启用，跳过大模型调用", logs.getvalue())
        self.post.assert_not_called()

    def action_log(self, data):
        summary = Path("step-summary.md")
        summary.write_text("", encoding="utf-8")
        with (patch.dict(os.environ, GITHUB_ACTIONS="true", GITHUB_STEP_SUMMARY=str(summary)),
              redirect_stdout(io.StringIO()) as logs):
            self.publish(data)
        report = summary.read_text(encoding="utf-8")
        self.assertEqual(report.count("### AI 事件追踪"), 1)
        for line in report.splitlines():
            if line.startswith("- "):
                self.assertIn(line[2:], logs.getvalue())
        for secret in [*CONFIG.values(), *CF_CONFIG.values(), "京沪高铁", "Authorization", "车次开通"]:
            self.assertNotIn(secret, report + logs.getvalue())
        return report

    def test_action_logs_separate_success_skips_and_no_progress(self):
        report = self.action_log(self.first)
        self.assertIn("开始调用大模型，待分组 3 条", report)
        self.assertIn("OpenAI 兼容的 Responses API", report)
        self.assertIn("HTTP 200，耗时", report)
        self.assertIn("大模型调用成功", report)
        self.assertIn("新增 1 个事件，更新 0 个已有事件，归入 2 条报道", report)
        self.assertIn("归档写入成功，共 1 个事件", report)
        self.assertIn("使用本轮快照（2026-12-28 23:15:00）", report)
        with patch.object(Path, "write_bytes") as write:
            report = self.action_log(self.first)
            write.assert_not_called()
        self.assertIn("榜单已处理", report)
        self.assertNotIn("归档写入成功", report)
        report = self.action_log(snapshot("29T00:10", item("京沪高铁可直达")))
        self.assertIn("跳过大模型调用", report)
        self.assertIn("仅更新排名", report)
        self.assertIn("归档写入成功", report)
        self.assertNotIn("大模型调用成功", report)
        self.post.assert_called_once()

        event_id = json.loads(ARCHIVE.read_text())["events"][0]["id"]
        self.post.return_value = response(group([1], event_id))
        report = self.action_log(snapshot("29T00:20", item("开行日期确定")))
        self.assertIn("新增 0 个事件，更新 1 个已有事件", report)
        self.post.return_value = response()
        report = self.action_log(snapshot("29T00:30", item("新的无关标题")))
        self.assertIn("大模型调用成功，返回 0 个事件", report)
        self.assertIn("使用本轮快照", report)

    def test_action_logs_distinguish_model_output_from_local_errors(self):
        self.publish(self.first)
        old = ARCHIVE.read_bytes()
        data = snapshot("29T01:10", item("新报道"))
        for result, reason in [
            (Mock(status_code=429), "模型服务返回 HTTP 429。请检查请求频率和可用额度"),
            (Mock(status_code=503), "模型服务返回 HTTP 503"),
            (requests.Timeout(CONFIG["EVENT_API_KEY"]), "模型服务请求超时"),
            (Mock(status_code=200, json=Mock(return_value={"status": "incomplete"})), "生成未完成"),
            (response(group([999])), "模型输出校验失败"),
        ]:
            with self.subTest(reason=reason):
                self.post.side_effect = [result]
                report = self.action_log(data)
                self.assertIn(reason, report)
                self.assertIn("沿用上次成功快照（2026-12-28 23:15:00）", report)
                self.assertNotIn("大模型调用成功", report)
                self.assertNotIn("归档写入成功", report)
                self.assertEqual(old, ARCHIVE.read_bytes())

        self.post.side_effect = None
        self.post.return_value = response(group([1]))
        with patch.object(Path, "replace", side_effect=OSError(CONFIG["EVENT_API_KEY"])):
            report = self.action_log(data)
        self.assertIn("大模型调用成功", report)
        self.assertIn("本地归档写入失败", report)
        self.assertIn("沿用上次成功快照", report)
        self.assertEqual(old, ARCHIVE.read_bytes())
        self.assertFalse(ARCHIVE.with_suffix(".tmp").exists())
        self.post.reset_mock()
        ARCHIVE.write_text("invalid")
        report = self.action_log(data)
        self.assertIn("本地执行失败", report)
        self.post.assert_not_called()

    def test_disable_and_delete_stale_page_when_one_field_missing(self):
        for key in CONFIG:
            with self.subTest(key=key), patch.dict(os.environ, {key: "  "}):
                ARCHIVE.write_text("old")
                self.page.write_text("old")
                self.publish(self.first)
                self.assertFalse(ARCHIVE.exists())
                self.assertFalse(self.page.exists())
                self.assertNotIn('href="events.html"', self.home.read_text())
                self.assertEqual(self.home.read_text(), main.render_dashboard_html(self.first, {"series":[]}))
        self.post.assert_not_called()

    def test_responses_request_and_public_artifacts(self):
        self.post.return_value = response({**group([2, 1]), "url":"https://never.example/", "debug":CONFIG["EVENT_API_KEY"]})
        with redirect_stdout(io.StringIO()) as logs:
            self.publish(self.first)
        self.post.assert_called_once()
        args, opts = self.post.call_args
        self.assertEqual(args, ("https://relay.example/v1/responses",))
        self.assertFalse(opts["allow_redirects"])
        self.assertEqual(opts["headers"], {"Authorization": "Bearer " + CONFIG["EVENT_API_KEY"]})
        body = opts["json"]
        self.assertFalse(body["stream"])
        self.assertFalse(body["store"])
        self.assertEqual(opts["timeout"], (10, 90))
        self.assertTrue({"max_output_tokens", "max_tokens", "max_completion_tokens"}.isdisjoint(body))
        self.assertEqual(body["model"], CONFIG["EVENT_MODEL_ID"])
        self.assertNotIn("messages", body)
        inputs = json.loads(body["input"])
        self.assertEqual([h["title"] for h in inputs["headlines"]], ["京沪高铁可直达", "车次开通", "无关标题"])
        self.assertNotIn("https://", body["input"])
        self.assertNotIn(CONFIG["EVENT_API_KEY"], str(body))
        self.assertIn('href="events.html"', self.home.read_text())
        public = self.page.read_text() + self.home.read_text() + ARCHIVE.read_text() + logs.getvalue()
        for private in [*CONFIG.values(), "never.example", "Authorization", "预编摘要", "自动摘录", "匹配规则"]:
            self.assertNotIn(private, public)
        reports = json.loads(ARCHIVE.read_text())["events"][0]["steps"][0]["reports"]
        self.assertEqual([r["source"] for r in reports], ["乙", "甲"])
        self.assertEqual(reports[0]["url"], "https://example.org/a?a=1&b=2")

    def test_local_cloudflare_request_and_archive(self):
        Path(".env").write_text("\n".join(f"{k}={v}" for k, v in CF_CONFIG.items()))
        self.post.return_value = chat_response(group([2, 1]))
        with redirect_stdout(io.StringIO()) as logs:
            self.publish(self.first)
            self.publish(self.first)
        self.post.assert_called_once()
        args, opts = self.post.call_args
        account = CF_CONFIG["EVENT_CF_ACCOUNT_ID"]
        self.assertEqual(args, (f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions",))
        self.assertEqual(opts["headers"], {"Authorization": "Bearer " + CF_CONFIG["EVENT_CF_API_TOKEN"]})
        self.assertFalse(opts["allow_redirects"])
        body = opts["json"]
        self.assertEqual(body["model"], CF_CONFIG["EVENT_CF_MODEL_ID"])
        self.assertFalse(body["stream"])
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertTrue({"max_output_tokens", "max_tokens", "max_completion_tokens"}.isdisjoint(body))
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})
        self.assertEqual(opts["timeout"], (10, 240))
        self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])
        inputs = json.loads(body["messages"][1]["content"])
        self.assertEqual([h["title"] for h in inputs["headlines"]], ["京沪高铁可直达", "车次开通", "无关标题"])
        self.assertNotIn("https://", str(body))
        self.assertNotIn(CF_CONFIG["EVENT_CF_API_TOKEN"], str(body))
        self.assertNotIn("EVENT_CF_API_TOKEN", os.environ)
        archive = json.loads(ARCHIVE.read_text())
        self.assertEqual(len(archive["events"]), 1)
        public = self.page.read_text() + self.home.read_text() + ARCHIVE.read_text() + logs.getvalue()
        for secret in (*CONFIG.values(), account, CF_CONFIG["EVENT_CF_API_TOKEN"], CF_CONFIG["EVENT_CF_MODEL_ID"]):
            self.assertNotIn(secret, public)

    def test_cloudflare_glm_matches_openai_history_without_extra_reasoning(self):
        previous = events.update_events(self.first)
        event_id = previous["events"][0]["id"]
        self.post.reset_mock()
        self.post.return_value = chat_response(group([1], event_id, same_as=1))
        with patch.dict(os.environ, CF_CONFIG):
            current = events.update_events(snapshot("29T00:10", item("媒体报道京沪高铁开通直达车次")))
        self.post.assert_called_once()
        body = self.post.call_args.kwargs["json"]
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})
        inputs = json.loads(body["messages"][1]["content"])
        self.assertEqual(inputs["existing"][0]["id"], event_id)
        self.assertEqual(inputs["existing"][0]["progress"], [
            {"number": 1, "label": "新车次公布", "brief": "京沪高铁开通一站直达车次"},
        ])
        self.assertEqual(len(current["events"]), 1)
        initial, extra = current["events"][0]["steps"]
        self.assertEqual(extra["coverage_of"], initial["at"])

    def test_other_cloudflare_models_do_not_receive_glm_options(self):
        self.post.return_value = chat_response(group([1]))
        with patch.dict(os.environ, CF_CONFIG, EVENT_CF_MODEL_ID="@cf/other/model"):
            self.publish(self.first)
        self.post.assert_called_once()
        self.assertNotIn("chat_template_kwargs", self.post.call_args.kwargs["json"])

    def test_cloudflare_http_timeout_keeps_archive_without_retry(self):
        self.publish(self.first)
        old = ARCHIVE.read_bytes()
        self.post.reset_mock()
        self.post.return_value = Mock(status_code=408, text=CF_CONFIG["EVENT_CF_API_TOKEN"])
        with patch.dict(os.environ, CF_CONFIG):
            report = self.action_log(snapshot("29T00:10", item("新报道")))
        self.post.assert_called_once()
        self.assertIn("Cloudflare Workers AI", report)
        self.assertIn("模型服务返回 HTTP 408。模型服务端处理超时。耗时", report)
        self.assertIn("沿用上次成功快照", report)
        self.assertEqual(ARCHIVE.read_bytes(), old)

    def test_cloudflare_failures_keep_previous_snapshot_without_switching_provider(self):
        self.publish(self.first)
        old = ARCHIVE.read_bytes()
        later = snapshot("29T00:10", item("新报道"))
        self.post.reset_mock()
        for override in [{"EVENT_PROVIDER": "responses"}, {"EVENT_CF_ACCOUNT_ID": "bad/id"},
                         {"EVENT_CF_API_TOKEN": ""}, {"EVENT_CF_MODEL_ID": ""}]:
            with self.subTest(override=override), patch.dict(os.environ, CF_CONFIG | override):
                self.publish(later)
                self.assertEqual(ARCHIVE.read_bytes(), old)
        self.post.assert_not_called()
        for bad in [chat_response(group([1]), finish="length"), chat_response(group([1]), group([1])),
                    chat_response(group([1], brief=CF_CONFIG["EVENT_CF_API_TOKEN"])),
                    Mock(status_code=200, json=Mock(return_value={"choices": []})), Mock(status_code=403)]:
            with self.subTest(bad=bad), patch.dict(os.environ, CF_CONFIG):
                self.post.reset_mock()
                self.post.return_value = bad
                self.publish(later)
                self.post.assert_called_once()
                self.assertEqual(ARCHIVE.read_bytes(), old)
                self.assertIn('"stale": true', self.page.read_text())

    @patch.dict(os.environ, CF_CONFIG)
    def test_cloudflare_conflicting_groups_are_deferred_without_losing_other_events(self):
        # #6593 的复现数据中，13 组里有一组分别与另外两组共享报道。
        rows = [item(f"报道{n}") for n in range(1, 15)]
        first = snapshot("31T00:11", *rows)
        self.post.return_value = chat_response(
            group([1, 2]), group([2, 3]), *(group([n], title=f"事件{n}") for n in range(4, 14)), group([3])
        )
        report = self.action_log(first)
        self.assertIn("模型返回 13 组，保留 10 组", report)
        self.assertIn("报道编号跨组重复 3 组", report)
        self.assertIn("新增 10 个事件，更新 0 个已有事件，归入 10 条报道", report)
        self.assertIn("使用本轮快照", report)
        saved = json.loads(ARCHIVE.read_text())
        self.assertEqual([e["title"] for e in saved["events"]], [f"事件{n}" for n in range(4, 14)])
        self.assertEqual(saved["ignored"], [["甲", "报道14"]])
        self.publish(first)
        self.post.assert_called_once()

        self.post.return_value = chat_response(group([1, 2]), group([3]))
        self.publish(snapshot("31T01:11", *rows))
        body = self.post.call_args.kwargs["json"]
        pending = json.loads(body["messages"][1]["content"])["headlines"]
        self.assertEqual([r["title"] for r in pending], ["报道1", "报道2", "报道3"])
        self.assertEqual(len(json.loads(ARCHIVE.read_text())["events"]), 12)

    def test_event_limit_applies_after_validation_and_preserves_report_order(self):
        rows = [item(f"报道{n}") for n in range(1, 15)]
        self.post.return_value = response(
            group([0]), group([2, 1, 2]), *(group([n], title=f"事件{n}") for n in range(3, 15))
        )
        report = self.action_log(snapshot("30T00:20", *rows))
        self.assertIn("超出 12 组上限 1 组", report)
        self.assertIn("新增 12 个事件，更新 0 个已有事件，归入 13 条报道", report)
        saved = json.loads(ARCHIVE.read_text())
        reports = saved["events"][0]["steps"][0]["reports"]
        self.assertEqual([r["title"] for r in reports], ["报道2", "报道1"])
        self.assertEqual(saved["ignored"], [])

    def test_invalid_groups_do_not_advance_history_or_expose_model_data(self):
        self.publish(self.first)
        previous = json.loads(ARCHIVE.read_text())["events"][0]
        self.post.return_value = response(
            group([1], previous["id"]), group([2], previous["id"]), group([3], CONFIG["EVENT_API_KEY"]),
            group([4, True]), group([5], brief=" "), group([6], title="有效事件"),
        )
        data = snapshot("29T00:10", *(item(f"报道{n}") for n in range(1, 7)))
        report = self.action_log(data)
        self.assertIn("历史事件 ID 重复 2 组", report)
        self.assertIn("事件 ID 无效 1 组", report)
        self.assertIn("报道编号类型错误或越界 1 组", report)
        self.assertIn("标题、进展或摘要无效 1 组", report)
        self.assertIn("新增 1 个事件，更新 0 个已有事件，归入 1 条报道", report)
        saved = json.loads(ARCHIVE.read_text())
        self.assertEqual(saved["events"][1], previous)
        self.assertEqual(saved["ignored"], [])

    @patch.dict(os.environ, CF_CONFIG)
    def test_unusable_model_output_preserves_last_snapshot_and_explains_why(self):
        self.post.return_value = chat_response(group([1]))
        self.publish(self.first)
        old = ARCHIVE.read_bytes()
        for text, reason in [
            (CF_CONFIG["EVENT_CF_API_TOKEN"], "不是有效的 JSON"),
            ('{"events":{}}', "缺少 events 数组或类型错误"),
            (json.dumps({"events": [group([1]), group([1])]}), "报道编号跨组重复 2 组"),
        ]:
            with self.subTest(reason=reason):
                self.post.return_value.json.return_value["choices"][0]["message"]["content"] = text
                report = self.action_log(snapshot("29T00:10", item("后续报道")))
                self.assertIn("模型输出校验失败", report)
                self.assertIn(reason, report)
                self.assertIn("沿用上次成功快照", report)
                self.assertEqual(ARCHIVE.read_bytes(), old)

    def test_openai_environment_takes_precedence_over_local_cloudflare(self):
        Path(".env").write_text("\n".join(f"{k}={v}" for k, v in CF_CONFIG.items()))
        for override in [{"GITHUB_ACTIONS": "true"}, {"EVENT_PROVIDER": ""}, {"EVENT_PROVIDER": "openai"}]:
            with self.subTest(override=override), patch.dict(os.environ, override):
                self.post.reset_mock()
                ARCHIVE.unlink(missing_ok=True)
                self.publish(self.first)
                self.post.assert_called_once()
                self.assertEqual(self.post.call_args.args, ("https://relay.example/v1/responses",))

    def test_actions_uses_only_the_selected_provider_with_both_sets_of_secrets(self):
        for provider in ("", "openai", "cloudflare"):
            with (self.subTest(provider=provider),
                  patch.dict(os.environ, CF_CONFIG, GITHUB_ACTIONS="true", EVENT_PROVIDER=provider)):
                self.post.reset_mock()
                ARCHIVE.unlink(missing_ok=True)
                cf = provider == "cloudflare"
                self.post.return_value = chat_response(group([1])) if cf else response(group([1]))
                self.publish(self.first)
                self.post.assert_called_once()
                url, = self.post.call_args.args
                self.assertTrue(url.endswith("/chat/completions" if cf else "/responses"))
                key = CF_CONFIG["EVENT_CF_API_TOKEN"] if cf else CONFIG["EVENT_API_KEY"]
                self.assertEqual(self.post.call_args.kwargs["headers"], {"Authorization": "Bearer " + key})
                self.assertTrue(ARCHIVE.exists())

    def test_cross_day_ranks_stable_id_idempotence_and_expiry(self):
        first = events.update_events(self.first)
        event_id = first["events"][0]["id"]
        events.update_events(self.first)
        same = snapshot("29T00:10", item("车次开通", "乙", 2), item("无关标题", "丙"))
        second = events.update_events(same)
        self.post.assert_called_once()
        self.assertEqual(len(second["scans"]),2)
        self.assertEqual(list(second["events"][0]["steps"][0]["reports"][1]["ranks"].values()), [4,2])
        self.post.return_value = response(group([1],event_id, label="行程公布", brief="一站直达仅需四小时"))
        third = events.update_events(snapshot("29T01:10", item("京沪高铁可直达"), item("行程四小时", "丙")))
        payload = json.loads(self.post.call_args.kwargs["json"]["input"])
        self.assertEqual(payload["existing"][0]["id"],event_id)
        self.assertEqual(payload["headlines"], [{"number": 1, "source": "丙", "title": "行程四小时"}])
        self.assertEqual(len(third["events"]),1)
        self.assertEqual(len(third["events"][0]["steps"]),2)
        self.assertEqual(third["events"][0]["id"],event_id)
        later = snapshot("31T01:10")
        later["generated_at"] = "2027-01-04T07:00:00+08:00"
        recent = events.update_events(later)
        self.assertEqual(len(recent["events"][0]["steps"]),1)
        self.assertEqual(recent["events"][0]["steps"][0]["label"],"行程公布")
        later["generated_at"] = "2027-01-05T07:00:00+08:00"
        self.assertFalse(events.update_events(later)["events"])

    def test_coverage_can_reference_earlier_progress_without_replacing_latest_summary(self):
        first = events.update_events(self.first)
        event_id = first["events"][0]["id"]
        self.post.return_value = response(group([1], event_id, label="时刻表公布", brief="每天将增开两班"))
        second = snapshot("29T00:10", item("京沪高铁每天新增两班", "乙"))
        self.publish(second)
        self.post.return_value = response(group([1], event_id, brief="另一媒体介绍新开的直达车次", same_as=1))
        third = snapshot("29T01:10", item("京沪高铁一站直达新闻视频", "丙"))
        self.publish(third)
        payload = json.loads(self.post.call_args.kwargs["json"]["input"])
        self.assertEqual([p["number"] for p in payload["existing"][0]["progress"]], [1, 2])
        steps = json.loads(ARCHIVE.read_text())["events"][0]["steps"]
        self.assertEqual([s["coverage_of"] for s in steps], [None, None, first["scans"][0]["at"]])
        self.assertEqual(steps[-1]["reports"][0]["ranks"], {third["generated_at"]: 1})
        self.post.return_value = response(group([1], event_id, same_as=2))
        events.update_events(snapshot("29T02:10", item("另一媒体转述每天新增两班")))
        payload = json.loads(self.post.call_args.kwargs["json"]["input"])
        self.assertEqual([p["label"] for p in payload["existing"][0]["progress"]], ["新车次公布", "时刻表公布"])

    def test_invalid_progress_number_skips_only_that_group(self):
        first = events.update_events(self.first)
        event_id = first["events"][0]["id"]
        self.post.return_value = response(
            group([1], event_id, same_as=True), group([2], event_id, same_as=2),
            group([3], same_as=1), group([4], event_id, same_as=-1),
            group([5], event_id, same_as="1"), group([6], event_id, same_as=1),
        )
        logs = self.action_log(snapshot("29T00:10", *(item(f"报道{n}") for n in range(1, 7))))
        self.assertIn("进展编号类型错误或越界 5 组", logs)
        self.assertIn("其中 1 条为已有进展的补充报道", logs)
        saved = json.loads(ARCHIVE.read_text())
        initial, extra = saved["events"][0]["steps"]
        self.assertEqual(extra["coverage_of"], initial["at"])
        self.assertEqual([r["title"] for r in extra["reports"]], ["报道6"])
        self.assertFalse(saved["ignored"])

    def test_identical_headlines_in_other_formats_attach_to_original_progress(self):
        first = snapshot("28T23:15", item("直播丨京沪高铁开通直达车次"))
        self.post.return_value = response(group([1]))
        previous = events.update_events(first)
        event_id = previous["events"][0]["id"]
        self.post.return_value = response(group([1, 2], event_id, brief="两家媒体报道京沪直达车次"))
        later = snapshot("29T00:10", item("视频丨京沪高铁开通直达车次", "乙"),
                         item("京沪高铁开通直达车次", "丙"))
        state = events.update_events(later)
        self.assertEqual(state["events"][0]["steps"][-1]["coverage_of"], first["generated_at"])
        self.post.return_value = response(group([1, 2], event_id, label="新增四班", brief="京沪高铁增开四班"))
        state = events.update_events(snapshot("29T01:10", item("京沪高铁开通直达车次", "丁"),
                                              item("京沪高铁开通四个直达车次", "甲")))
        self.assertIsNone(state["events"][0]["steps"][-1]["coverage_of"])

    def test_coverage_keeps_first_available_batch_after_original_progress_expires(self):
        first = events.update_events(self.first)
        event_id = first["events"][0]["id"]
        for day in ("29T00:10", "30T00:10"):
            self.post.return_value = response(group([1], event_id, same_as=1))
            events.update_events(snapshot(day, item(f"其他媒体报道直达车次 {day}", "丙")))
        later = snapshot("31T01:10")
        later["generated_at"] = "2027-01-04T07:00:00+08:00"
        state = events.update_events(later)
        retained, extra = state["events"][0]["steps"]
        self.assertEqual(retained["at"], "2026-12-29T00:10:00+08:00")
        self.assertIsNone(retained["coverage_of"])
        self.assertEqual(extra["coverage_of"], retained["at"])
        self.assertEqual(extra["reports"][0]["ranks"], {"2026-12-30T00:10:00+08:00": 1})

    def test_legacy_coverage_links_in_page_without_rewriting_archive_on_same_snapshot(self):
        previous = events.update_events(self.first)
        event_id = previous["events"][0]["id"]
        self.post.return_value = response(group([1], event_id, label="其他平台报道直达车次"))
        later = snapshot("29T00:10", item("另一家媒体报道直达车次"))
        saved = events.update_events(later)
        for step in saved["events"][0]["steps"]:
            del step["coverage_of"]
        ARCHIVE.write_text(json.dumps(saved))
        old = ARCHIVE.read_bytes()
        self.post.reset_mock()
        self.publish(later)
        self.post.assert_not_called()
        self.assertEqual(ARCHIVE.read_bytes(), old)
        self.assertIn(f'"coverage_of": "{self.first["generated_at"]}"', self.page.read_text())

    def test_endpoint_validation(self):
        for url in ["https://test.example","https://test.example/v1/", "https://test.example/v1/responses/"]:
            self.assertEqual(events.responses_url(url), "https://test.example/v1/responses")
        for unsafe in ["http://host", "https://u:p@host/v1", "https://host/v1?key=abc",
                       "https://host/v1#abc", "https://a\\@host", "https://", "https://bad\nhost"]:
            with self.subTest(url=unsafe), patch.dict(os.environ, EVENT_API_URL=unsafe):
                self.assertIsNone(events.update_events(self.first))
        self.post.assert_not_called()

    def test_key_cannot_be_placed_in_path_or_model(self):
        for name in ("EVENT_API_URL", "EVENT_MODEL_ID"):
            with patch.dict(os.environ, {name: CONFIG[name] + CONFIG["EVENT_API_KEY"]}):
                self.assertIsNone(events.update_events(self.first))
        self.post.assert_not_called()

    def test_valid_empty_result_has_no_manual_events(self):
        self.post.return_value = response()
        self.publish(self.first)
        self.assertEqual(json.loads(ARCHIVE.read_text())["events"], [])
        self.assertIn('href="events.html"', self.home.read_text())
        self.assertNotIn("京沪高铁", self.page.read_text())
        self.assertNotIn("匹配规则", self.page.read_text())

    def test_invalid_response_and_failed_first_call_never_publish(self):
        key=CONFIG["EVENT_API_KEY"]
        for bad in [response(group([999])), response(group([0])), response(group([True])),
                    response(group([1]),group([1])), response(group([1], "unknown")),
                    response(group([1], brief=key)), response(group([1], title=key)),
                    response(group([1], label=key)), response(group([1], brief="\ud800")),
                    Mock(status_code=307), Mock(status_code=401),
                    Mock(status_code=200, json=Mock(return_value={"output":[],"error":key})),
                    Mock(status_code=200, json=Mock(return_value={"status":"incomplete"})),
                    Mock(status_code=200, json=Mock(return_value={"output":[{"type":"message","content":[{"type":"refusal"}]}]}))]:
            self.post.return_value = bad
            with redirect_stdout(io.StringIO()) as logs:
                self.publish(self.first)
            self.assertNotIn(key, logs.getvalue())
            self.assertFalse(ARCHIVE.exists())
            self.assertFalse(self.page.exists())
            self.assertNotIn('href="events.html"', self.home.read_text())

    def test_outage_keeps_only_last_successful_snapshot(self):
        self.publish(self.first)
        old = ARCHIVE.read_bytes()
        data = snapshot("29T13:30", item("京沪高铁可直达", rank=9), item("新报道"))
        key = CONFIG["EVENT_API_KEY"]
        for failure, warning in [
            (requests.Timeout(key), "模型服务请求超时"),
            (requests.ConnectionError(key), "无法连接模型服务"),
            (Mock(status_code=429, text=key), "模型服务返回 HTTP 429"),
            (Mock(status_code=503, text=key), "模型服务返回 HTTP 503"),
            (Mock(status_code=200, json=Mock(side_effect=ValueError(key))), "模型接口响应不是有效的 JSON"),
        ]:
            with self.subTest(warning=warning), patch.dict(os.environ, GITHUB_ACTIONS="true"):
                self.post.side_effect = [failure]
                with redirect_stdout(io.StringIO()) as logs:
                    self.publish(data)
                self.assertIn("::warning title=事件追踪::事件追踪未更新，" + warning, logs.getvalue())
                self.assertEqual(old, ARCHIVE.read_bytes())
                self.assertIn('"stale": true', self.page.read_text())
                self.assertNotIn("新报道", self.page.read_text())
                self.assertIn("新报道", self.home.read_text())
                self.assertIn('href="events.html"', self.home.read_text())
                self.assertNotIn(key, logs.getvalue() + self.page.read_text() + self.home.read_text())

    def test_browser_views_and_escaping(self):
        shutil.copytree(ROOT / "templates", "templates")
        text = '</script><img src=x onerror="window.bad=true">'
        self.post.return_value = response(group([1,2], title=text, label=text, brief=text))
        self.first["trends"][0]["titles"][0]["url"] = "javascript:alert(1)"
        self.publish(self.first)
        eid = json.loads(ARCHIVE.read_text())["events"][0]["id"]
        self.post.return_value = response(group([1], eid, label="行程公布",brief="四小时直达"))
        self.publish(snapshot("29T00:10",item("京沪高铁可直达"),item("行程四小时", "乙")))
        errors = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            p = browser.new_page(offline=True)
            p.set_default_timeout(3000)
            p.on("pageerror",lambda err:errors.append(str(err)))
            p.on("request",lambda r:errors.append(r.url) if r.url.startswith("http") else None)
            p.goto(self.home.resolve().as_uri())
            p.locator(".event-link").click()
            # 标题节点先于 events.js 出现，等脚本填入内容后再逐字校验。
            expect(p.locator("#title")).to_have_js_property("textContent", text)
            expect(p.locator(".moment")).to_have_count(2)
            p.locator("#basis").click()
            self.assertIn("行程四小时",p.locator("#dialog-body").inner_text())
            p.keyboard.press("Escape")
            p.locator("#reports").click()
            self.assertEqual(p.locator("#content .report").count(),3)
            self.assertEqual(p.locator("#content a").count(),2)
            p.locator("#save").click()
            p.reload()
            self.assertEqual(p.locator("#save").get_attribute("aria-pressed"),"true")
            p.locator("#time").select_option("0")
            self.assertEqual(p.locator("#brief").text_content(),text)
            self.assertNotIn("四小时",p.locator(".story").inner_text())
            self.assertFalse(p.evaluate("Boolean(window.bad)"))
            p.set_viewport_size({"width":390,"height":844})
            p.locator("#browse").click()
            p.locator(".event").click()
            p.locator("#stats-toggle").click()
            p.locator("[data-scan='0']").click()
            self.assertEqual(p.locator("#content .report").count(),2)
            self.assertEqual(p.evaluate("document.documentElement.scrollWidth"),390)
            self.assertFalse(errors)
            browser.close()

    def test_browser_coverage_preserves_snapshot_reporting_times_and_progress(self):
        shutil.copytree(ROOT / "templates", "templates")
        previous = events.update_events(self.first)
        event_id = previous["events"][0]["id"]
        self.post.return_value = response(group([1], event_id, label="时刻表公布", brief="每天将增开两班"))
        self.publish(snapshot("29T00:10", item("京沪高铁每天新增两班", "乙")))
        self.post.return_value = response(group([1], event_id, label="原直达车次报道", same_as=1))
        self.publish(snapshot("29T01:10", item("其他媒体报道原直达车次", "丙"), item("京沪高铁每天新增两班", "乙")))
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            p = browser.new_page(offline=True, viewport={"width": 390, "height": 844})
            p.set_default_timeout(3000)
            p.goto(self.page.resolve().as_uri())
            moments = p.locator(".moment")
            expect(moments).to_have_count(2)
            expect(p.locator("#brief")).to_have_text("每天将增开两班")
            expect(moments.first.locator(".moment-title")).to_have_text("时刻表公布")
            expect(moments.last.locator(".coverage-note")).to_have_text("本轮补充 1 条报道")
            expect(moments.last.locator(".more")).to_contain_text("3 条报道")
            expect(p.locator(".moment.latest")).to_have_count(0)
            moments.last.locator(".more").click()
            first = moments.last.locator(".report").first
            expect(first).to_contain_text("12/29 01:10")
            expect(first).to_contain_text("补充报道")
            expect(first).to_contain_text("其他媒体报道原直达车次")
            self.assertEqual(p.evaluate("document.documentElement.scrollWidth"), 390)
            p.locator("#basis").click()
            expect(p.locator("#dialog-body .report")).to_have_count(1)
            expect(p.locator("#dialog-body .report")).to_contain_text("京沪高铁每天新增两班")
            p.keyboard.press("Escape")
            p.locator("#reports").click()
            p.locator("#period").select_option("n2")
            expect(p.locator("#content .report")).to_have_count(1)
            expect(p.locator("#content .report")).to_contain_text("其他媒体报道原直达车次")
            p.locator("#stats-toggle").click()
            p.locator("[data-scan='2']").click()
            expect(p.locator("#content .report")).to_have_count(2)
            p.locator("#time").select_option("0")
            expect(moments).to_have_count(1)
            expect(moments.locator(".more")).to_contain_text("2 条报道")
            expect(moments.locator(".coverage-note")).to_have_count(0)
            expect(p.locator("#brief")).to_have_text("京沪高铁开通一站直达车次")
            browser.close()
