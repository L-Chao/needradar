"""CLI for public discussion research."""

import json
import sqlite3
import sys
from functools import wraps
from pathlib import Path
from typing import Annotated, Literal

import httpx
import typer
import yaml
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from . import batches, collection, reports
from .storage import database, get_topic, home, save_topic
from .topics import Topic

app = typer.Typer(no_args_is_help=True, help="NeedRadar · 拾需", pretty_exceptions_enable=False)


def command(fn):
    @wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValidationError as exc:
            typer.echo(
                json.dumps(
                    exc.errors(include_input=False, include_url=False, include_context=False),
                    ensure_ascii=False,
                ),
                err=True,
            )
        except (ValueError, OSError, sqlite3.Error, yaml.YAMLError, SQLAlchemyError) as exc:
            typer.echo(str(exc), err=True)
        raise typer.Exit(1)

    return app.command()(run)


def output(data):
    typer.echo(json.dumps(data, ensure_ascii=False, indent=2))


@command
def init():
    """初始化数据库和预置主题。"""
    with database():
        typer.echo(home())


@command
def topics():
    """列出主题及其状态。"""
    with database() as db:
        output([json.loads(r[0]) for r in db.execute("SELECT config FROM topics ORDER BY id")])


@command
def topic_import(file: Path, replace: bool = False):
    """导入 YAML。已有主题需显式 --replace。"""
    topic = Topic.load(file)
    with database() as db:
        save_topic(db, topic, replace)
        typer.echo(topic.id)


@command
def topic_export(topic: str = "ai-coding"):
    """导出主题 YAML 至标准输出。"""
    with database() as db:
        typer.echo(get_topic(db, topic, active=False).dump(), nl=False)


@command
def collect(topic: str = "ai-coding"):
    """按主题采集，展示每条查询的状态。"""
    with (
        database() as db,
        httpx.Client(timeout=15, headers={"User-Agent": "NeedRadar/0.1"}) as client,
    ):
        summary = collection.collect(db, get_topic(db, topic), client)
        if summary["status"] == "failed":
            last = db.execute("SELECT max(day) FROM reports WHERE topic=?", (topic,)).fetchone()
            output(dict(summary, last_report=last[0]))
            raise typer.Exit(2)
        output(summary)


@command
def prepare(
    topic: str = "ai-coding",
    limit: Annotated[int, typer.Option(min=1, max=100)] = 12,
    format: Literal["json"] = "json",
    force: bool = False,
):
    """生成冻结分析材料。--force 显式重分析。"""
    with database() as db:
        output(batches.prepare(db, get_topic(db, topic), limit, force))


@command
def import_analysis(
    id: Annotated[str, typer.Option()], stdin: bool = False, file: Path | None = None
):
    """从标准输入或文件校验并导入 JSON。"""
    if stdin == (file is not None):
        raise ValueError("请选择 --stdin 或 --file PATH")
    raw = sys.stdin.read() if stdin else file.read_text(encoding="utf8")
    with database() as db:
        data = batches.submit(db, id, raw)
    output(reports.write(data))


@command
def report(topic: str = "ai-coding", id: str | None = None):
    """从数据库导出最新或指定批次的 Markdown、JSON。"""
    with database() as db:
        data = batches.snapshot(db, topic, id)
    output(reports.write(data))
