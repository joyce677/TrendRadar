"""四个通知渠道共用同一份「我的关注」快照和模式筛选结果。"""
import re
import time
from datetime import datetime
from html import unescape
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import requests


def _rank(article):
    return min(article["ranks"], default=float("inf"))


def following_groups(data, mode):
    """与网页一致，先按模式筛选，再按最佳排名选择每个分组内的代表报道。"""
    groups = []
    for group in data["trends"]:
        clusters = {}
        for article in sorted(group["titles"], key=_rank):
            if mode == "current" and article["current_rank"] is None:
                continue
            if mode == "incremental" and not article["is_new"]:
                continue
            key = article.get("cluster", (article["source"], article["title"]))
            clusters.setdefault(key, []).append(article)
        if clusters:
            rows = list(clusters.values())
            groups.append((group["keyword_group"], sum(map(len, rows)), rows))
    return sorted(groups, key=lambda group: -group[1])


def source_report(groups, failed_sources, mode, rank_threshold):
    """钉钉和 Telegram 逐来源展示同一批报道，增量模式不重复列出新增区。"""
    stats, added = [], {}
    for word, count, rows in groups:
        titles = []
        for row in rows:
            for article in row:
                title = {
                    "title": article["title"], "source_name": article["source"],
                    "url": article["url"], "mobile_url": "",
                    "time_display": article["time_info"], "count": article["appearance_count"],
                    "ranks": article["ranks"], "rank_threshold": rank_threshold,
                    "is_new": article["is_new"],
                }
                titles.append(title)
                if mode != "incremental" and article["is_new"]:
                    added.setdefault(article["source"], []).append(dict(title, time_display=""))
        stats.append({"word": word, "count": count, "titles": titles})
    return {
        "stats": stats,
        "new_titles": [{"source_name": source, "titles": titles} for source, titles in added.items()],
        "total_new_count": sum(map(len, added.values())),
        "failed_ids": failed_sources,
    }


def _text(value):
    # 避免新闻本身的括号、链接、标签被机器人当作消息语法。
    return " ".join(value.split()).translate(str.maketrans("[]<>*\\", "［］＜＞＊＼"))


def _link(label, url):
    url = unescape(url)
    if not re.fullmatch(r"https?://[^\s<>]+", url, re.IGNORECASE):
        return label
    return f"[{label}]({url.replace('(', '%28').replace(')', '%29')})"


def _row(index, articles, max_bytes):
    lead = articles[0]
    rank = _rank(lead)
    badges = " 🔥" if rank == 1 else ""
    if any(a["is_new"] for a in articles):
        badges += " NEW"
    meta = [_text(lead["source"])]
    if lead["ranks"]:
        meta.append(f"最高排名 {rank}")
    if lead["time_info"]:
        meta.append(lead["time_info"].strip("[]"))
    if lead["appearance_count"] > 1:
        meta.append(f"上榜 {lead['appearance_count']} 次")
    if len(articles) > 1:
        meta.append(f"{len(articles)} 家平台报道")

    title = _text(lead["title"])
    prefix = f"{index}. "
    suffix = f"{badges}\n" + " · ".join(meta)
    headline = _link(title, lead["url"])
    available = max_bytes - len((prefix + suffix).encode())
    if len(headline.encode()) > available:
        # 单条新闻也超限时先去掉原文链接，再按完整字符截断极长标题。
        headline = title
        if len(title.encode()) > available:
            headline = title.encode()[:max(0, available - 3)].decode(errors="ignore") + "…"
    return prefix + headline + suffix


def _timestamp(data):
    return datetime.fromisoformat(data["generated_at"]).astimezone(ZoneInfo("Asia/Shanghai"))


def _overview(data, groups, report_type, base_url, update_info):
    stamp = _timestamp(data)
    matched = sum(count for _, count, _ in groups)
    displayed = sum(len(rows) for _, _, rows in groups)
    lines = [
        f"**今日概览** · {report_type}",
        f"最近同步 {stamp:%Y-%m-%d %H:%M:%S}（北京时间）",
        f"各平台今日新闻总量 {data['total_titles_processed']} 条 · 本次新增 {data['total_new_titles']} 条",
        f"**我的关注** · {matched} 条匹配新闻 · 合并后 {displayed} 条",
    ]
    if base_url:
        links = [_link("打开网页", f"{base_url}/?v={stamp:%Y%m%d%H%M%S}#following")]
        if data.get("report_image_url"):
            links.append(_link("查看长图", data["report_image_url"]))
        lines.append("  ·  ".join(links))
        if data.get("publication_pending"):
            lines.append("站点正在更新，链接内容可能稍有延迟。")
    if data["failed_sources"]:
        lines.append("⚠️ 未更新来源 " + "、".join(map(_text, data["failed_sources"])))
    if update_info:
        lines.append(f"TrendRadar 发现新版本 {update_info['remote_version']}，当前 {update_info['current_version']}")
    return "\n".join(lines)


