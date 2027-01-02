"""用同一份卡片 JSON 2.0 直发飞书群和应用机器人单聊。"""
import json
import re
import time
from pathlib import Path

import requests

from notifications import _link, _text, _timestamp, send_following


APP_KEYS = ("FEISHU_APP_ID", "FEISHU_APP_SECRET", "FEISHU_OPEN_ID")
TOKEN_URL = "https://accounts.feishu.cn/oauth/v3/token"
MESSAGE_URL = "https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=open_id"
# 来自 CardKit「news」草稿的公开横幅素材。卡片内容由本轮的结构化数据生成。
BANNER = "img_v3_0218s_b53b6c9d-f494-4735-a10d-92ec5c8e501g"
GROUP_LIMIT = 20_000
PRIVATE_LIMIT = 30_000
ROWS_PER_CARD = 10
BODY_TEXT = "normal_v2"
ERROR_HINTS = {
    9499: "请求格式或大小不符合飞书要求",
    11246: "创建消息内容失败",
    19021: "Webhook 签名或时间戳校验未通过",
    19022: "请求 IP 不在群机器人的白名单中",
    19024: "卡片未包含群机器人配置的安全关键词",
    200570: "卡片图片不可用，请检查图片 Key",
    200621: "卡片 JSON 格式有误",
    200861: "卡片使用了 JSON 2.0 不支持的组件",
    230013: "收件人不在应用机器人的可用范围",
    230099: "创建卡片内容失败",
}


class FeishuError(Exception):
    """可安全写入日志的飞书错误。"""


def _markdown(content, size=BODY_TEXT, align="left"):
    return {"tag": "markdown", "content": content, "text_size": size, "text_align": align}


def _column(*elements, weight=1, width=None, **style):
    sizing = {"width": width, "vertical_align": "top"} if width else {
        "width": "weighted", "weight": weight, "vertical_align": "center"
    }
    return {"tag": "column", "vertical_spacing": "2px", "elements": list(elements), **sizing, **style}


def _columns(*columns, **style):
    return {"tag": "column_set", "flex_mode": "none", "horizontal_spacing": "8px",
            "columns": list(columns), **style}


def _metric(label, value, accent=False):
    number = f"**{value}**"
    if accent:
        number = f"<font color='red'>{number}</font>"
    return _column(_markdown(number, "heading", "center"),
                   _markdown(f"<font color='grey'>{label}</font>", "notation", "center"),
                   padding="10px 0px")


def _button(label, url, kind="default"):
    return _column({"tag": "button", "text": {"tag": "plain_text", "content": label},
                    "type": kind, "width": "fill", "size": "medium",
                    "behaviors": [{"type": "open_url", "default_url": url}]})


def _story(index, word, article):
    title = _text(article["title"])
    headline = _link(title, article["url"])
    info = [_text(word), _text(article["source"])]
    if article["ranks"]:
        info.append(f"最高排名 {min(article['ranks'])}")
    meta = f"<font color='grey'>{' · '.join(info)}</font>"
    if article["is_new"]:
        meta += "  <text_tag color='red'>NEW</text_tag>"
    number = _column(_markdown(f"<font color='red'>**{index:02d}**</font>"),
                     width="24px" if index < 100 else "36px")
    return _columns(number, _column(_markdown(f"**{headline}**"), _markdown(meta, "notation")))


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _payload(card, open_id=""):
    message = {"msg_type": "interactive"}
    if open_id:
        message.update(receive_id=open_id, content=_json(card))
    else:
        message["card"] = card
    return _json(message).encode("utf-8")


