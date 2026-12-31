import json
from collections import Counter
from datetime import datetime
from hashlib import sha256
from uuid import uuid4

from . import similarity, tracking
from .analysis import PROMPT, VERSION, Opportunity, Result, grade, score, validate
from .library import latest_status
from .processing import excerpts, select
from .storage import encode


def replay(db, batch):
    """Reopen the exact frozen packet, not today's version of the discussion."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT * FROM batches WHERE id=? AND result IS NOT NULL", (batch,)
        ).fetchone()
        if not row:
            raise ValueError("请选择已完成的批次")
        key = uuid4().hex
        packet = json.loads(row["packet"])
        packet["id"] = key
        packet["replay_of"] = batch
        db.execute(
            "INSERT INTO batches VALUES(?,?,?,?,?,NULL)",
            (key, row["topic"], row["config_key"], encode(packet), row["summary"]),
        )
        db.execute("INSERT INTO items SELECT ?,ref,version FROM items WHERE batch=?", (key, batch))
        return packet


def analysis_config(topic):
    context = topic.model_dump(include={"name", "description", "audience", "exclude", "analysis"})
    return context, sha256(encode([VERSION, context]).encode()).hexdigest()


def candidate_rows(db, topic, config_key, *, force=False):
    return db.execute(
        """SELECT v.*,p.source FROM candidates c
        JOIN versions v ON v.id=c.version JOIN posts p ON p.id=c.post
        WHERE c.topic=? AND (? OR NOT EXISTS (
            SELECT 1 FROM items i JOIN batches b ON b.id=i.batch
            WHERE i.version=v.id AND b.topic=c.topic AND b.config_key=? AND b.result IS NOT NULL))
        """,
        (topic.id, force, config_key),
    ).fetchall()


def prepare(db, topic, limit=12, force=False):
    context, config_key = analysis_config(topic)
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not force:
            legacy_key = sha256(encode(["host-v1", context]).encode()).hexdigest()
            pending = db.execute(
                """SELECT packet FROM batches WHERE topic=? AND config_key IN (?,?)
                AND result IS NULL ORDER BY rowid LIMIT 1""",
                (topic.id, config_key, legacy_key),
            ).fetchone()
            if pending:
                return json.loads(pending[0])
        rows = candidate_rows(db, topic, config_key, force=force)
        rows = select(rows, min(limit, topic.collection.max_candidates))
        if not rows:
            return {"id": None, "materials": [], "status": "no_pending"}
        run = db.execute(
            "SELECT summary FROM runs WHERE topic=? ORDER BY id DESC LIMIT 1", (topic.id,)
        ).fetchone()
        key = uuid4().hex
        materials = [
            dict(
                ref=i,
                source=r["source"],
                created=r["created"],
                title=r["title"][:300],
                excerpts=excerpts(r["body"]),
                truncated=len(r["body"]) > 1200 or len(r["title"]) > 300,
            )
            for i, r in enumerate(rows, 1)
        ]
        packet = dict(
            id=key,
            version=VERSION,
            topic=context,
            materials=materials,
            prompt=PROMPT,
            schema=Result.model_json_schema(),
        )
        db.execute(
            "INSERT INTO batches VALUES(?,?,?,?,?,NULL)",
            (key, topic.id, config_key, encode(packet), run[0]),
        )
        db.executemany(
            "INSERT INTO items VALUES(?,?,?)", [(key, i, r["id"]) for i, r in enumerate(rows, 1)]
        )
        return packet


def archive_card(db, topic, batch, card, refs):
    rows = [refs[e.ref] for e in card.evidence]
    key = encode(sorted(r["id"] for r in rows))
    db.execute("INSERT OR IGNORE INTO opportunities(topic,evidence_key) VALUES(?,?)", (topic, key))
    oid = db.execute(
        "SELECT id FROM opportunities WHERE topic=? AND evidence_key=?", (topic, key)
    ).fetchone()[0]
    data = card.model_dump()
    data.update(score(card, rows))
    if isinstance(card, Opportunity):
        data.update(id=oid, grade=grade(card))
    for e, r in zip(data["evidence"], rows, strict=True):
        payment = card.payment.type if e["ref"] in card.payment.refs else None
        db.execute(
            "INSERT INTO evidence VALUES(?,?,?,?,?,?)",
            (oid, batch, e["ref"], e["claim"], encode(e["signals"]), payment),
        )
        e.update(source=r["source"], url=r["url"], created=r["created"])
    return data


def submit(db, key, raw):
    with db:
        db.execute("BEGIN IMMEDIATE")
        batch = db.execute("SELECT * FROM batches WHERE id=?", (key,)).fetchone()
        if not batch:
            raise ValueError("未知分析 ID")
        packet = json.loads(batch["packet"])
        result = validate(raw, packet)
        encoded = encode(result.model_dump())
        if batch["result"]:
            if encoded != batch["result"]:
                raise ValueError("该批次已完成，重新分析请使用 prepare --force")
            return snapshot(db, batch=key)
        refs = {
            row["ref"]: row
            for row in db.execute(
                """SELECT i.ref,v.*,p.source FROM items i
            JOIN versions v ON i.version=v.id JOIN posts p ON p.id=v.post WHERE batch=?""",
                (key,),
            )
        }
        topic = batch["topic"]
        cards = [archive_card(db, topic, key, card, refs) for card in result.opportunities]
        cards.sort(key=lambda c: (c["score"], c["level"], c["latest"]), reverse=True)
        if packet["version"] == VERSION:
            cards.sort(key=lambda c: c["grade"])
        day = datetime.now().astimezone().date().isoformat()
        revision = db.execute(
            "SELECT coalesce(max(revision),0)+1 FROM reports WHERE topic=? AND day=?", (topic, day)
        ).fetchone()[0]
        report = dict(
            batch=key,
            version=packet["version"],
            topic=topic,
            name=packet["topic"]["name"],
            day=day,
            revision=revision,
            collection=json.loads(batch["summary"]),
            analyzed=len(refs),
            opportunities=cards,
        )
        if packet["version"] == VERSION:
            report["selected"] = dict(Counter(m["source"] for m in packet["materials"]))
            report["recommended"] = [
                c["id"]
                for c in cards
                if c["grade"] != "C" and latest_status(db, c["id"]) not in {"ignored", "rejected"}
            ][:3]
            # Read history before inserting the current snapshot. Replays never
            # create another suggestion for the same evidence set.
            new_ids = [
                c["id"]
                for c in cards
                if not db.execute(
                    "SELECT 1 FROM evidence WHERE opportunity=? AND batch<>? LIMIT 1",
                    (c["id"], key),
                ).fetchone()
            ]
            pending = (
                similarity.suggest(db, topic, new_ids=new_ids, incoming=cards) if new_ids else []
            )
            report["tracking"] = {
                "changes": tracking.digest(db, topic, key),
                "suggestions": len(pending),
            }
        db.execute("UPDATE batches SET result=? WHERE id=?", (encoded, key))
        db.execute(
            "INSERT INTO reports VALUES(?,?,?,?,?)", (key, topic, day, revision, encode(report))
        )
        return report


def snapshot(db, topic=None, batch=None):
    if batch:
        row = db.execute("SELECT snapshot FROM reports WHERE batch=?", (batch,)).fetchone()
    else:
        row = db.execute(
            """SELECT snapshot FROM reports WHERE topic=?
            ORDER BY day DESC,revision DESC LIMIT 1""",
            (topic,),
        ).fetchone()
    if not row:
        raise ValueError("没有对应的已归档日报")
    return json.loads(row[0])
