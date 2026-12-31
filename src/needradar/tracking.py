"""User-confirmed opportunity tracks and evidence-based descriptive statistics."""

import json
from collections import Counter
from datetime import UTC, date, datetime

from . import library
from .storage import encode

ACTION_SIGNALS = {"workaround", "switching", "purchase"}


def _event(db, action, track=None, opportunity=None, other=None, detail=None):
    db.execute(
        "INSERT INTO track_events(track,action,opportunity,other_opportunity,detail,created) VALUES(?,?,?,?,?,?)",
        (track, action, opportunity, other, encode(detail or {}), datetime.now(UTC).isoformat()),
    )


def _track(db, track):
    row = db.execute("SELECT * FROM tracks WHERE id=?", (track,)).fetchone()
    if not row:
        raise ValueError("未知追踪组 ID")
    return row


def _name(name):
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 120:
        raise ValueError("追踪组名称须为 1 至 120 个字符")
    return name.strip()


def _opportunities(db, ids):
    if not ids or len(ids) != len(set(ids)) or any(type(i) is not int for i in ids):
        raise ValueError("请提供不重复的机会 ID")
    rows = [
        db.execute("SELECT id,topic FROM opportunities WHERE id=?", (i,)).fetchone() for i in ids
    ]
    if any(r is None for r in rows):
        raise ValueError("未知机会 ID")
    if len({r["topic"] for r in rows}) != 1:
        raise ValueError("只能关联同一主题的机会")
    return rows[0]["topic"]


def _confirm_pairs(db, track, ids):
    ids = sorted(ids)
    for index, left in enumerate(ids):
        for right in ids[index + 1 :]:
            last = db.execute(
                "SELECT action FROM track_events WHERE opportunity=? AND other_opportunity=? AND action IN ('reject','confirm') ORDER BY id DESC LIMIT 1",
                (left, right),
            ).fetchone()
            if last and last[0] == "reject":
                _event(db, "confirm", track, left, right)


def create(db, ids: list[int], name: str):
    name = _name(name)
    with db:
        db.execute("BEGIN IMMEDIATE")
        topic = _opportunities(db, ids)
        if any(
            db.execute(
                "SELECT 1 FROM track_members WHERE opportunity=? AND active=1", (i,)
            ).fetchone()
            for i in ids
        ):
            raise ValueError("机会已属于活跃追踪组")
        track = db.execute(
            "INSERT INTO tracks(topic,name,created) VALUES(?,?,?)",
            (topic, name, datetime.now(UTC).isoformat()),
        ).lastrowid
        for oid in ids:
            db.execute("INSERT INTO track_members VALUES(?,?,1)", (track, oid))
            _event(db, "add", track, oid)
        _event(db, "create", track, detail={"name": name})
        _confirm_pairs(db, track, ids)
    return show(db, track)


def add(db, track, oid):
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = _track(db, track)
        if row["archived"]:
            raise ValueError("请先恢复追踪组")
        if _opportunities(db, [oid]) != row["topic"]:
            raise ValueError("只能关联同一主题的机会")
        if db.execute(
            "SELECT 1 FROM track_members WHERE opportunity=? AND active=1", (oid,)
        ).fetchone():
            raise ValueError("机会已属于活跃追踪组")
        ids = [
            r[0]
            for r in db.execute(
                "SELECT opportunity FROM track_members WHERE track=? AND active=1", (track,)
            )
        ]
        db.execute(
            "INSERT INTO track_members VALUES(?,?,1) ON CONFLICT(track,opportunity) DO UPDATE SET active=1",
            (track, oid),
        )
        _event(db, "add", track, oid)
        _confirm_pairs(db, track, ids + [oid])
    return show(db, track)


def remove(db, track, oid):
    with db:
        db.execute("BEGIN IMMEDIATE")
        _track(db, track)
        cur = db.execute(
            "UPDATE track_members SET active=0 WHERE track=? AND opportunity=? AND active=1",
            (track, oid),
        )
        if not cur.rowcount:
            raise ValueError("机会不是活跃成员")
        _event(db, "remove", track, oid)
        if not db.execute(
            "SELECT 1 FROM track_members WHERE track=? AND active=1", (track,)
        ).fetchone():
            db.execute("UPDATE tracks SET archived=1 WHERE id=?", (track,))
            _event(db, "archive", track, detail={"automatic": True})
    return show(db, track)


def reject(db, left, right):
    with db:
        db.execute("BEGIN IMMEDIATE")
        _opportunities(db, [left, right])
        left, right = sorted((left, right))
        if db.execute(
            "SELECT 1 FROM track_members a JOIN track_members b ON a.track=b.track WHERE a.opportunity=? AND b.opportunity=? AND a.active=1 AND b.active=1",
            (left, right),
        ).fetchone():
            raise ValueError("同组成员请先移除再否定关联")
        _event(db, "reject", opportunity=left, other=right)
    return {"left": left, "right": right, "rejected": True}


