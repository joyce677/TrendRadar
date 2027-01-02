"""可离线重放的选题规则。所有时间来自实际采样，展示名不参与判重。"""

from collections import defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from radar import _headline, mark_related
from events import validate_ideas

ROOT = Path(__file__).resolve().parent
TZ = ZoneInfo("Asia/Shanghai")


def uid(text):
    return sha256(text.encode()).hexdigest()[:20]


def dump(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def write(path, content):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def read_json(path, default=None):
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def keyword_hits(title, rules):
    from main import matches_word_groups

    groups, excluded = rules
    return [g["group_key"] for g in groups if matches_word_groups(title, [g], excluded)]


def source_rows(records, names):
    return [
        {
            "platform": key,
            "source": names.get(key, key),
            "title": title,
            "url": unescape(row.get("mobileUrl") or row.get("url", "")),
            "rank": min(row["ranks"]),
        }
        for key, items in records.items()
        for title, row in items.items()
        if row.get("ranks")
    ]


def from_trends(data, platforms):
    names = {p.get("name", p["id"]): p["id"] for p in platforms}
    entries = data.get("other_titles", []) + [t for g in data["trends"] for t in g["titles"]]
    return [
        {
            "platform": names[t["source"]],
            "source": t["source"],
            "title": t["title"],
            "url": unescape(t["url"]),
            "rank": t["current_rank"],
        }
        for t in entries
        if t.get("current_rank") and t["source"] in names
    ]


def batches(folder, until, platforms):
    from main import parse_file_titles

    ids = {p["id"] for p in platforms}
    for d in range(7, -1, -1):
        day = (until - timedelta(days=d)).strftime("%Y年%m月%d日")
        for file in sorted((Path(folder) / day / "txt").glob("*.txt")):
            at = datetime.strptime(day + file.stem, "%Y年%m月%d日%H时%M分").replace(tzinfo=TZ)
            if at > until:
                continue
            records, names = parse_file_titles(file)
            failed = [
                i
                for i in re.split("==== 以下ID请求失败 ====", file.read_text())[-1].splitlines()
                if i in ids and i not in records
            ]
            yield at, source_rows({k: v for k, v in records.items() if k in ids}, names), failed


class Engine:
    """上一批的排名、24 小时的观察记录和稳定标题别名，均可序列化。"""

    def __init__(self, state=None):
        self.state = state or {}

    def scan(self, at, rows, failed, rules):
        stamp = at.isoformat()
        previous = self.state.get("at")
        elapsed = (at - datetime.fromisoformat(previous)).total_seconds() if previous else 0
        timely = 0 < elapsed <= 7200
        valid = [dict(r) for r in rows if r["platform"] not in failed]
        mark_related(valid)
        groups = defaultdict(list)
        last = self.state.get("ranks", {})
        prior = self.state.get("coverage", {})
        day = (at - timedelta(hours=24)).isoformat()
        week = (at - timedelta(days=7)).isoformat()
        seen = {k: t for k, t in self.state.get("seen", {}).items() if t >= day}
        aliases = {k: pair for k, pair in self.state.get("aliases", {}).items() if pair[1] >= week}
        ranks, coverage = {}, {}
        for row in valid:
            key = uid(row["platform"] + "\n" + row["title"])
            ranks[key] = row["rank"]
            row["before"] = last.get(key)
            row["fresh"] = timely and row["platform"] in self.state["platforms"] and key not in seen
            seen[key] = stamp
            groups[row.pop("cluster", key)].append(row)
        stories, cards = [], []
        for entries in groups.values():
            entries.sort(key=lambda r: (r["rank"], r["platform"]))
            top = entries[0]
            keys = [uid(_headline(r["title"]) or r["title"]) for r in entries]
            known = [aliases[k][0] for k in keys if k in aliases]
            ident = min(known or keys)
            if ident in coverage:
                ident = uid(ident + top["platform"] + top["title"])
            for k in keys:
                aliases[k] = [ident, stamp]
            current = sorted(r["platform"] for r in entries)
            coverage[ident] = current
            prior_sources = set(prior.get(ident, []))
            new_sources = (set(current) - prior_sources) & set(self.state.get("platforms", []))
            best, count = top["rank"], len(entries)
            rises = [
                r
                for r in entries
                if timely and r["rank"] <= 10 and r["before"] and r["before"] - r["rank"] >= 8
            ]
            tags = []
            if count >= 3:
                tags.append("全网热议")
            if count >= 2 and best <= 5:
                tags.append("跨平台扩散")
            if rises:
                tags.append("快速崛起")
            if any(r["fresh"] and r["rank"] <= 3 for r in entries):
                tags.append("突然上榜")
            burst = timely and count >= 3 and best <= 5 and len(new_sources) >= 2
            words = sorted({w for r in entries for w in keyword_hits(r["title"], rules)})
            card = dict(
                id=ident,
                title=top["title"],
                at=stamp,
                reports=entries,
                tags=tags,
                count=count,
                best=best,
                words=words,
                burst=burst,
            )
            stories.append(card)
            if not tags:
                continue
            if timely and new_sources and count > 1:
                reason = f"{max(1, round(elapsed / 60))} 分钟内新增 {len(new_sources)} 家平台上榜"
            elif rises:
                r = max(rises, key=lambda x: x["before"] - x["rank"])
                reason = f"{r['source']}从第 {r['before']} 名升至第 {r['rank']} 名"
            elif count > 1:
                reason = f"{count} 家平台同时在榜，{top['source']}排名第 {best}"
            else:
                reason = f"近 24 小时采样中首次进入{top['source']}，排名第 {best}"
            card["reason"] = reason
            cards.append(card)
        self.state = dict(
            at=stamp,
            seen=seen,
            aliases=aliases,
            ranks=ranks,
            coverage=coverage,
            platforms=sorted({r["platform"] for r in valid}),
        )
        cards.sort(key=lambda c: (not c["burst"], -c["count"], c["best"], c["title"]))
        return dict(
            at=stamp, prev=previous, timely=timely, total=len(valid), failed=failed, cards=cards
        ), stories


def enrich(data, events, *, use_ai=True):
    """按采样时间和原报道关联模型结果，不能提前展示后续进展。"""
    reports = defaultdict(list)
    if use_ai and events:
        for event in events.get("events", []):
            for step in event["steps"]:
                for r in step["reports"]:
                    reports[r["source"], r["title"]].append((event, step))
    for scan in data["scans"]:
        for card in scan["cards"]:
            for field in ("event", "angles", "ai_ideas", "verify", "ideas"):
                card.pop(field, None)
            matches = [
                pair
                for r in card["reports"]
                for pair in reports.get((r["source"], r["title"]), ())
                if pair[1]["at"][:16] <= scan["at"][:16]
            ]
            if not matches:
                continue
            event, step = max(matches, key=lambda pair: pair[1]["at"])
            card["event"] = dict(id=event["id"], brief=step["brief"], at=step["at"])
            ideas = validate_ideas(step.get("ideas"))
            if ideas:
                card["ideas"] = ideas
    data["events"] = bool(events)
    return data


def replay(folder, until, platforms, rules, events=None, on_scan=None):
    engine, scans = Engine(), []
    tracks = defaultdict(list)
    first = (until - timedelta(days=6)).date()
    for at, rows, failed in batches(folder, until, platforms):
        if rules is None:
            from main import load_frequency_words

            rules = load_frequency_words()
        scan, all_rows = engine.scan(at, rows, failed, rules)
        if on_scan:
            on_scan(scan, all_rows, engine.state)
            continue
        if at.date() >= first:
            scans.append(scan)
            for c in all_rows:
                tracks[c["id"]].append([scan["at"], c["count"], c["best"]])
    if on_scan:
        return
    included = {c["id"] for s in scans for c in s["cards"]}
    return enrich({"scans": scans, "tracks": {k: tracks[k] for k in included}}, events)


def render(data, server=False):
    template = (ROOT / "templates/studio.html").read_text(encoding="utf-8")
    payload = dump({**data, "server": server}).replace("<", "\\u003c").replace("&", "\\u0026")
    return template.replace("__TOPICS__", payload)


def publish(data, folder=Path(".")):
    write(folder / "api/topics.json", dump(data))
    write(folder / "topics.html", render(data))


def generate(at, platforms, *, enabled, folder=Path("."), events=None):
    if not enabled:
        (folder / "api/topics.json").unlink(missing_ok=True)
        (folder / "topics.html").unlink(missing_ok=True)
        return
    data = replay("output", at, platforms, None, events)
    data["groupIds"] = {
        g["keyword_group"]: g["id"] for g in read_json(folder / "api/history.json", {}).get("series", [])
    }
    publish(data, folder)


def dispatch(
    scan, config, record=Path("output/.push_records/topics.json"), targets=("group", "private"), early=False
):
    """每个目的地分别记成功。仅持久化选题标识及投递时间。"""
    import feishu

    if (
        not config.get("TOPICS_ENABLED")
        or not scan
        or not config.get("TOPIC_PUSH")
        or not config["ENABLE_NOTIFICATION"]
    ):
        return {}
    at = datetime.fromisoformat(scan["at"]).astimezone(TZ)
    slot = "早间精选" if 9 <= at.hour < 12 else "晚间精选" if 18 <= at.hour < 21 else ""
    journal, result = read_json(record, {}), {}
    for target in targets:
        private = target == "private"
        if private and not all(config.get(k) for k in feishu.APP_KEYS):
            continue
        if not private and "/open-apis/bot/" not in config.get("FEISHU_WEBHOOK_URL", ""):
            continue
        state = journal.setdefault(target, {})
        cutoff = (at - timedelta(hours=24)).isoformat()
        sent = state["sent"] = {k: t for k, t in state.get("sent", {}).items() if t > cutoff}
        fresh = [c for c in scan["cards"] if c["id"] not in sent]
        fresh.sort(key=lambda c: (not c["burst"], not c["words"]))
        batch = f"{at.date()}-{slot}"
        digest = slot and state.get("slot") != batch and not early
        picks = (fresh if digest or early else [c for c in fresh if c["burst"]])[:3]
        if not picks:
            continue
        heading = "一手线索" if early else slot if digest else "热点爆发"
        card = feishu.selection_card(picks, heading, config.get("BASE_URL", ""))
        ok = feishu._deliver([card], config, None, private=private)
        result["topics_" + target] = ok
        if ok:
            sent.update({c["id"]: at.isoformat() for c in picks})
            if digest:
                state["slot"] = batch
            write(record, dump(journal))
    return result
