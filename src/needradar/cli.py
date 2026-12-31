"""CLI for public discussion research."""

import json
import os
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

from . import batches, collection, library, reports, tracking
from .library import Grade, Status
from .storage import database, get_topic, home, save_topic
from .topics import Topic
from .topics import templates as catalog

app = typer.Typer(no_args_is_help=True, help="NeedRadar · 拾需", pretty_exceptions_enable=False)
track_app = typer.Typer(no_args_is_help=True, help="跨日报追踪与人工确认关联。")
app.add_typer(track_app, name="track")


def main():
    # Windows defaults to a local code page when a pipe or file is attached.
    if sys.platform == "win32":
        for stream in (sys.stdin, sys.stdout, sys.stderr):
            if stream is not None and not stream.isatty() and hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf8")
    app()


def guarded(fn):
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

    return run


def command(fn):
    return app.command()(guarded(fn))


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
        httpx.Client(timeout=15, headers={"User-Agent": "NeedRadar/0.3"}) as client,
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
    from_batch: str | None = None,
):
    """生成冻结分析材料。--force 显式重分析。"""
    with database() as db:
        if from_batch:
            if force:
                raise ValueError("--from-batch 与 --force 不能同时使用")
            output(batches.replay(db, from_batch))
        else:
            output(batches.prepare(db, get_topic(db, topic), limit, force))


@command
def import_analysis(
    id: Annotated[str, typer.Option()], stdin: bool = False, file: Path | None = None
):
    """从标准输入或文件校验并导入 JSON。"""
    if stdin == (file is not None):
        raise ValueError("请选择 --stdin 或 --file PATH")
    raw = sys.stdin.read() if stdin else file.read_text(encoding="utf-8-sig")
    with database() as db:
        data = batches.submit(db, id, raw)
    output(reports.write(data))


@command
def report(topic: str = "ai-coding", id: str | None = None):
    """从数据库导出最新或指定批次的 Markdown、JSON。"""
    with database() as db:
        data = batches.snapshot(db, topic, id)
    output(reports.write(data))


@command
def templates():
    """查看六个内置研究主题。"""
    output([dict(id=t.id, name=t.name, description=t.description) for t in catalog().values()])


@command
def subscribe(template: str, v2ex: bool = False):
    """启用模板或为现有订阅增开 V2EX，不覆盖自定义查询。"""
    available = catalog()
    if template not in available:
        raise ValueError("未知模板，请查看 templates")
    with database() as db:
        exists = db.execute("SELECT 1 FROM topics WHERE id=?", (template,)).fetchone()
        topic = get_topic(db, template, active=False) if exists else available[template]
        if topic.archived:
            raise ValueError("主题已归档，请用 topic-import 显式恢复")
        topic.enabled = True
        if v2ex:
            topic.sources.setdefault("v2ex", available[template].sources["v2ex"]).enabled = True
        save_topic(db, topic, replace=bool(exists))
        output(topic.model_dump())


@command
def doctor(online: bool = False):
    """默认只检查本地环境，--online 探测公开来源。"""
    root = Path.cwd()
    checks = {
        "python": sys.version.split()[0],
        "data": str(home()),
        "codex_skill": (root / ".agents/skills/needradar/SKILL.md").is_file(),
        "claude_skill": (root / ".claude/skills/needradar/SKILL.md").is_file(),
        "v2ex_token": bool(os.getenv("V2EX_TOKEN", "").strip()),
    }
    with database() as db:
        checks["database"] = db.execute("PRAGMA quick_check").fetchone()[0]
        checks["writable"] = os.access(home(), os.W_OK)
        checks["topics"] = [
            get_topic(db, r[0], active=False).id for r in db.execute("SELECT id FROM topics")
        ]
    if online:
        from datetime import UTC, datetime, timedelta

        from .collectors import search

        now = datetime.now(UTC)
        with httpx.Client(timeout=10) as client:
            checks["online"] = {
                name: search(
                    client,
                    name,
                    sub.nodes[0] if sub.nodes else sub.queries[0],
                    now - timedelta(days=7),
                    now,
                    1,
                    sub.queries,
                ).status
                for name, sub in catalog()["ai-coding"].sources.items()
                if name != "v2ex" or checks["v2ex_token"]
            }
    suggestions = []
    if not checks["codex_skill"] or not checks["claude_skill"]:
        suggestions.append(
            "在仓库根目录运行；若宿主无法发现 Skill，请直接读取 .agents/skills/needradar/SKILL.md"
        )
    if not checks["writable"] or checks["database"] != "ok":
        suggestions.append("检查数据目录权限与数据库完整性，可通过 NEEDRADAR_HOME 指定可写目录")
    if not checks["v2ex_token"]:
        suggestions.append(
            "V2EX 可选。仅需该来源时在本机设置 V2EX_TOKEN 并用 subscribe 增开 --v2ex"
        )
    if any(v not in ("ok", "empty", "truncated") for v in checks.get("online", {}).values()):
        suggestions.append("检查网络、来源状态或令牌。出现限流请稍后重试")
    output(dict(checks, suggestions=suggestions))