def rename(db, track, name):
    name = _name(name)
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = _track(db, track)
        db.execute("UPDATE tracks SET name=? WHERE id=?", (name, track))
        _event(db, "rename", track, detail={"from": row["name"], "to": name})
    return show(db, track)


def archive(db, track):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if _track(db, track)["archived"]:
            raise ValueError("追踪组已归档")
        db.execute("UPDATE track_members SET active=2 WHERE track=? AND active=1", (track,))
        db.execute("UPDATE tracks SET archived=1 WHERE id=?", (track,))
        _event(db, "archive", track, detail={"automatic": False})
    return show(db, track)


def restore(db, track):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not _track(db, track)["archived"]:
            raise ValueError("追踪组未归档")
        ids = [
            r[0]
            for r in db.execute(
                "SELECT opportunity FROM track_members WHERE track=? AND active=2", (track,)
            )
        ]
        if not ids:
            raise ValueError("空追踪组无法恢复")
        if any(
            db.execute(
                "SELECT 1 FROM track_members WHERE opportunity=? AND active=1", (i,)
            ).fetchone()
            for i in ids
        ):
            raise ValueError("成员已属于其他活跃追踪组")
        db.execute("UPDATE track_members SET active=1 WHERE track=? AND active=2", (track,))
        db.execute("UPDATE tracks SET archived=0 WHERE id=?", (track,))
        _event(db, "restore", track)
        _confirm_pairs(db, track, ids)
    return show(db, track)


def list_tracks(db, topic=None, archived=False):
    return [
        dict(
            id=r["id"],
            topic=r["topic"],
            name=r["name"],
            archived=bool(r["archived"]),
            members=r["members"],
        )
        for r in db.execute(
            """SELECT t.*, (SELECT count(*) FROM track_members m WHERE m.track=t.id AND m.active IN (1,2)) members FROM tracks t WHERE (? IS NULL OR t.topic=?) AND t.archived=? ORDER BY t.id""",
            (topic, topic, int(archived)),
        )
    ]


def digest(db, topic, batch):
    """Mark only newly confirmed versions, inside the report transaction."""
    changes = []
    for group in list_tracks(db, topic):
        track = group["id"]
        seen = dict(
            db.execute(
                """SELECT s.version,v.post FROM track_reported s
            JOIN versions v ON v.id=s.version WHERE s.track=?""",
                (track,),
            )
        )
        posts, fresh, actions, payment = set(), {}, set(), set()
        for row in db.execute(
            """SELECT v.post,i.version,e.signals,e.payment FROM track_members m
            JOIN evidence e ON e.opportunity=m.opportunity
            JOIN items i ON i.batch=e.batch AND i.ref=e.ref
            JOIN versions v ON v.id=i.version WHERE m.track=? AND m.active=1""",
            (track,),
        ):
            post = row["post"]
            posts.add(post)
            if row["version"] in seen:
                continue
            fresh[row["version"]] = post
            if ACTION_SIGNALS.intersection(json.loads(row["signals"])):
                actions.add(post)
            if row["payment"]:
                payment.add(post)
        if not fresh:
            continue
        added = set(fresh.values()) - set(seen.values())
        changes.append(
            dict(
                id=track,
                name=group["name"],
                new_posts=len(added),
                total_posts=len(posts),
                updates=len(fresh) - len(added),
                action_posts=len(actions),
                payment_posts=len(payment),
            )
        )
        db.executemany(
            "INSERT INTO track_reported(track,version,batch) VALUES(?,?,?)",
            [(track, version, batch) for version in fresh],
        )
    return changes


