"""User feedback is append-only and separate from immutable AI snapshots."""

from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.execute("""CREATE TABLE feedback(
        id INTEGER PRIMARY KEY, opportunity INTEGER NOT NULL REFERENCES opportunities,
        status TEXT NOT NULL, reason TEXT NOT NULL, created TEXT NOT NULL)""")
    op.execute("CREATE INDEX feedback_by_opportunity ON feedback(opportunity,id)")
