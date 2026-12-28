import json
from datetime import datetime
from hashlib import sha256
from uuid import uuid4

from .analysis import PROMPT, VERSION, Result, score, validate
from .storage import encode


def prepare(db, topic, limit=12, force=False):
    context = topic.model_dump(include={"name", "description", "audience", "exclude", "analysis"})
    config_key = sha256(encode([VERSION, context]).encode()).hexdigest()
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not force:
            pending = db.execute(
                """SELECT packet FROM batches WHERE topic=? AND config_key=?
                AND result IS NULL ORDER BY rowid LIMIT 1""",
                (topic.id, config_key),
            ).fetchone()
            if pending:
                return json.loads(pending[0])
        rows = db.execute(
            """SELECT v.*,p.source FROM candidates c
            JOIN versions v ON v.id=c.version JOIN posts p ON p.id=c.post
            WHERE c.topic=? AND (? OR NOT EXISTS (
                SELECT 1 FROM items i JOIN batches b ON b.id=i.batch
                WHERE i.version=v.id AND b.topic=c.topic AND b.config_key=? AND b.result IS NOT NULL))
            ORDER BY v.priority DESC,v.created DESC,v.id LIMIT ?""",
            (topic.id, force, config_key, min(limit, topic.collection.max_candidates)),
        ).fetchall()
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
                body=r["body"][:700],
                truncated=len(r["body"]) > 700 or len(r["title"]) > 300,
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