def evidence_rows(db, track):
    _track(db, track)
    rows = db.execute(
        """SELECT e.*,i.version,v.post,v.author,v.url,v.title,v.created,p.source,r.day,
        b.packet,r.snapshot FROM track_members m JOIN evidence e ON e.opportunity=m.opportunity
        JOIN items i ON i.batch=e.batch AND i.ref=e.ref JOIN versions v ON v.id=i.version
        JOIN posts p ON p.id=v.post JOIN reports r ON r.batch=e.batch JOIN batches b ON b.id=e.batch
        WHERE m.track=? AND m.active IN (1,2) ORDER BY r.day,r.rowid,e.ref""",
        (track,),
    )
    posts = {}
    for r in rows:
        packet = json.loads(r["packet"])
        material = next((m for m in packet.get("materials", []) if m["ref"] == r["ref"]), {})
        item = posts.setdefault(
            r["post"],
            dict(
                post_id=r["post"],
                version_id=r["version"],
                first_day=r["day"],
                last_day=r["day"],
                source=r["source"],
                title=r["title"],
                url=r["url"],
                author=r["author"],
                source_date=r["created"],
                signals=[],
                opportunities=[],
                claims=[],
                payments=[],
                versions=[],
                truncated=False,
                collection=[],
            ),
        )
        if r["opportunity"] not in item["opportunities"]:
            item["opportunities"].append(r["opportunity"])
        if r["claim"] not in item["claims"]:
            item["claims"].append(r["claim"])
        item["signals"] = sorted(set(item["signals"]) | set(json.loads(r["signals"])))
        if r["version"] not in item["versions"]:
            item["versions"].append(r["version"])
            item.update(last_day=r["day"], version_id=r["version"], title=r["title"], url=r["url"])
        item["truncated"] |= bool(material.get("truncated"))
        snapshot = json.loads(r["snapshot"])
        collection = snapshot.get("collection", {})
        if collection not in item["collection"]:
            item["collection"].append(collection)
        if r["payment"]:
            for card in library.cards(db, snapshot):
                if card["id"] == r["opportunity"]:
                    payment = card.get("payment", {})
                    if r["ref"] in payment.get("refs", []):
                        value = {"type": r["payment"], "target": payment.get("target", "unknown")}
                        if value not in item["payments"]:
                            item["payments"].append(value)
    return list(posts.values())


def _coverage(db, topic, today):
    """Count days with successful or partial samples, independent of card volume."""
    days, incomplete = set(), set()
    for row in db.execute("SELECT summary FROM runs WHERE topic=?", (topic,)):
        run = json.loads(row[0])
        if not run.get("until"):
            continue
        day = datetime.fromisoformat(run["until"]).astimezone().date()
        if not 0 <= (today - day).days < 14:
            continue
        if run["status"] not in ("empty", "ok"):
            incomplete.add(day)
        if run["status"] in ("partial", "empty", "ok"):
            days.add(day)
    recent = sum((today - d).days < 7 for d in days)
    return dict(
        sampled_days_last_7=recent,
        sampled_days_previous_7=len(days) - recent,
        incomplete_days=sorted(d.isoformat() for d in incomplete),
        limited=len(days) < 14 or bool(incomplete),
    )


def show(db, track):
    row = _track(db, track)
    members = [
        r[0]
        for r in db.execute(
            "SELECT opportunity FROM track_members WHERE track=? AND active IN (1,2) ORDER BY opportunity",
            (track,),
        )
    ]
    evidence = evidence_rows(db, track)
    today = date.today()

    def age(item):
        return (today - date.fromisoformat(item["first_day"])).days

    signals = Counter(s for e in evidence for s in e["signals"])
    payments = Counter((p["type"], p["target"]) for e in evidence for p in e["payments"])
    events = [
        dict(
            id=r["id"],
            action=r["action"],
            opportunity=r["opportunity"],
            other_opportunity=r["other_opportunity"],
            detail=json.loads(r["detail"]),
            created=r["created"],
        )
        for r in db.execute("SELECT * FROM track_events WHERE track=? ORDER BY id", (track,))
    ]
    return dict(
        id=row["id"],
        topic=row["topic"],
        name=row["name"],
        archived=bool(row["archived"]),
        members=members,
        evidence=evidence,
        events=events,
        metrics=dict(
            first_seen=min((e["first_day"] for e in evidence), default=None),
            last_seen=max((e["first_day"] for e in evidence), default=None),
            independent_posts=len(evidence),
            known_authors=len({(e["source"], e["author"]) for e in evidence if e["author"]}),
            missing_authors=sum(not e["author"] for e in evidence),
            platforms=sorted({e["source"] for e in evidence}),
            new_last_7=sum(0 <= age(e) < 7 for e in evidence),
            new_previous_7=sum(7 <= age(e) < 14 for e in evidence),
            version_updates=sum(len(e["versions"]) - 1 for e in evidence),
            signals=dict(signals),
            action_posts=sum(bool(ACTION_SIGNALS.intersection(e["signals"])) for e in evidence),
            payment_posts=sum(bool(e["payments"]) for e in evidence),
            payments=[dict(type=k[0], target=k[1], posts=v) for k, v in sorted(payments.items())],
            truncated_posts=sum(e["truncated"] for e in evidence),
            coverage=_coverage(db, row["topic"], today),
            sampling_note="按首次归档日统计组内原帖。采集缺失或截断会影响两周对比，不能推断市场规模。",
        ),
    )
