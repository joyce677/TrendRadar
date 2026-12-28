"""热点看板专用的标题聚合与关键词身份匹配。"""
import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher


def _headline(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return "".join(c for c in text if c.isalnum() or c in "+-%.")


def _qualifiers(text):
    # 数值、方向或否定词不同的标题不做模糊合并。
    return re.findall(r"[+-]?\d+(?:\.\d+)?%?|否认|辟谣|不|没|未|无|禁止|拒绝|涨|跌|升|降|增|减|下调|上调", text)


def mark_related(articles):
    """用短语倒排索引筛选候选，只与每组的首条比较，避免相似度链式扩散。"""
    phrases = defaultdict(list)
    anchors = []
    platforms = []
    for article in articles:
        text = _headline(article["title"])
        if not text:
            continue
        grams = {text[i:i+3] for i in range(max(1, len(text) - 2))}
        candidates = {i for gram in grams for i in phrases[gram]}
        best, score = None, 0.84
        for i in sorted(candidates):
            if article["source"] in platforms[i]:
                continue
            other, _ = anchors[i]
            if other == text:
                best = i
                break
            size = min(len(text), len(other))
            if size < 8 or size < 0.78 * max(len(text), len(other)):
                continue
            if _qualifiers(text) != _qualifiers(other):
                continue
            similarity = SequenceMatcher(None, other, text, autojunk=False).ratio()
            if similarity > score:
                best, score = i, similarity
        if best is None:
            for gram in grams:
                phrases[gram].append(len(anchors))
            anchors.append((text, article))
            platforms.append({article["source"]})
        else:
            anchor = anchors[best][1]
            anchor["cluster"] = article["cluster"] = best
            platforms[best].add(article["source"])


def previous_groups(groups, previous):
    """完整名称优先，仅迁移新旧规则之间能唯一对应的别名，如 chatgpt openai → openai gpt。"""
    matched = {name: name for name in groups if name in previous}
    remaining = set(previous) - matched.keys()
    aliases = {old: set(old.casefold().split()) for old in remaining}
    links = {
        new: [old for old, words in aliases.items() if words.intersection(new.casefold().split())]
        for new in groups if new not in matched
    }
    for new, candidates in links.items():
        if len(candidates) == 1 and sum(candidates[0] in choices for choices in links.values()) == 1:
            matched[new] = candidates[0]
    return matched
