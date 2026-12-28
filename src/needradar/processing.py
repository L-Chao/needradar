import re
import unicodedata
from html.parser import HTMLParser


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


RULES = {
    "workaround": r"workaround|wrote (?:a |my own )?script|manually|hacky|手动|自制|绕过",
    "quantified_impact": r"\d+\s*(?:hours?|mins?|minutes?|seconds?|%|tokens?|小时|分钟|次)",
    "recurring": r"every (?:day|time|week)|keeps? |repeated|frequently|反复|每天|每次",
    "seeking": r"looking for|alternative|how (?:do|can) (?:i|you)|替代|求推荐",
    "switching": r"switched to|migrated to|换成|迁移到",
    "budget": r"budget|would pay|willing to pay|愿意付|预算",
    "purchase": r"\bpaid\b|bought|purchased|付费|花了",
}


def signals(text):
    return [k for k, pattern in RULES.items() if re.search(pattern, text, re.I)]
