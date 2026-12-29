from datetime import UTC

import httpx

from . import github, hackernews
from .base import Result as Result
from .base import request
from .v2ex import search_node


def search(client, source, query, since, now, limit, keywords=()):
    if source == "v2ex":
        return search_node(client, query, keywords, since, now, limit)
    adapter = {"github": github, "hackernews": hackernews}[source]
    url, params, key, count = adapter.endpoint(query, since, limit)
    parse = adapter.parse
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