def build_cards(data, groups, report_type, base_url, *, open_id="", events_enabled=False, update_info=None):
    """按完整 UTF-8 请求体和可读行数分卡。每条原始匹配报道保留一个入口。"""
    entries = [(word, article) for word, _, rows in groups for row in rows for article in row]
    if not entries:
        return []
    stamp = _timestamp(data)
    base = base_url.rstrip("/")
    date = f"<text_tag color='red'>{report_type}</text_tag>  <font color='grey'>{stamp:%m 月 %d 日  %H:%M}</font>"
    stats = _columns(_metric("今日收录", data["total_titles_processed"]),
                     _metric("本次新增", f"+{data['total_new_titles']}", True),
                     _metric("我的关注", len(entries)), background_style="grey")
    section = [_column(_markdown("**关注新闻**", "heading"))]
    if base and data.get("report_image_url"):
        section.append(_column(_markdown(_link("查看长图 ↗", data["report_image_url"]), "notation", "right")))
    notices = []
    if data["failed_sources"]:
        notices.append("未更新来源 " + "、".join(map(_text, data["failed_sources"])))
    if data.get("publication_pending"):
        notices.append("站点正在更新，链接内容可能稍有延迟。")
    if update_info:
        notices.append("TrendRadar 发现新版本 " + _text(update_info["remote_version"]))
    header = [stats, _columns(*section)]
    if notices:
        header.append(_markdown("\n".join(notices), "notation"))
    footer = []
    if base:
        buttons = [_button("查看全部关注", f"{base}/?v={stamp:%Y%m%d%H%M%S}#following", "primary")]
        if events_enabled:
            buttons.append(_button("事件追踪", f"{base}/events.html"))
        footer = [{"tag": "hr"}, _columns(*buttons)]

    def card(rows, page, total):
        label = f"第 {page} / {total} 批"
        top = _columns(_column(_markdown(date, "notation"), weight=5),
                       _column(_markdown(f"<font color='grey'>{label}</font>", "notation", "right"), weight=2))
        banner = {"tag": "img", "img_key": BANNER, "scale_type": "fit_horizontal",
                  "alt": {"tag": "plain_text", "content": "TrendRadar 热点速览"},
                  "corner_radius": "8px", "preview": False}
        return {
            "schema": "2.0",
            "config": {"update_multi": True, "summary": {"content": f"TrendRadar · {report_type} · {label}"},
                       "style": {"text_size": {BODY_TEXT: {"default": "normal", "pc": "normal", "mobile": "heading"}}}},
            "body": {"direction": "vertical", "vertical_spacing": "12px", "padding": "12px 12px 12px 12px",
                     "elements": [banner, top, *header, *rows, *footer]},
        }

    def fits(rows):
        # 最多一条一批，先按最大可能批号预留空间。私聊的 content 还要再转义一次。
        draft = card(rows, len(entries), len(entries))
        return len(_payload(draft)) <= GROUP_LIMIT and (
            not open_id or len(_payload(draft, open_id)) <= PRIVATE_LIMIT
        )

    pages = [[]]
    for i, (word, article) in enumerate(entries, 1):
        row = _story(i, word, article)
        if pages[-1] and (len(pages[-1]) >= ROWS_PER_CARD or not fits([*pages[-1], row])):
            pages.append([])
        if not pages[-1] and not fits([row]):
            # 单条就超出上限时，优先保留可读标题，避免影响同轮其余新闻。
            title = article["title"]
            if len(title) > 1024:
                title = title[:1024] + "…"
            row = _story(i, word, dict(article, title=title, url=""))
            if not fits([row]):
                raise ValueError("单条新闻超出飞书卡片大小限制")
        pages[-1].append(row)
    return [card(rows, i, len(pages)) for i, rows in enumerate(pages, 1)]


def _post(url, **options):
    response = requests.post(url, timeout=30, allow_redirects=False, **options)
    status = response.status_code
    try:
        result = response.json()
    except ValueError:
        result = None
    if not isinstance(result, dict):
        raise FeishuError(f"HTTP {status}，飞书未返回有效的 JSON 对象")
    raw_code = result.get("code", result.get("StatusCode"))
    code = int(raw_code) if re.fullmatch(r"[0-9]{1,8}", str(raw_code)) else None
    if status == 200 and code == 0:
        return result
    detail = f"HTTP {status}，错误码 {code}" if code is not None else f"HTTP {status}，未提供有效错误码"
    hint = ERROR_HINTS.get(code)
    if code in (11246, 230099):
        message = result.get("msg") or result.get("StatusMessage")
        subcode = re.search(r"\bErrCode:\s*([0-9]{1,8})\b", message) if isinstance(message, str) else None
        if subcode:
            detail += f"，子错误码 {subcode[1]}"
            hint = ERROR_HINTS.get(int(subcode[1]), hint)
    raise FeishuError(f"{detail}，{hint}" if hint else detail)