def message_batches(data, groups, report_type, base_url, update_info, max_bytes, separator=""):
    """保留完整的新闻行，跨批重复分组标题，预留批次编号的 UTF-8 字节数。"""
    if not groups:
        return []
    overview = _overview(data, groups, report_type, base_url, update_info)
    continuation = f"**我的关注** · {report_type} · {_timestamp(data):%H:%M:%S} 北京时间"
    total = 1 + sum(len(rows) for _, _, rows in groups)
    limit = max_bytes - len(f"**第 {total}/{total} 批**\n".encode())
    gap = f"\n\n{separator}\n\n" if separator else "\n\n"
    batches = []
    current = overview
    for word, count, rows in groups:
        heading = f"**{_text(word)}** · {count} 条新闻\n\n"
        available = limit - len((continuation + "\n\n" + heading).encode())
        for index, articles in enumerate(rows, 1):
            row = _row(index, articles, available)
            prefix = gap if index == 1 and current != overview else "\n\n"
            addition = prefix + (heading if index == 1 else "") + row
            if len((current + addition).encode()) > limit:
                batches.append(current)
                current = continuation + "\n\n" + heading + row
            else:
                current += addition
    batches.append(current)
    if len(batches) > 1:
        batches = [f"**第 {i}/{len(batches)} 批**\n{body}" for i, body in enumerate(batches, 1)]
    if any(len(body.encode()) > max_bytes for body in batches):
        raise ValueError("消息上限不足以容纳概览或分组标题")
    return batches


def _payload(channel, url, body, data, report_type):
    if channel == "wework":
        return {"msgtype": "markdown", "markdown": {"content": body}}
    if "/open-apis/bot/" in urlsplit(url).path:
        return {
            "msg_type": "interactive",
            "card": {
                "header": {"template": "red", "title": {"tag": "plain_text", "content": "TrendRadar · 我的关注"}},
                "elements": [{"tag": "markdown", "content": body}],
            },
        }
    # 飞书机器人助手（BotBuilder）的流程读取 content 下的四个变量。
    return {
        "msg_type": "text",
        "content": {
            "total_titles": data["total_titles_processed"],
            "timestamp": _timestamp(data).strftime("%Y-%m-%d %H:%M:%S"),
            "report_type": report_type,
            "text": body,
        },
    }


def send_following(channel, url, data, groups, report_type, config, update_info=None, proxy_url=None):
    """两端都校验平台返回码，失败日志不包含 Webhook 地址。"""
    name = "企业微信" if channel == "wework" else "飞书"
    proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None
    try:
        batches = message_batches(
            data, groups, report_type, config["BASE_URL"].rstrip("/"), update_info,
            min(config["MESSAGE_BATCH_SIZE"], 4096),
            config["FEISHU_MESSAGE_SEPARATOR"] if channel == "feishu" else "",
        )
        for i, body in enumerate(batches, 1):
            if i > 1:
                time.sleep(config["BATCH_SEND_INTERVAL"])
            payload = _payload(channel, url, body, data, report_type)
            response = requests.post(url, json=payload, proxies=proxies, timeout=30)
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict):
                raise ValueError("机器人返回格式异常")
            if channel == "wework":
                code = result.get("errcode")
            else:
                code = result.get("code", result.get("StatusCode"))
            if code not in (0, "0"):
                print(f"{name}第 {i}/{len(batches)} 批发送失败，平台返回码 {code}")
                return False
            print(f"{name}第 {i}/{len(batches)} 批发送成功 [{report_type}]")
        return bool(batches)
    except (requests.RequestException, ValueError) as exc:
        print(f"{name}通知发送失败 [{report_type}] {type(exc).__name__}")
        return False


def wait_for_publication(base_url, generated_at):
    """Pages 部署晚于 git push。轮询时不用群里即将打开的图片地址，避免缓存旧图。"""
    url = base_url.rstrip("/") + "/api/trends.json"
    for attempt in range(12):
        if attempt:
            time.sleep(10)
        try:
            response = requests.get(url, params={"check": time.time_ns()}, timeout=5)
            if response.ok and response.json()["generated_at"] == generated_at:
                print("站点已发布本批数据")
                return True
        except (requests.RequestException, ValueError, KeyError, TypeError):
            continue
    print("尚未确认站点发布，将先推送本批新闻并提示链接可能延迟")
    return False