Days = Annotated[int, typer.Option(min=1, max=3650)]


@command
def history(days: Days = 7, topic: str | None = None):
    """按本地日期列出日报修订和批次 ID。"""
    with database() as db:
        output(list(library.history(db, topic, days)))


@command
def opportunities(
    grade: Grade | None = None,
    topic: str | None = None,
    status: Status | None = None,
    min_score: Annotated[int, typer.Option(min=0, max=100)] = 0,
    days: Days = 3650,
):
    """查看每个机会最近一次分析和个人状态。"""
    with database() as db:
        output(list(library.opportunities(db, topic, days, grade, status, min_score=min_score)))


@command
def search(keyword: str, topic: str | None = None, days: Days = 3650):
    """检索历史卡片并返回最近匹配版本。"""
    with database() as db:
        output(list(library.opportunities(db, topic, days, keyword=keyword)))


@command
def feedback(id: int, status: Annotated[Status, typer.Option()], reason: str = ""):
    """按用户明确选择保存状态，理由只保留在本机。"""
    with database() as db:
        output(library.feedback(db, id, status, reason))


@command
def stats(days: Days = 14, topic: str | None = None):
    """汇总推荐、同证据重复率和反馈状态。"""
    with database() as db:
        output(library.stats(db, topic, days))


@command
def inspect(
    topic: str | None = None,
    run: Annotated[int | None, typer.Option(min=1)] = None,
    limit: Annotated[int, typer.Option(min=1, max=100)] = 12,
):
    """解释待处理候选或指定采集运行的排名及配额，不创建批次。"""
    from .screening import inspect_candidates

    with database() as db:
        if run is not None and topic is None:
            row = db.execute("SELECT topic FROM runs WHERE id=?", (run,)).fetchone()
            if not row:
                raise ValueError("未知采集运行")
            topic = row[0]
        config = get_topic(db, topic or "ai-coding", active=run is None)
        output(inspect_candidates(db, config, run, limit))


RunId = Annotated[int | None, typer.Option(min=1)]


@command
def evaluate(
    labels: Path | None = None,
    template: str | None = None,
    compare_run: RunId = None,
    candidate_template: RunId = None,
    candidate_labels: Path | None = None,
):
    """回放合成样例，对比采集运行的预筛规则，或导出和核对人工标注。"""
    from . import evaluation, screening

    modes = [labels, template, compare_run, candidate_template, candidate_labels]
    if sum(x is not None for x in modes) > 1:
        raise ValueError("一次只能选择一种评估或导出方式")
    if all(x is None for x in modes):
        output(evaluation.regression())
        return
    with database() as db:
        if compare_run is not None:
            output(screening.compare_run(db, compare_run))
        elif candidate_template is not None:
            output(screening.candidate_template(db, candidate_template))
        elif candidate_labels is not None:
            output(screening.candidate_labels(db, candidate_labels))
        elif template is not None:
            output([evaluation.template(db, template)])
        else:
            output(evaluation.evaluate(db, labels))


def track_command(fn):
    return track_app.command(name=fn.__name__.removeprefix("track_"))(guarded(fn))


@track_command
def track_suggest(topic: str = "ai-coding"):
    """按相似度列出待确认的机会配对，不修改关联。"""
    from .similarity import suggest

    with database() as db:
        get_topic(db, topic, active=False)
        output(suggest(db, topic))


@track_command
def track_create(ids: list[int], name: Annotated[str, typer.Option()]):
    """用同主题机会编号创建追踪组。"""
    with database() as db:
        output(tracking.create(db, ids, name))


@track_command
def track_list(topic: str | None = None, archived: bool = False):
    """列出活跃组，或用 --archived 查看归档组。"""
    with database() as db:
        output(tracking.list_tracks(db, topic, archived))


@track_command
def track_show(track: int):
    """查看组内机会、去重证据和近两周变化。"""
    with database() as db:
        output(tracking.show(db, track))


@track_command
def track_add(track: int, opportunity: int):
    """确认将一个机会加入追踪组。"""
    with database() as db:
        output(tracking.add(db, track, opportunity))


@track_command
def track_remove(track: int, opportunity: int):
    """撤销成员关联，保留机会及反馈。"""
    with database() as db:
        output(tracking.remove(db, track, opportunity))


@track_command
def track_reject(left: int, right: int):
    """拒绝两个机会的配对建议。"""
    with database() as db:
        output(tracking.reject(db, left, right))


@track_command
def track_rename(track: int, name: Annotated[str, typer.Option()]):
    """修改组名。"""
    with database() as db:
        output(tracking.rename(db, track, name))


@track_command
def track_archive(track: int):
    """归档指定的追踪组。"""
    with database() as db:
        output(tracking.archive(db, track))


@track_command
def track_restore(track: int):
    """恢复归档的追踪组。"""
    with database() as db:
        output(tracking.restore(db, track))
