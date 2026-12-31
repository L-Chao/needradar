"""Exercise the CLI and immutable digests against the real schema, without network."""

import json
import sqlite3
from pathlib import Path

import pytest
from test_flow import run
from typer.testing import CliRunner

from needradar import tracking
from needradar.batches import prepare, replay, snapshot, submit
from needradar.cli import app
from needradar.library import feedback, latest_status
from needradar.reports import markdown, write
from needradar.storage import encode


def invoke(*args, code=0):
    result = CliRunner().invoke(app, list(args))
    assert result.exit_code == code, (result.output, result.exception)
    if code == 0:
        return json.loads(result.stdout)
    return result.output


def test_screening_cli_preserves_queue(db, topic, now, issue, story, tmp_path):
    rid = str(run(db, topic, now, issue, story)["run"])
    before = invoke("inspect", "--topic", topic.id)
    assert len(before["candidates"]) == 2
    assert invoke("inspect", "--run", rid)["candidates"] == before["candidates"]
    assert len(invoke("evaluate", "--compare-run", rid)["current"]) == 2
    assert invoke("evaluate", "--compare-run", rid, "--template", "bad", code=1)
    template = invoke("evaluate", "--candidate-template", rid)
    path = tmp_path / "labels.json"
    path.write_text(encode(template), encoding="utf8")
    assert invoke("evaluate", "--candidate-labels", str(path), code=1)
    for row in template["materials"]:
        row.update(relevant=True, action="none", payment_type="none", payment_object="unknown")
    path.write_text(encode(template), encoding="utf-8-sig")
    metrics = invoke("evaluate", "--candidate-labels", str(path))["metrics"]["current"]
    assert metrics["relevance"]["rate"] == 1
    assert metrics["purchase_signal_precision"]["rate"] is None
    assert metrics["purchase_signal_recall"]["rate"] is None
    assert invoke("inspect") == before
    assert not db.execute("SELECT * FROM batches").fetchall()


def test_confirmation_digest_and_history(db, topic, now, issue, story, card):
    run(db, topic, now, issue, story)
    raw = encode(dict(opportunities=[card]))

    def next_report():
        return submit(db, prepare(db, topic, limit=1)["id"], raw)

    first = next_report()
    second = next_report()
    left, right = first["recommended"][0], second["recommended"][0]
    feedback(db, left, "investigate", "never include this text")
    assert second["tracking"] == {"changes": [], "suggestions": 1}
    assert "待确认关联" in markdown(second)
    assert invoke("track", "list") == []
    suggestions = invoke("track", "suggest")
    assert len(suggestions) == 1 and "never include" not in encode(suggestions)
    a, b = str(left), str(right)
    invoke("track", "reject", b, a)
    assert invoke("track", "suggest") == []
    group = invoke("track", "create", a, b, "--name", "<demo>")
    assert group["metrics"]["coverage"]["limited"]
    gid = str(group["id"])
    assert invoke("track", "list")[0]["members"] == 2
    assert invoke("track", "suggest") == []
    assert invoke("track", "show", gid)["metrics"]["independent_posts"] == 2

    def repeat():
        return submit(db, replay(db, first["batch"])["id"], raw)

    digest = repeat()
    assert digest["tracking"]["changes"] == [
        dict(
            id=group["id"],
            name="<demo>",
            new_posts=2,
            total_posts=2,
            updates=0,
            action_posts=2,
            payment_posts=0,
        )
    ]
    assert digest["tracking"]["suggestions"] == 0
    assert "&lt;demo&gt;" in markdown(digest) and "never include" not in encode(digest)
    assert submit(db, digest["batch"], raw) == digest
    paths = write(digest)
    original = {kind: Path(paths[kind]).read_bytes() for kind in ("md", "json")}
    invoke("track", "rename", gid, "--name", "renamed")
    invoke("track", "remove", gid, a)
    assert invoke("track", "show", gid)["members"] == [right]
    invoke("track", "add", gid, a)
    invoke("track", "archive", gid)
    assert invoke("track", "list") == []
    assert invoke("track", "list", "--archived")[0]["name"] == "renamed"
    invoke("track", "restore", gid)
    assert not repeat()["tracking"]["changes"]
    assert latest_status(db, left) == "investigate"
    assert snapshot(db, batch=digest["batch"]) == digest
    rebuilt = write(snapshot(db, batch=digest["batch"]))
    assert all(Path(rebuilt[key]).read_bytes() == data for key, data in original.items())
    assert snapshot(db, batch=second["batch"]) == second

    run(db, topic, now, dict(issue, body="updated"))
    changed = next_report()
    assert not changed["tracking"]["changes"]
    invoke("track", "add", gid, str(changed["recommended"][0]))
    delta = repeat()["tracking"]["changes"][0]
    assert (delta["new_posts"], delta["updates"], delta["total_posts"]) == (0, 1, 2)
    assert not repeat()["tracking"]["changes"]
    assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_digest_rolls_back_with_report(db, topic, now, issue, card):
    run(db, topic, now, issue)
    raw = encode(dict(opportunities=[card]))
    first = submit(db, prepare(db, topic)["id"], raw)
    tracking.create(db, first["recommended"], "test")
    batch = replay(db, first["batch"])["id"]
    db.execute("""CREATE TEMP TRIGGER fail_insert BEFORE INSERT ON reports
                BEGIN SELECT RAISE(ABORT,'interrupted'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="interrupted"):
        submit(db, batch, raw)
    assert not db.execute("SELECT * FROM track_reported").fetchall()
    assert db.execute("SELECT result FROM batches WHERE id=?", (batch,)).fetchone()[0] is None
    db.execute("DROP TRIGGER fail_insert")
    assert submit(db, batch, raw)["tracking"]["changes"][0]["new_posts"] == 1
