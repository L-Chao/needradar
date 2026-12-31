"""User-confirmed groups and append-only decisions."""

from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    op.execute("""CREATE TABLE tracks(id INTEGER PRIMARY KEY, topic TEXT NOT NULL REFERENCES topics,
        name TEXT NOT NULL, archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)),
        created TEXT NOT NULL)""")
    op.execute("""CREATE TABLE track_members(track INTEGER NOT NULL REFERENCES tracks,
        opportunity INTEGER NOT NULL REFERENCES opportunities, active INTEGER NOT NULL DEFAULT 1
        CHECK(active IN (0,1,2)), PRIMARY KEY(track,opportunity))""")
    op.execute(
        "CREATE UNIQUE INDEX one_active_track_per_opportunity ON track_members(opportunity) WHERE active=1"
    )
    op.execute("""CREATE TABLE track_events(id INTEGER PRIMARY KEY, track INTEGER REFERENCES tracks,
        action TEXT NOT NULL, opportunity INTEGER REFERENCES opportunities,
        other_opportunity INTEGER REFERENCES opportunities, detail TEXT NOT NULL, created TEXT NOT NULL)""")
    op.execute("CREATE INDEX track_events_pair ON track_events(opportunity,other_opportunity,id)")
    # First inclusion in a digest survives replay, removal and re-adding a member.
    op.execute("""CREATE TABLE track_reported(
        track INTEGER NOT NULL REFERENCES tracks,
        version INTEGER NOT NULL REFERENCES versions,
        batch TEXT NOT NULL REFERENCES batches,
        PRIMARY KEY(track,version))""")
    op.execute("CREATE INDEX evidence_by_batch ON evidence(batch,opportunity)")

    op.execute(
        "CREATE TRIGGER track_events_no_update BEFORE UPDATE ON track_events BEGIN SELECT RAISE(ABORT,'track events are append-only'); END"
    )
    op.execute(
        "CREATE TRIGGER track_events_no_delete BEFORE DELETE ON track_events BEGIN SELECT RAISE(ABORT,'track events are append-only'); END"
    )
