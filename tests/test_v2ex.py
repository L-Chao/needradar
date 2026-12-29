import json
from datetime import timedelta

import httpx
import pytest

from needradar.collection import collect
from needradar.collectors import search
from needradar.topics import Subscription, Topic


def test_missing_credentials(db, topic, now):
    topic.sources["v2ex"].enabled = True

    def handle(req):
        assert req.url.host != "www.v2ex.com"
        return httpx.Response(200, json={"items": [], "hits": [], "total_count": 0, "nbHits": 0})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        summary = collect(db, topic, client, now)
    assert summary["status"] == "partial"
    assert summary["queries"][-1]["status"] == "missing_token"


def test_anonymous_content_only(db, topic, now, monkeypatch):
    monkeypatch.setenv("V2EX_TOKEN", "test-secret")
    topic.sources = {"v2ex": Subscription(nodes=["programmer"], queries=["工具"])}
    calls = []
    item = dict(id=33, title="有没有工具", content="restricted", created=int(now.timestamp()) - 20)

    def handle(req):
        calls.append(req.url.path)
        assert req.url.host == "www.v2ex.com"
        if req.url.path.startswith("/api/v2/"):
            assert req.headers["authorization"] == "Bearer test-secret"
            rows = [
                item,
                dict(item, id=34),
                dict(item, id=35, title="无关"),
                dict(item, id=44, created=1),
            ]
            if req.url.params["p"] == "2":
                rows = []
            return httpx.Response(
                200,
                json={"success": True, "result": rows},
                headers={"Set-Cookie": "sid=secret; Path=/"},
            )
        assert "authorization" not in req.headers and "cookie" not in req.headers
        if req.url.params["id"] == "34":
            return httpx.Response(200, json=[])
        assert req.url.params["id"] == "33"
        return httpx.Response(
            200, json=[dict(item, node={"name": "programmer"}, content="<p>公开正文</p>")]
        )

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        summary = collect(db, topic, client, now)
        assert collect(db, topic, client, now)["new"] == 0
    assert summary["status"] == "partial" and summary["new"] == 1 and len(calls) == 8
    assert "test-secret" not in json.dumps(summary)
    row = db.execute("SELECT * FROM versions").fetchone()
    assert row["body"] == "公开正文" and row["url"] == "https://www.v2ex.com/t/33"


@pytest.mark.parametrize("status", [401, 429, 503])
def test_v2_errors(now, monkeypatch, status):
    monkeypatch.setenv("V2EX_TOKEN", "fixture")

    def handle(req):
        return httpx.Response(status)

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        result = search(client, "v2ex", "qna", now - timedelta(days=1), now, 10, ["工具"])
    assert result.status == ("rate_limited" if status == 429 else f"http_{status}")


def test_unsafe_node_rejected():
    with pytest.raises(ValueError):
        Topic(id="test", name="test", sources={"v2ex": {"nodes": ["../members"], "queries": ["q"]}})
