"""Local report lookup and user-owned feedback."""

import json
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from .storage import encode

Status = Literal["saved", "investigate", "validating", "validated", "rejected", "ignored"]
Grade = Literal["A", "B", "C"]


def reports(db, topic=None, days=None):
    since = (date.today() - timedelta(days=days - 1)).isoformat() if days else ""
    for row in db.execute(
        """SELECT snapshot FROM reports WHERE (? IS NULL OR topic=?)
            AND day>=? ORDER BY day DESC,rowid DESC""",
        (topic, topic, since),
    ):
        yield json.loads(row[0])


def history(db, topic, days):
    for r in reports(db, topic, days):
        yield {k: r[k] for k in ("batch", "topic", "day", "revision", "analyzed", "version")} | {
            "opportunities": len(r["opportunities"])
        }


def feedback(db, oid, status, reason):
    if not db.execute("SELECT 1 FROM opportunities WHERE id=?", (oid,)).fetchone():
        raise ValueError("未知机会 ID")
    reason = reason.strip()
    if status in ("validated", "rejected") and not reason:
        raise ValueError("已验证或已否定需提供 --reason")
    with db:
        db.execute(
            "INSERT INTO feedback(opportunity,status,reason,created) VALUES (?,?,?,?)",
            (oid, status, reason, datetime.now(UTC).isoformat()),
        )
    return dict(id=oid, status=status)


def latest_status(db, oid):
    row = db.execute(
        "SELECT status FROM feedback WHERE opportunity=? ORDER BY id DESC LIMIT 1", (oid,)
    ).fetchone()
    return row[0] if row else None


def contains_text(value, term):
    """Match text values, including claims and quotes, without matching JSON keys."""
    if isinstance(value, str):
        return term in value.casefold()
    if isinstance(value, dict):
        return any(contains_text(v, term) for v in value.values())
    if isinstance(value, list):
        return any(contains_text(v, term) for v in value)
    return False


def cards(db, r):
    # Legacy reports predate the exported id. Resolve from their exact version set.
    versions = None
    for c in r["opportunities"]:
        if "id" not in c:
            if versions is None:
                versions = dict(
                    db.execute("SELECT ref,version FROM items WHERE batch=?", (r["batch"],))
                )
            key = encode(sorted(versions[e["ref"]] for e in c["evidence"]))
            c["id"] = db.execute(
                "SELECT id FROM opportunities WHERE topic=? AND evidence_key=?", (r["topic"], key)
            ).fetchone()[0]
        yield c


def opportunities(db, topic=None, days=None, grade=None, status=None, keyword="", min_score=0):
    seen = set()
    term = keyword.strip().casefold()
    for r in reports(db, topic, days):
        for c in cards(db, r):
            oid = c["id"]
            if oid in seen:
                continue
            if term and not contains_text(c, term):
                continue
            seen.add(oid)
            if (grade and c.get("grade") != grade) or c["score"] < min_score:
                continue
            current = latest_status(db, oid)
            if status and status != current:
                continue
            yield dict(topic=r["topic"], day=r["day"], batch=r["batch"], status=current, **c)


def stats(db, topic, days):
    counts = Counter()
    seen = set()
    shown = duplicates = reports_count = 0
    for r in reports(db, topic, days):
        reports_count += 1
        for c in cards(db, r):
            counts[c.get("grade", "legacy")] += 1
            if "recommended" in r and c["id"] not in r["recommended"]:
                continue
            shown += 1
            duplicates += c["id"] in seen
            seen.add(c["id"])
    actions = Counter()
    for row in db.execute(
        """SELECT f.status FROM feedback f JOIN opportunities o ON o.id=f.opportunity
           WHERE (? IS NULL OR o.topic=?) AND date(f.created,'localtime')>=?
           AND f.id=(SELECT max(id) FROM feedback WHERE opportunity=f.opportunity)""",
        (topic, topic, (date.today() - timedelta(days=days - 1)).isoformat()),
    ):
        actions[row[0]] += 1
    return dict(
        days=days,
        reports=reports_count,
        grades=counts,
        shown=shown,
        unique_shown=len(seen),
        repeats=duplicates,
        repeat_rate=duplicates / shown if shown else None,
        latest_feedback=actions,
    )
