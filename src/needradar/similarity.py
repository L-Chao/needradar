"""Explainable, deterministic local suggestions; never confirm a relationship."""

import re
from collections import defaultdict

from . import library

WEIGHTS = {"pain": 0.35, "scenario": 0.25, "audience": 0.15, "workaround": 0.15, "title": 0.10}
THRESHOLD = 0.35

# These deliberately cover a few common concepts rather than pretending to translate.
SYNONYMS = {
    "开发者": "developer",
    "程序员": "developer",
    "developers": "developer",
    "工程师": "developer",
    "开发人员": "developer",
    "团队": "team",
    "teams": "team",
    "手动": "manual",
    "人工": "manual",
    "manually": "manual",
    "脚本": "script",
    "scripts": "script",
    "日志": "log",
    "logs": "log",
    "成本": "cost",
    "费用": "cost",
    "costs": "cost",
    "花费": "cost",
    "上下文": "context",
    "会话": "session",
    "sessions": "session",
    "调试": "debug",
    "排查": "debug",
    "debugging": "debug",
    "测试": "test",
    "tests": "test",
    "testing": "test",
    "配置": "config",
    "设置": "config",
    "configuration": "config",
    "搜索": "search",
    "查找": "search",
    "searching": "search",
    "错误": "error",
    "报错": "error",
    "errors": "error",
    "自动化": "automation",
    "automate": "automation",
    "automated": "automation",
    "代码": "code",
    "编码": "code",
    "coding": "code",
    "重复": "repeat",
    "反复": "repeat",
    "repeated": "repeat",
    "同步": "sync",
    "synchronize": "sync",
    "数据": "data",
    "时间": "time",
    "缓慢": "slow",
    "太慢": "slow",
    "slowly": "slow",
}
NOISE = set(
    "a an and are as at be by for from in is it of on or that the their to use using with without "
    "this these tool tools product software app application ai github claude chatgpt openai cursor "
    "copilot codex unknown none s".split()
)
CHINESE_NOISE = (
    "一个",
    "用户",
    "使用",
    "工具",
    "产品",
    "软件",
    "问题",
    "需要",
    "无法",
    "可以",
    "没有",
    "未知",
    "希望",
    "进行",
    "时候",
    "一些",
    "我们",
    "他们",
    "目前",
    "以及",
    "方案",
    "功能",
    "工作",
    "相关",
    "通过",
    "这个",
    "这些",
)
_PATTERN = re.compile(
    "|".join(
        (r"(?<![a-z])" + re.escape(k) + r"(?![a-z])") if k.isascii() else re.escape(k)
        for k in sorted(SYNONYMS, key=len, reverse=True)
    ),
)


def tokens(value):
    """Generate English words, mapped concepts and Chinese character bigrams."""
    value = re.sub(r"(?<![a-z])claude\s+code(?![a-z])", " ", str(value or "").casefold())
    value = _PATTERN.sub(lambda m: " " + SYNONYMS[m.group(0).lower()] + " ", value)
    for word in CHINESE_NOISE:
        value = value.replace(word, " ")
    result = set()
    for part in re.findall(r"[a-z]+|[\u3400-\u9fff]+", value):
        if "a" <= part[0] <= "z":
            if len(part) > 1 and part not in NOISE:
                result.add(part)
        else:
            result.update(part[i : i + 2] for i in range(len(part) - 1))
    return result


def compare(left, right):
    """Return weighted Jaccard and per-field overlaps, without renormalizing blanks."""
    return _compare_tokens(_card_tokens(left), _card_tokens(right))


def _card_tokens(card):
    return {field: tokens(card.get(field)) for field in WEIGHTS}


def _compare_tokens(left, right):
    fields = []
    total = 0.0
    for field, weight in WEIGHTS.items():
        a, b = left[field], right[field]
        shared = a & b
        score = len(shared) / len(a | b) if a and b else 0.0
        total += weight * score
        if shared:
            fields.append(
                {
                    "field": field,
                    "score": round(score, 4),
                    "weight": weight,
                    "keywords": sorted(shared),
                }
            )
    return total, fields


def _public(card):
    return {
        "id": card["id"],
        "title": card.get("title", ""),
        "pain": card.get("pain", ""),
        "scenario": card.get("scenario", ""),
        "audience": card.get("audience", ""),
        "evidence": [
            {k: e[k] for k in ("ref", "source", "url", "created") if k in e}
            for e in card.get("evidence", [])
        ],
    }


def _blocked(db):
    pairs = set()
    for a, b, action in db.execute(
        """SELECT e.opportunity,e.other_opportunity,e.action FROM track_events e
        WHERE e.action IN ('reject','confirm') AND e.other_opportunity IS NOT NULL
        AND e.id=(SELECT max(x.id) FROM track_events x
            WHERE x.opportunity=e.opportunity AND x.other_opportunity=e.other_opportunity
            AND x.action IN ('reject','confirm'))"""
    ):
        if action == "reject":
            pairs.add(tuple(sorted((a, b))))
    return pairs


def suggest(db, topic="ai-coding", *, new_ids=None, incoming=None):
    """Suggest same-topic card pairs with public evidence; no database writes."""
    new = None if new_ids is None else set(new_ids)
    if new is not None and not new:
        return []
    latest = {c["id"]: c for c in library.opportunities(db, topic=topic)}
    for card in incoming or []:
        latest[card["id"]] = dict(card, status=library.latest_status(db, card["id"]))
    cards = sorted(
        (c for c in latest.values() if c["status"] not in {"ignored", "rejected"}),
        key=lambda c: c["id"],
    )
    tokenized = {c["id"]: _card_tokens(c) for c in cards}
    blocked = _blocked(db)
    groups = dict(db.execute("SELECT opportunity,track FROM track_members WHERE active=1"))
    candidates = []
    for a in cards:
        if new is not None and a["id"] not in new:
            continue
        for b in cards:
            left, right = a["id"], b["id"]
            if (new is None or right in new) and left >= right:
                continue
            if a.get("batch") == b.get("batch"):
                continue
            if (min(left, right), max(left, right)) in blocked:
                continue
            if left in groups and groups[left] == groups.get(right):
                continue
            score, fields = _compare_tokens(tokenized[a["id"]], tokenized[b["id"]])
            if score < THRESHOLD:
                continue
            candidates.append((score, a, b, fields))
    candidates.sort(key=lambda x: (-x[0], x[1]["id"], x[2]["id"]))
    counts = defaultdict(int)
    output = []
    for score, a, b, fields in candidates:
        limited = [c["id"] for c in (a, b) if new is None or c["id"] in new]
        if any(counts[oid] >= 3 for oid in limited):
            continue
        for oid in limited:
            counts[oid] += 1
        output.append(
            {
                "left": _public(a),
                "right": _public(b),
                "score": round(score, 4),
                "fields": fields,
                "keywords": sorted({word for f in fields for word in f["keywords"]}),
            }
        )
    return output
