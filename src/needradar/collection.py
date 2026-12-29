from datetime import UTC, datetime, timedelta
from hashlib import sha256

from .collectors import Result, search
from .processing import priority, signals
from .storage import encode


def store_post(db, topic, p):
    post_key = (p.source, p.external_id)
    db.execute("INSERT OR IGNORE INTO posts(source,external_id) VALUES(?,?)", post_key)
    pid = db.execute("SELECT id FROM posts WHERE source=? AND external_id=?", post_key).fetchone()[
        0
    ]
    digest = sha256(encode([p.title, p.body]).encode()).hexdigest()
    tags = signals(p.title + " " + p.body)
    db.execute(
        """INSERT OR IGNORE INTO versions(post,digest,title,body,url,author,created,signals,priority)
         VALUES(?,?,?,?,?,?,?,?,?)""",
        (
            pid,
            digest,
            p.title,
            p.body,
            p.url,
            p.author,
            p.created.isoformat(),
            encode(tags),
            priority(tags),
        ),
    )
    vid = db.execute("SELECT id FROM versions WHERE post=? AND digest=?", (pid, digest)).fetchone()[
        0
    ]
    previous = db.execute(
        "SELECT version FROM candidates WHERE topic=? AND post=?", (topic, pid)
    ).fetchone()
    db.execute(
        """INSERT INTO candidates VALUES(?,?,?)
        ON CONFLICT(topic,post) DO UPDATE SET version=excluded.version""",
        (topic, pid, vid),
    )
    return pid, vid, previous[0] if previous else None


def collect(db, topic, client, now=None):
    now = now or datetime.now(UTC)
    options = topic.collection
    since = now - timedelta(days=options.lookback_days)
    queries = []
    matches = []
    for source, subscription in topic.sources.items():
        if not subscription.enabled:
            continue
        blocked = False
        for query in dict.fromkeys(subscription.nodes or subscription.queries):
            result = (
                Result("skipped_limit")
                if blocked
                else search(
                    client, source, query, since, now, options.max_per_query, subscription.queries
                )
            )
            blocked = blocked or result.status in {"rate_limited", "partial_rate_limited"}
            queries.append(
                dict(
                    source=source,
                    query=query,
                    status=result.status,
                    count=len(result.posts),
                    skipped=result.skipped,
                )
            )
            matches.extend((len(queries), post) for post in result.posts)

    statuses = {q["status"] for q in queries}
    if statuses <= {"ok", "empty"}:
        status = "ok" if matches else "empty"
    elif statuses & {"ok", "empty", "truncated", "partial", "partial_rate_limited"}:
        status = "partial"
    else:
        status = "failed"
    with db:
        run = db.execute("INSERT INTO runs(topic,summary) VALUES(?,'{}')", (topic.id,)).lastrowid
        seen = {}
        new = updated = 0
        for index, p in matches:
            key = (p.source, p.external_id)
            if key not in seen:
                _, vid, previous = store_post(db, topic.id, p)
                seen[key] = vid
                new += previous is None
                updated += previous is not None and previous != vid
            db.execute("INSERT OR IGNORE INTO hits VALUES(?,?,?)", (run, index, seen[key]))
        summary = dict(
            run=run,
            topic=topic.id,
            status=status,
            since=since.isoformat(),
            until=now.isoformat(),
            queries=queries,
            hits=len(matches),
            unique=len(seen),
            new=new,
            updated=updated,
        )
        db.execute("UPDATE runs SET summary=? WHERE id=?", (encode(summary), run))
    return summary
