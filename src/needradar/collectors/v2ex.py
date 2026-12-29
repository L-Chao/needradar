"""Use authenticated node pages for discovery, anonymous public records for content."""

import os
from datetime import UTC, datetime

import httpx

from ..processing import clean
from .base import Post, Result, request

BASE = "https://www.v2ex.com/api"
PAGE_LIMIT = 3


def public_post(client, key, node):
    # Build a fresh request without client cookies, auth or automatic redirects.
    req = httpx.Request(
        "GET",
        f"{BASE}/topics/show.json",
        params={"id": key},
        headers={"User-Agent": "NeedRadar/0.2"},
    )
    response = client.send(req, auth=None, follow_redirects=False)
    if response.status_code == 429 or "retry-after" in response.headers:
        return Result("rate_limited")
    if response.status_code != 200:
        return None
    rows = response.json()
    if not isinstance(rows, list) or len(rows) != 1:
        return None
    item = rows[0]
    if (
        str(item["id"]) != key
        or item["node"]["name"] != node
        or item.get("deleted")
        or item.get("private")
    ):
        return None
    return Post(
        source="v2ex",
        external_id=key,
        url=f"https://www.v2ex.com/t/{key}",
        title=clean(item["title"]),
        body=clean(item.get("content")),
        created=datetime.fromtimestamp(int(item["created"]), UTC),
        author=str((item.get("member") or {}).get("id") or "") or None,
    )


def search_node(client, node, keywords, since, now, limit):
    token = os.environ.get("V2EX_TOKEN", "").strip()
    if not token:
        return Result("missing_token")
    result = Result("empty")
    seen = set()
    words = [w.casefold() for w in keywords]
    try:
        for page in range(1, PAGE_LIMIT + 1):
            data = request(
                client,
                f"{BASE}/v2/nodes/{node}/topics",
                {"p": page},
                {"Authorization": f"Bearer {token}"},
            )
            if isinstance(data, Result):
                if not result.posts:
                    return data
                result.status = (
                    "partial_rate_limited" if data.status == "rate_limited" else "partial"
                )
                return result
            rows = data["result"]
            if not isinstance(rows, list) or data.get("success") is False:
                raise ValueError("invalid response")
            if not rows:
                break
            for item in rows:
                try:
                    key = str(item["id"])
                    if key in seen or not key.isascii() or not key.isdecimal():
                        continue
                    seen.add(key)
                    if not since.timestamp() <= int(item["created"]) <= now.timestamp():
                        continue
                    text = f"{item['title']} {item.get('content', '')}".casefold()
                    if not any(w in text for w in words):
                        continue
                    post = public_post(client, key, node)
                    if isinstance(post, Result):
                        if not result.posts:
                            return post
                        result.status = "partial_rate_limited"
                        return result
                    if post is None:
                        result.skipped += 1
                        continue
                    text = f"{post.title} {post.body}".casefold()
                    if since <= post.created <= now and any(w in text for w in words):
                        result.posts.append(post)
                        result.status = "ok"
                        if len(result.posts) >= limit:
                            result.status = "truncated"
                            return result
                except (
                    KeyError,
                    TypeError,
                    ValueError,
                    AttributeError,
                    AssertionError,
                    OverflowError,
                    OSError,
                    httpx.HTTPError,
                ):
                    result.skipped += 1
            if data.get("has_more") is False:
                break
        else:
            result.status = "truncated"
    except (KeyError, TypeError, ValueError, httpx.HTTPError):
        result.skipped += 1
    if result.skipped:
        result.status = "partial" if result.posts else "invalid_response"
    return result
