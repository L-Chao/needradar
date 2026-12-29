from ..processing import clean
from .base import Post


def parse(item):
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


def endpoint(query, since, limit):
    url = "https://hn.algolia.com/api/v1/search_by_date"
    params = {
        "query": query,
        "tags": "ask_hn",
        "numericFilters": f"created_at_i>={int(since.timestamp())}",
        "hitsPerPage": limit,
    }
    return url, params, "hits", "nbHits"
