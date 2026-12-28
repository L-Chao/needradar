import re
import time
from dataclasses import dataclass, field
from datetime import UTC

import httpx
from pydantic import AwareDatetime, BaseModel, Field

from .processing import clean
from .topics import Source


class Post(BaseModel):
    source: Source
    external_id: str = Field(pattern=r"^[1-9][0-9]*$")
    url: str
    title: str = Field(min_length=1)
    body: str
    created: AwareDatetime
    author: str | None


@dataclass
class Result:
    status: str
    posts: list[Post] = field(default_factory=list)
    skipped: int = 0


def github(item):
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


def hackernews(item):
    if "ask_hn" not in item["_tags"] or "comment" in item["_tags"]:
        return None
    key = str(item["objectID"])
    return Post(
        source="hackernews",
        external_id=key,
        url=f"https://news.ycombinator.com/item?id={key}",
        title=clean(item["title"]),
        body=clean(item.get("story_text")),
        created=item["created_at"],
        author=item.get("author") or None,
    )


def request(client, url, params):
    for attempt in range(3):
        try:
            response = client.get(url, params=params)
        except httpx.TransportError as exc:
            if attempt == 2:
                return Result(
                    "timeout" if isinstance(exc, httpx.TimeoutException) else "network_error"
                )
        else:
            if response.status_code != 200 and "retry-after" in response.headers:
                return Result("rate_limited")
            if response.status_code in (403, 429):
                return Result(
                    "rate_limited"
                    if response.status_code == 429
                    or response.headers.get("x-ratelimit-remaining") == "0"
                    or "rate limit" in response.text.lower()
                    else "forbidden"
                )
            if response.status_code == 200:
                return response.json()
            if response.status_code not in (408, 500, 502, 503, 504) or attempt == 2:
                return Result(f"http_{response.status_code}")
        time.sleep(0.5 * 2**attempt)


def search(client, source, query, since, now, limit):
    if source == "github":
        url = "https://api.github.com/search/issues"
        params = {
            "q": f"{query} is:public is:issue created:>={since.date()}",
            "sort": "created",
            "order": "desc",
            "per_page": limit,
        }
        key, count, parse = "items", "total_count", github
    else:
        url = "https://hn.algolia.com/api/v1/search_by_date"
        params = {
            "query": query,
            "tags": "ask_hn",
            "numericFilters": f"created_at_i>={int(since.timestamp())}",
            "hitsPerPage": limit,
        }
        key, count, parse = "hits", "nbHits", hackernews
    try:
        data = request(client, url, params)
        if isinstance(data, Result):
            return data
        rows = data[key]
        if not isinstance(rows, list):
            return Result("invalid_response")
        truncated = data.get("incomplete_results") or data[count] > limit or len(rows) > limit
    except (KeyError, TypeError, ValueError, httpx.HTTPError):
        return Result("invalid_response")
    result = Result("truncated" if truncated else "ok")
    for item in rows[:limit]:
        try:
            post = parse(item)
            if post and since <= post.created <= now:
                post.created = post.created.astimezone(UTC)
                result.posts.append(post)
        except (AttributeError, KeyError, TypeError, ValueError, AssertionError, OverflowError):
            result.skipped += 1
    if result.skipped:
        result.status = "partial" if result.posts else "invalid_response"
    elif result.status == "ok" and not result.posts:
        result.status = "empty"
    return result
