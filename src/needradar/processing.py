import re
import unicodedata
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

import yaml


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden = True
        if tag in {"p", "br", "li", "div", "pre"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = False
        self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def clean(raw):
    parser = PlainText()
    parser.feed(raw or "")
    parser.close()
    text = "".join(parser.parts)
    return " ".join(
        "".join(" " if unicodedata.category(c) in {"Cc", "Cf"} else c for c in text).split()
    )


RULES = yaml.safe_load(Path(__file__).with_name("signals.yaml").read_text(encoding="utf8"))
BASELINE_RULES = yaml.safe_load(
    Path(__file__).with_name("signals_v020.yaml").read_text(encoding="utf8")
)
BASELINE_VERSION = "screen-v020"
SCREENING_VERSION = "screen-v021"
PATTERNS = {k: re.compile(rule["pattern"], re.I) for k, rule in RULES.items()}
BASELINE_PATTERNS = {k: re.compile(rule["pattern"], re.I) for k, rule in BASELINE_RULES.items()}


def match_details(text, baseline=False):
    rules, patterns = (BASELINE_RULES, BASELINE_PATTERNS) if baseline else (RULES, PATTERNS)
    for key, pattern in patterns.items():
        exclude = rules[key].get("exclude")
        for match in pattern.finditer(text):
            if exclude and re.search(
                exclude, text[max(0, match.start() - 24) : match.end() + 45], re.I
            ):
                continue
            yield key, match.start(), match.group()
            break


def matches(text):
    for key, pos, _ in match_details(text):
        yield key, pos


def signals(text):
    return [key for key, _ in matches(text)]


def priority(tags):
    return sum(RULES[key]["weight"] for key in set(tags))


def excerpts(body):
    """Intervals in cleaned text. Never join non-contiguous evidence for quotation."""
    if len(body) <= 1200:
        return [{"start": 0, "text": body}]
    positions = sorted(matches(body), key=lambda m: -RULES[m[0]]["weight"])
    ranges = [(0, 300)]
    for key, pos in positions:
        if RULES[key]["weight"] <= 0 or any(a <= pos < b - 50 for a, b in ranges):
            continue
        start = min(len(body) - 300, max(0, pos - 100))
        ranges.append((start, start + 300))
        if len(ranges) == 4:
            break
    ranges[0] = (0, 300 * (5 - len(ranges)))
    merged = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return [{"start": a, "text": body[a:b]} for a, b in merged]


def rank(rows, limit, baseline=False):
    """Rank and select with explainable source reservations and repository caps."""
    rules = BASELINE_RULES if baseline else RULES
    entries = []
    for row in rows:
        hits = list(match_details(row["title"] + " " + row["body"], baseline))
        entries.append(dict(row=row, hits=hits, score=sum(rules[k]["weight"] for k, _, _ in hits)))
    entries.sort(key=lambda e: (e["score"], e["row"]["created"], -e["row"]["id"]), reverse=True)
    selected, counts, repos = set(), Counter(), Counter()
    for quota, cap, reason in [
        (1, True, "source_first"),
        (2, True, "source_second"),
        (limit, True, "rank"),
        (limit, False, "cap_relaxed"),
    ]:
        for entry in entries:
            if len(selected) >= limit:
                break
            row = entry["row"]
            source = row["source"]
            if row["id"] in selected or counts[source] >= quota:
                continue
            repo = row["url"].split("/issues/")[0].casefold()
            if cap and source == "github" and repos[repo] >= max(1, limit // 2):
                entry["selection_reason"] = "repository_cap"
                continue
            selected.add(row["id"])
            entry["selection_reason"] = reason
            counts[source] += 1
            repos[repo] += 1
    for index, entry in enumerate(entries, 1):
        entry["rank"] = index
        entry["selected"] = entry["row"]["id"] in selected
        entry.setdefault("selection_reason", "outside_limit")
    return entries


def select(rows, limit):
    return [entry["row"] for entry in rank(rows, limit) if entry["selected"]]
