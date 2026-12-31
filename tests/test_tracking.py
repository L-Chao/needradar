import json
import sqlite3
from datetime import date, timedelta

import pytest

from needradar import tracking
from needradar.storage import migrate


def opportunities(db):
    with db:
        db.execute("INSERT INTO topics VALUES('other','{}')")
        db.executemany(
            "INSERT INTO opportunities(id,topic,evidence_key) VALUES(?,?,?)",
            [
                (1, "ai-coding", "a"),
                (2, "ai-coding", "b"),
                (3, "ai-coding", "c"),
                (4, "other", "d"),
            ],
        )


def test_decisions_and_rollback(db):
    opportunities(db)
    tracking.reject(db, 2, 1)
    t = tracking.create(db, [1, 2], "  Group  ")
    assert t["name"] == "Group"
    assert [
        r[0]
        for r in db.execute(
            "SELECT action FROM track_events WHERE other_opportunity IS NOT NULL ORDER BY id"
        )
    ] == ["reject", "confirm"]
    with pytest.raises(ValueError):
        tracking.create(db, [3, 4], "bad")
    with pytest.raises(ValueError):
        tracking.add(db, t["id"], 4)
    assert tracking.show(db, t["id"])["members"] == [1, 2]
    tracking.archive(db, t["id"])
    other = tracking.create(db, [1], "other")
    with pytest.raises(ValueError):
        tracking.restore(db, t["id"])
    assert tracking.show(db, t["id"])["archived"]
    tracking.remove(db, other["id"], 1)
    assert tracking.restore(db, t["id"])["members"] == [1, 2]
    tracking.remove(db, t["id"], 1)
    tracking.remove(db, t["id"], 2)
    assert tracking.show(db, t["id"])["archived"]
    with pytest.raises(ValueError):
        tracking.restore(db, t["id"])
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM track_events")
    db.rollback()


def test_evidence_dedup_replay_versions_and_payments(db):
    opportunities(db)
    days = [(date.today() - timedelta(days=x)).isoformat() for x in (10, 2, 0)]
    with db:
        db.execute("INSERT INTO posts VALUES(1,'github','1')")
        for version in (1, 2):
            db.execute(
                "INSERT INTO versions VALUES(?,1,?,'title','body','https://github.com/a/b/issues/1','alice','2026-01-01','[]',0)",
                (version, str(version)),
            )
        for index, (day, version) in enumerate(zip(days, (1, 2, 2), strict=True), 1):
            batch = f"b{index}"
            packet = {"materials": [{"ref": 1, "truncated": index == 1}]}
            card = {
                "id": 1,
                "evidence": [{"ref": 1}],
                "payment": {"type": "paid", "target": "software", "refs": [1]},
            }
            snapshot = {"collection": {"truncated": True}, "opportunities": [card]}
            db.execute(
                "INSERT INTO batches VALUES(?, 'ai-coding','key',?,'{}','{}')",
                (batch, json.dumps(packet)),
            )
            db.execute("INSERT INTO items VALUES(?,1,?)", (batch, version))
            db.execute(
                "INSERT INTO reports VALUES(?,'ai-coding',?,1,?)",
                (batch, day, json.dumps(snapshot)),
            )
            db.execute(
                "INSERT INTO evidence VALUES(1,?,1,'claim',?, 'paid')",
                (batch, json.dumps(["workaround"])),
            )
    track = tracking.create(db, [1], "test")
    stats = track["metrics"]
    assert stats["independent_posts"] == 1
    assert stats["first_seen"] == stats["last_seen"] == days[0]
    assert stats["new_last_7"] == 0 and stats["new_previous_7"] == 1
    assert stats["version_updates"] == 1
    assert stats["known_authors"] == 1 and stats["truncated_posts"] == 1
    assert stats["payments"] == [{"type": "paid", "target": "software", "posts": 1}]
    assert track["evidence"][0]["signals"] == ["workaround"]


def test_migration_upgrade_and_repeat(tmp_path):
    path = tmp_path / "old.db"
    migrate(path, "003")
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO topics VALUES('old','{}')")
        db.execute("INSERT INTO opportunities VALUES(1,'old','[]')")
    migrate(path)
    migrate(path)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT count(*) FROM opportunities").fetchone()[0] == 1
        assert db.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "004"


def test_sampling_gaps_and_partial_days(db):
    today = date.today()
    for days, status in [(0, "ok"), (0, "partial"), (7, "empty"), (8, "failed"), (14, "ok")]:
        day = (today - timedelta(days=days)).isoformat()
        summary = json.dumps({"until": day + "T12:00:00", "status": status})
        db.execute("INSERT INTO runs(topic,summary) VALUES('ai-coding',?)", (summary,))
    coverage = tracking._coverage(db, "ai-coding", today)
    assert coverage["sampled_days_last_7"] == coverage["sampled_days_previous_7"] == 1
    assert coverage["limited"] and len(coverage["incomplete_days"]) == 2
