import json
import sqlite3
from datetime import timedelta
from pathlib import Path

import httpx
import pytest

from needradar.batches import prepare, snapshot, submit
from needradar.collection import collect
from needradar.reports import markdown, write
from needradar.storage import migrate, save_topic

EMPTY = '{"opportunities":[]}'


def run(db, topic, now, issue, story=None):
    def handle(req):
        data = (
            {"items": [issue], "total_count": 1}
            if req.url.host == "api.github.com"
            else {"hits": [story] if story else [], "nbHits": int(story is not None)}
        )
        return httpx.Response(200, json=data)

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        return collect(db, topic, client, now)


def test_cross_day_topic_backlog_and_config(db, topic, now, issue, story):
    assert not prepare(db, topic)["materials"]
    result = run(db, topic, now, issue, story)
    assert (result["hits"], result["unique"], result["new"]) == (5, 2, 2)
    packet = prepare(db, topic, 1)
    assert packet["materials"][0]["source"] == "github"
    assert prepare(db, topic) == packet
    first = submit(db, packet["id"], EMPTY)
    assert "本批未发现" in markdown(first)
    assert run(db, topic, now + timedelta(days=1), issue, story)["new"] == 0
    second = prepare(db, topic)
    assert len(second["materials"]) == 1 and second["materials"][0]["source"] == "hackernews"
    submit(db, second["id"], EMPTY)
    assert not prepare(db, topic)["materials"]
    other = topic.model_copy(update={"id": "other"})
    save_topic(db, other)
    assert run(db, other, now, issue, story)["new"] == 2
    assert len(prepare(db, other)["materials"]) == 2
    assert db.execute("SELECT count(*) FROM versions").fetchone()[0] == 2
    topic.analysis.language = "en"
    assert len(prepare(db, topic)["materials"]) == 2


def test_version_frozen_idempotent_export(db, topic, now, issue, card):
    run(db, topic, now, issue)
    batch = prepare(db, topic)
    changed = dict(issue, body="edited", html_url="https://github.com/example/new/issues/1")
    assert run(db, topic, now, changed)["updated"] == 1
    assert prepare(db, topic) == batch
    raw = json.dumps(dict(opportunities=[card]))
    first = submit(db, batch["id"], raw)
    assert first == submit(db, batch["id"], raw)
    with pytest.raises(ValueError, match="已完成"):
        submit(db, batch["id"], EMPTY)
    assert first["opportunities"][0]["evidence"][0]["url"] == issue["html_url"]
    second = prepare(db, topic)
    assert second["materials"][0]["excerpts"][0]["text"] == "edited"
    report = submit(db, second["id"], raw)
    assert report["revision"] == 2
    assert report["opportunities"][0]["evidence"][0]["url"] == changed["html_url"]
    assert snapshot(db, batch=batch["id"]) == first
    path = Path(write(first)["md"])
    path.unlink()
    assert Path(write(snapshot(db, batch=batch["id"]))["md"]).read_text(
        encoding="utf8"
    ) == markdown(first)
    forced = prepare(db, topic, force=True)
    assert submit(db, forced["id"], raw)["revision"] == 3
    assert db.execute("SELECT count(*) FROM opportunities").fetchone()[0] == 2
    assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_migration(tmp_path):
    path = tmp_path / "test.db"
    migrate(path, "001")
    db = sqlite3.connect(path)
    with db:
        db.execute("INSERT INTO topics VALUES ('prior','{}')")
    migrate(path)
    migrate(path)
    assert db.execute("SELECT count(*) FROM reports").fetchone() == (0,)
    assert db.execute("SELECT id FROM topics").fetchone() == ("prior",)
    db.close()


