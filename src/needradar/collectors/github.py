import re

from ..processing import clean
from .base import Post


def parse(item):
    user = item.get("user") or {}
    login = user.get("login") or ""
    if (
        "pull_request" in item
        or user.get("type") == "Bot"
        or login.lower().endswith("[bot]")
        or (item.get("repository") or {}).get("private")
    ):
        return None
    url = item["html_url"]
    if not re.fullmatch(
        r"https://github\.com/[\w-]+/(?!\.{1,2}/)[\w.-]+/issues/[1-9]\d*", url, re.ASCII
    ):
        raise ValueError("invalid GitHub URL")
    return Post(
        source="github",
        external_id=str(item["id"]),
        url=url,
        title=clean(item["title"]),
        body=clean(item.get("body")),
        created=item["created_at"],
        author=str(user.get("id") or login.casefold()) or None,
    )


def endpoint(query, since, limit):
    url = "https://api.github.com/search/issues"
    params = {
        "q": f"{query} is:public is:issue created:>={since.date()}",
        "sort": "created",
        "order": "desc",
        "per_page": limit,
    }
    return url, params, "items", "total_count"