def _deliver(cards, config, proxies, *, private=False):
    name = "飞书私聊" if private else "飞书群"
    stage = "授权"
    headers = {"Content-Type": "application/json; charset=utf-8"}
    url, open_id = config["FEISHU_WEBHOOK_URL"], ""
    try:
        if private:
            # 同一轮的所有分卡共用短期令牌，仅在内存中保存。
            result = _post(TOKEN_URL, proxies=proxies, data={
                "grant_type": "client_credentials", "client_id": config["FEISHU_APP_ID"],
                "client_secret": config["FEISHU_APP_SECRET"], "scope": "im:message:send_as_bot",
            })
            token = result.get("access_token")
            if not isinstance(token, str) or not token.strip():
                raise FeishuError("缺少访问令牌")
            headers["Authorization"] = "Bearer " + token
            url, open_id = MESSAGE_URL, config["FEISHU_OPEN_ID"]
        for i, card in enumerate(cards, 1):
            stage = f"第 {i}/{len(cards)} 批"
            if i > 1:
                time.sleep(config["BATCH_SEND_INTERVAL"])
            _post(url, proxies=proxies, headers=headers, data=_payload(card, open_id))
            print(f"{name}{stage}发送成功")
        return bool(cards)
    except FeishuError as exc:
        print(f"{name}{stage}失败：{exc}")
        return False
    except requests.RequestException as exc:
        # 网络异常可能包含请求地址或凭据。
        print(f"{name}{stage}失败：网络请求未完成 [{type(exc).__name__}]")
        return False


def send_feishu(data, groups, report_type, config, update_info=None, proxy_url=None):
    results = {}
    webhook = config["FEISHU_WEBHOOK_URL"]
    group = webhook and "/open-apis/bot/" in webhook.partition("?")[0]
    if webhook and not group:
        results["feishu"] = send_following("feishu", webhook, data, groups, report_type,
                                           config, update_info, proxy_url)
    missing = [key for key in APP_KEYS if not config[key]]
    if missing and len(missing) < len(APP_KEYS):
        print("飞书私聊未启用，缺少 " + "、".join(missing))
    if not group and missing:
        return results
    proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None
    try:
        cards = build_cards(data, groups, report_type, config["BASE_URL"],
                            open_id=config["FEISHU_OPEN_ID"] if not missing else "",
                            events_enabled=Path("events.html").is_file(), update_info=update_info)
    except ValueError:
        print("飞书卡片生成失败，请检查单条新闻及配置长度")
        if group:
            results["feishu"] = False
        if not missing:
            results["feishu_private"] = False
        return results
    if group:
        results["feishu"] = _deliver(cards, config, proxies)
    if not missing:
        results["feishu_private"] = _deliver(cards, config, proxies, private=True)
    return results


def selection_card(picks, heading, base_url):
    """选题推送只使用经过本地规则验证的排名、链接与来源。"""
    elements = [_markdown(f"**TrendRadar · {_text(heading)}**", "heading")]
    for item in picks:
        elements.append({"tag": "hr"})
        title = _text(item["title"][:120])
        if base_url and not item.get("feed"):
            title = _link(title, base_url.rstrip("/") + "/topics.html#topic/" + item["id"])
        links = []
        for r in item["reports"][:4]:
            label = r["source"][:24] + (f" #{r['rank']}" if r.get("rank") else "")
            links.append(_link(_text(label), r["url"] if len(r["url"]) < 450 else ""))
        elements.extend([_markdown(f"**{title}**\n{_text(item['reason'][:120])}", "normal"),
                         _markdown(" · ".join(links), "notation")])
    return {"schema": "2.0", "config": {"summary": {"content": f"TrendRadar · {heading}"}},
            "body": {"elements": elements}}
