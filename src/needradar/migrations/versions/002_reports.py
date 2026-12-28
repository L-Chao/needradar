"""Archive validated evidence and per-day report revisions."""

from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("""CREATE TABLE reports(batch TEXT PRIMARY KEY REFERENCES batches,
        topic TEXT NOT NULL REFERENCES topics, day TEXT NOT NULL, revision INTEGER NOT NULL,
        snapshot TEXT NOT NULL, UNIQUE(topic,day,revision))""")
    op.execute("""CREATE TABLE opportunities(id INTEGER PRIMARY KEY,topic TEXT REFERENCES topics,
        evidence_key TEXT NOT NULL, UNIQUE(topic,evidence_key))""")
    op.execute("""CREATE TABLE evidence(opportunity INTEGER REFERENCES opportunities,
        batch TEXT, ref INTEGER, claim TEXT NOT NULL, signals TEXT NOT NULL, payment TEXT,
        PRIMARY KEY(opportunity,batch,ref), FOREIGN KEY(batch,ref) REFERENCES items(batch,ref))""")