@pytest.mark.parametrize(
    "case",
    [
        "malformed",
        "extra",
        "ref",
        "duplicate",
        "signal",
        "blank",
        "url",
        "boolean",
        "range",
        "cards",
        "payment",
        "quote",
        "target",
        "missing",
    ],
)
def test_reject_then_recover(db, topic, now, issue, card, case):
    run(db, topic, now, issue)
    batch = prepare(db, topic)
    e = card["evidence"][0]
    match case:
        case "extra":
            card["score"] = 100
        case "ref":
            e["ref"] = 2
        case "duplicate":
            card["evidence"].append(e)
        case "signal":
            e["signals"] = ["spam"]
        case "blank":
            card["risk"] = "  "
        case "url":
            e["claim"] = "https://fake.test"
        case "boolean":
            e["ref"] = True
        case "range":
            card["assessment"]["pain"]["value"] = 6
        case "payment":
            card["payment"].update(type="paid", target="software", refs=[])
        case "quote" | "target" | "missing":
            card["payment"].update(
                type="paid", target="unknown" if case == "target" else "software", refs=[1]
            )
            e["signals"] = ["purchase"]
            if case != "missing":
                e["quote"] = "not present"
    raw = json.dumps({"opportunities": [card] * (7 if case == "cards" else 1)})
    with pytest.raises(ValueError):
        submit(db, batch["id"], "{" if case == "malformed" else raw)
    assert prepare(db, topic) == batch
    assert db.execute("SELECT count(*) FROM reports").fetchone()[0] == 0
    assert submit(db, batch["id"], EMPTY)["revision"] == 1


@pytest.mark.parametrize(
    ("kind", "tag", "value", "level"),
    [
        ("interest", "seeking", 4, "E3"),
        ("budget", "budget", 12, "E4"),
        ("request", "seeking", 8, "E4"),
        ("paid", "purchase", 20, "E5"),
    ],
)
def test_payment_scoring(db, topic, now, issue, card, kind, tag, value, level):
    quote = f"fixture for {kind}"
    run(db, topic, now, dict(issue, body=quote))
    batch = prepare(db, topic)
    card["payment"].update(type=kind, target="service", refs=[1])
    card["evidence"][0].update(signals=["workaround", tag], quote=quote)
    card["risk"] = "<img src=x> [link](bad)"
    report = submit(db, batch["id"], json.dumps(dict(opportunities=[card])))
    item = report["opportunities"][0]
    assert item["score"] == 52 + value and item["level"] == level
    assert "服务" in markdown(report) and "<img" not in markdown(report)


def test_author_count(card):
    from needradar.analysis import Opportunity, score

    rows = [
        dict(source="github", author=a, created="2026-01-01")
        for a in [None, "a", "a", "b", "c", "d"]
    ]
    rows.append(dict(source="hackernews", author="d", created="2026-01-02"))
    parsed = Opportunity.model_validate(card)
    assert [score(parsed, rows[:n])["points"]["independence"] for n in range(1, 8)] == [
        0,
        3,
        3,
        9,
        12,
        12,
        15,
    ]
    assert score(parsed, rows)["missing_authors"] == 1


def test_hidden_payment_cannot_be_quoted(db, topic, now, issue, card):
    run(db, topic, now, dict(issue, body="X" * 1600 + " Unseen sentence." + "Y" * 1800))
    batch = prepare(db, topic)
    material = batch["materials"][0]
    assert material["truncated"] and sum(len(x["text"]) for x in material["excerpts"]) <= 1200
    assert "purchase" not in json.dumps(material)
    card["payment"].update(type="paid", target="software", refs=[1])
    card["evidence"][0].update(signals=["purchase"], quote="Unseen sentence.")
    with pytest.raises(ValueError, match="quote"):
        submit(db, batch["id"], json.dumps(dict(opportunities=[card])))


def test_report_write_failure_is_recoverable(db, topic, now, issue, monkeypatch):
    run(db, topic, now, issue)
    batch = prepare(db, topic)
    report = submit(db, batch["id"], EMPTY)

    def fail(*args):
        raise OSError("disk error")

    with monkeypatch.context() as m:
        m.setattr(Path, "replace", fail)
        with pytest.raises(OSError):
            write(report)
    assert submit(db, batch["id"], EMPTY) == report
    restored = write(snapshot(db, batch=batch["id"]))
    assert json.loads(Path(restored["json"]).read_text(encoding="utf8")) == report
