import json
from datetime import UTC, datetime

import pytest

from needradar.collection import store_post
from needradar.collectors.base import Post
from needradar.processing import rank, signals
from needradar.screening import (
    candidate_labels,
    candidate_template,
    compare_run,
    inspect_candidates,
)


def add(db, topic, index, body, source="github", repo="same"):
    url = (
        f"https://github.com/example/{repo}/issues/{index}"
        if source == "github"
        else f"https://news.ycombinator.com/item?id={index}"
    )
    post = Post(
        source=source,
        external_id=str(index),
        url=url,
        title="Question",
        body=body,
        created=datetime(2026, 1, 1, tzinfo=UTC),
        author=None,
    )
    return store_post(db, topic.id, post)[1]


def test_rules_and_selection(db, topic):
    assert not signals("I paid for that negligence from my new limit. 1271417 Minimum")
    assert not signals("Is there any hope? Keep learning. Token budget is exhausted.")
    assert not signals("The assistant wrote a script.")
    assert signals("耗时3分钟") == ["quantified_impact"]
    assert "self_built" in signals("I wrote a script")
    assert "seeking" in signals("Any cheaper alternatives?")
    assert not signals("Alternatives")
    for i in range(1, 5):
        add(db, topic, i, "I wrote a script.")
    add(db, topic, 5, "Question", "hackernews")
    result = inspect_candidates(db, topic, limit=4)["candidates"]
    assert sum(x["selected"] for x in result) == 4
    assert any(x["reason"] == "cap_relaxed" for x in result)
    assert any(x["material"]["source"] == "hackernews" and x["selected"] for x in result)
    assert rank([], 12) == []


def test_frozen_run_comparison_and_labels(db, topic, tmp_path):
    old = add(db, topic, 1, "I paid for that negligence from my new limit.")
    other = add(db, topic, 2, "I wrote a script.", "hackernews")
    run = db.execute("INSERT INTO runs(topic,summary) VALUES(?,?)", (topic.id, "{}")).lastrowid
    db.executemany(
        "INSERT INTO hits VALUES(?,?,?)", [(run, 1, old), (run, 2, old), (run, 1, other)]
    )
    add(db, topic, 1, "Changed since run")
    compare = compare_run(db, run, limit=1)
    assert len(compare["current"]) == 2
    assert compare["baseline"][0]["material"]["id"] == old
    assert compare["current"][0]["material"]["id"] == other
    assert "body" not in inspect_candidates(db, topic, run=run)["candidates"][1]["material"]
    data = candidate_template(db, run)
    for item in data["materials"]:
        item.update(
            relevant=item["material"]["id"] == other,
            action="none",
            payment_type="none",
            payment_object="unknown",
        )
    path = tmp_path / "review.json"
    path.write_text(json.dumps(data), encoding="utf8")
    result = candidate_labels(db, path)
    assert result["reviewed"] == 2
    assert result["metrics"]["current"]["relevance"]["numerator"] == 1
    data["materials"][0]["payment_object"] = "software"
    path.write_text(json.dumps(data), encoding="utf8")
    with pytest.raises(ValueError):
        candidate_labels(db, path)
    data["materials"][0]["payment_object"] = "unknown"
    data["materials"][0]["material"]["body"] = "altered"
    path.write_text(json.dumps(data), encoding="utf8")
    with pytest.raises(ValueError):
        candidate_labels(db, path)
    with pytest.raises(ValueError):
        compare_run(db, 999)
