import json
import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, create_engine

from .topics import Topic


def home():
    return Path(os.environ.get("NEEDRADAR_HOME", "~/.needradar")).expanduser().resolve()


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def migrate(path, revision="head"):
    engine = create_engine(URL.create("sqlite", database=str(path)))
    config = Config()
    config.set_main_option(
        "script_location", str(Path(__file__).with_name("migrations")).replace("%", "%%")
    )
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            config.attributes["connection"] = conn
            command.upgrade(config, revision)
    finally:
        engine.dispose()


@contextmanager
def database():
    home().mkdir(mode=0o700, parents=True, exist_ok=True)
    path = home() / "needradar.db"
    migrate(path)
    with closing(sqlite3.connect(path, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA journal_mode=WAL")
        if not db.execute("SELECT 1 FROM topics WHERE id='ai-coding'").fetchone():
            topic = Topic.load(Path(__file__).with_name("ai-coding.yaml"))
            with db:
                db.execute(
                    "INSERT OR IGNORE INTO topics VALUES (?,?)", (topic.id, topic.model_dump_json())
                )
        yield db


def get_topic(db, key, *, active=True):
    row = db.execute("SELECT config FROM topics WHERE id=?", (key,)).fetchone()
    if not row:
        raise ValueError(f"未知主题 {key}")
    topic = Topic.model_validate_json(row[0])
    if active and not topic.enabled:
        raise ValueError(f"主题已停用 {key}")
    return topic


def save_topic(db, topic, replace=False):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not replace and db.execute("SELECT 1 FROM topics WHERE id=?", (topic.id,)).fetchone():
            raise ValueError(f"{topic.id} 已存在，先运行 topic-export 比对，确认后使用 --replace")
        db.execute(
            """INSERT INTO topics VALUES (?,?)
          ON CONFLICT(id) DO UPDATE SET config=excluded.config""",
            (topic.id, topic.model_dump_json()),
        )
