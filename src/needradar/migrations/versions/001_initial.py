"""Local topics, collection history and immutable analysis batches."""

from alembic import op

revision = "001"
down_revision = None


def upgrade():
    for statement in (
        """CREATE TABLE topics(id TEXT PRIMARY KEY, config TEXT NOT NULL)""",
        """CREATE TABLE posts(id INTEGER PRIMARY KEY, source TEXT NOT NULL,
            external_id TEXT NOT NULL, UNIQUE(source,external_id))""",
        """CREATE TABLE versions(id INTEGER PRIMARY KEY, post INTEGER NOT NULL REFERENCES posts,
            digest TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, url TEXT NOT NULL,
            author TEXT, created TEXT NOT NULL, signals TEXT NOT NULL, priority INTEGER NOT NULL,
            UNIQUE(post,digest))""",
        """CREATE TABLE runs(id INTEGER PRIMARY KEY, topic TEXT NOT NULL REFERENCES topics,
            summary TEXT NOT NULL)""",
        """CREATE TABLE hits(run INTEGER REFERENCES runs, query_no INTEGER,
            version INTEGER REFERENCES versions, PRIMARY KEY(run,query_no,version))""",
        """CREATE TABLE candidates(topic TEXT REFERENCES topics, post INTEGER REFERENCES posts,
            version INTEGER REFERENCES versions, PRIMARY KEY(topic,post))""",
        """CREATE TABLE batches(id TEXT PRIMARY KEY, topic TEXT NOT NULL REFERENCES topics,
            config_key TEXT NOT NULL, packet TEXT NOT NULL, summary TEXT NOT NULL, result TEXT)""",
        """CREATE TABLE items(batch TEXT REFERENCES batches, ref INTEGER,
            version INTEGER NOT NULL REFERENCES versions, PRIMARY KEY(batch,ref),
            UNIQUE(batch,version))""",
        "CREATE INDEX by_version ON items(version)",
    ):
        op.execute(statement)
