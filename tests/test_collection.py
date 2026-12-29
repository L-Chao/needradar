from datetime import timedelta

import httpx
import pytest

from needradar.collection import collect
from needradar.collectors import search
from needradar.processing import clean, signals


def test_github_scope_and_filter(now, issue):
    def handle(req):
        assert req.url.path == "/search/issues"
        assert "is:public is:issue created:>=2026-01-01" in req.url.params["q"]
        assert req.url.params["sort"] == "created"
        assert "authorization" not in req.headers
        rows = [
            issue,
            dict(issue, user={"type": "Bot"}),
            dict(issue, user={"login": "x[bot]"}),
            dict(issue, pull_request={}),
            dict(issue, repository={"private": True}),
            dict(issue, created_at="2026-01-01T11:59:59Z"),
            dict(issue, created_at="2026-01-10T00:00:00Z"),
        ]
        return httpx.Response(200, json=dict(items=rows, total_count=25))

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        result = search(client, "github", "test", now - timedelta(days=7), now, 10)
    assert result.status == "truncated"
    assert [p.external_id for p in result.posts] == ["123"]


def test_hn_survives_limit(db, topic, now, story):
    requests = []

    def handle(req):
        requests.append(req.url.host)
        if req.url.host == "api.github.com":
            return httpx.Response(403, headers={"X-RateLimit-Remaining": "0"})
        assert req.url.params["tags"] == "ask_hn"
        assert req.url.params["numericFilters"].startswith("created_at_i>=")
        return httpx.Response(
            200, json={"hits": [story, dict(story, _tags=["comment"])], "nbHits": 2}
        )

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        result = collect(db, topic, client, now)
    assert result["status"] == "partial" and result["unique"] == 1
    assert requests.count("api.github.com") == 1
    assert result["queries"][1]["status"] == "skipped_limit"
    row = db.execute("SELECT * FROM versions").fetchone()
    assert row["url"] == "https://news.ycombinator.com/item?id=456"
    assert row["body"] == "One & two. Three."


@pytest.mark.parametrize(
    ("code", "expected", "attempts"),
    [
        (429, "rate_limited", 1),
        (500, "http_500", 3),
        (None, "timeout", 3),
        (200, "empty", 1),
        (422, "http_422", 1),
        (403, "forbidden", 1),
    ],
)
def test_errors(code, expected, attempts, now):
    requests = []

    def handle(req):
        requests.append(req)
        if code is None:
            raise httpx.ReadTimeout("test")
        return httpx.Response(code, json=dict(items=[], total_count=0))

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        result = search(client, "github", "test", now, now, 10)
    assert len(requests) == attempts and result.status == expected


def test_bad_links_and_partial_rows(now, issue):
    invalid = [
        "http://github.com/a/b/issues/2",
        "https://github.com.evil/a/b/issues/2",
        "https://github.com/a/b/issues/2)",
        "javascript:alert(0)",
    ]
    rows = [issue, *[dict(issue, html_url=url) for url in invalid]]

    def handle(req):
        return httpx.Response(200, json=dict(items=rows, total_count=len(rows)))

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        result = search(client, "github", "test", now - timedelta(days=1), now, 10)
    assert result.status == "partial" and result.skipped == 4 and len(result.posts) == 1


def test_clean_signals():
    assert clean("a\x00 b\t <style>secret</style> c\u202e") == "a b c"
    assert set(signals("手动 workaround 每天 2 hours 预算")) == {
        "workaround",
        "quantified_impact",
        "recurring",
        "budget",
    }


def test_retry_after_stops_only_current_source(db, topic, now):
    calls = []

    def handle(req):
        calls.append(req.url.host)
        if req.url.host == "api.github.com":
            return httpx.Response(503, headers={"Retry-After": "120"})
        return httpx.Response(200, json={"hits": [], "nbHits": 0})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        summary = collect(db, topic, client, now)
    assert summary["status"] == "partial"
    assert calls == ["api.github.com", "hn.algolia.com", "hn.algolia.com"]


def test_malformed_data_does_not_hide_other_results(db, topic, now, issue):
    def handle(req):
        if req.url.host == "api.github.com":
            return httpx.Response(200, json={"items": [issue], "total_count": 1})
        return httpx.Response(200, content=b"not json")

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        summary = collect(db, topic, client, now)
    assert summary["unique"] == 1 and summary["status"] == "partial"
    assert summary["queries"][-1]["status"] == "invalid_response"
