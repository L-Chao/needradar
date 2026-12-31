"""Reproducible, offline candidate inspection and human review."""

import json

from .batches import analysis_config, candidate_rows
from .evaluation import ratio
from .processing import BASELINE_RULES, BASELINE_VERSION, RULES, SCREENING_VERSION, rank
from .storage import encode


def _run_rows(db, run):
    if type(run) is not int or run < 1:
        raise ValueError("采集运行编号必须为正整数")
    info = db.execute("SELECT topic FROM runs WHERE id=?", (run,)).fetchone()
    if info is None:
        raise ValueError("未知采集运行")
    rows = db.execute(
        """SELECT DISTINCT v.*,p.source FROM hits h JOIN versions v ON v.id=h.version
        JOIN posts p ON p.id=v.post WHERE h.run=?""",
        (run,),
    ).fetchall()
    return info[0], rows


def _material(row, full=False):
    keys = ("id", "post", "source", "url", "created", "title")
    return {k: row[k] for k in (*keys, "body") if full or k != "body"}


def _result(rows, limit, baseline=False):
    result = []
    rules = BASELINE_RULES if baseline else RULES
    for e in rank(rows, limit, baseline):
        result.append(
            dict(
                material=_material(e["row"]),
                rank=e["rank"],
                score=e["score"],
                signals=[
                    dict(name=k, text=text, offset=pos, weight=rules[k]["weight"])
                    for k, pos, text in e["hits"]
                ],
                selected=e["selected"],
                reason=e["selection_reason"],
            )
        )
    return result


def inspect_candidates(db, topic, run=None, limit=12):
    if type(limit) is not int or limit < 1:
        raise ValueError("limit 必须为正整数")
    if run is None:
        _, key = analysis_config(topic)
        rows = candidate_rows(db, topic, key)
        limit = min(limit, topic.collection.max_candidates)
    else:
        run_topic, rows = _run_rows(db, run)
        if run_topic != topic.id:
            raise ValueError("采集运行不属于该主题")
    return dict(
        topic=topic.id,
        run=run,
        rule_version=SCREENING_VERSION,
        limit=limit,
        candidates=_result(rows, limit),
    )


def compare_run(db, run, limit=12):
    if type(limit) is not int or limit < 1:
        raise ValueError("limit 必须为正整数")
    topic, rows = _run_rows(db, run)
    old, current = _result(rows, limit, True), _result(rows, limit)
    old_by_id = {x["material"]["id"]: x for x in old}
    changes = []
    for item in current:
        prior = old_by_id[item["material"]["id"]]
        changes.append(
            dict(
                id=item["material"]["id"],
                old_rank=prior["rank"],
                new_rank=item["rank"],
                old_selected=prior["selected"],
                new_selected=item["selected"],
                old_reason=prior["reason"],
                new_reason=item["reason"],
            )
        )
    return dict(
        run=run,
        topic=topic,
        limit=limit,
        baseline_version=BASELINE_VERSION,
        rule_version=SCREENING_VERSION,
        baseline=old,
        current=current,
        entered=[x["id"] for x in changes if x["new_selected"] and not x["old_selected"]],
        dropped=[x["id"] for x in changes if x["old_selected"] and not x["new_selected"]],
        changes=changes,
    )


def candidate_template(db, run):
    _, rows = _run_rows(db, run)
    return dict(
        run=run,
        baseline_version=BASELINE_VERSION,
        rule_version=SCREENING_VERSION,
        materials=[
            dict(
                material=_material(row, full=True),
                relevant=None,
                action=None,
                payment_type=None,
                payment_object=None,
            )
            for row in sorted(rows, key=lambda r: r["id"])
        ],
    )


def candidate_labels(db, file):
    data = json.loads(file.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or set(data) != {
        "run",
        "baseline_version",
        "rule_version",
        "materials",
    }:
        raise ValueError("复核表字段不正确")
    if type(data["run"]) is not int:
        raise ValueError("采集运行编号必须为整数")
    expected = candidate_template(db, data["run"])
    if (data["baseline_version"], data["rule_version"]) != (BASELINE_VERSION, SCREENING_VERSION):
        raise ValueError("筛选规则版本不匹配")
    items = data["materials"]
    if not isinstance(items, list) or len(items) != len(expected["materials"]):
        raise ValueError("必须复核全部材料")
    labels = {}
    for item, original in zip(items, expected["materials"], strict=True):
        if (
            not isinstance(item, dict)
            or set(item) != set(original)
            or encode(item["material"]) != encode(original["material"])
        ):
            raise ValueError("复核材料与冻结运行不符")
        if type(item["relevant"]) is not bool:
            raise ValueError("relevant 必须为布尔值")
        if item["action"] not in ("none", "self_built", "workaround", "switching", "other"):
            raise ValueError("无效行动标签")
        if item["payment_type"] not in ("none", "interest", "request", "budget", "paid"):
            raise ValueError("无效付费类型")
        if item["payment_object"] not in ("unknown", "software", "service"):
            raise ValueError("无效付费对象")
        if (item["payment_type"] == "none") != (item["payment_object"] == "unknown"):
            raise ValueError("仅无付费线索时对象为 unknown，其余应为 software 或 service")
        labels[item["material"]["id"]] = item
    comparison = compare_run(db, data["run"])
    total_relevant = sum(x["relevant"] for x in items)
    metrics = {}
    for name in ("baseline", "current"):
        chosen = [labels[x["material"]["id"]] for x in comparison[name] if x["selected"]]
        found = sum(x["relevant"] for x in chosen)
        purchases = [
            labels[x["material"]["id"]]
            for x in comparison[name]
            if any(s["name"] == "purchase" for s in x["signals"])
        ]
        correct = sum(x["payment_type"] == "paid" for x in purchases)
        metrics[name] = dict(
            relevance=ratio(found, len(chosen)),
            missed_relevant=total_relevant - found,
            selected=len(chosen),
            selected_with_action=sum(x["action"] != "none" for x in chosen),
            purchase_signal_precision=ratio(correct, len(purchases)),
            purchase_signal_recall=ratio(correct, sum(x["payment_type"] == "paid" for x in items)),
        )
    return dict(
        run=data["run"],
        reviewed=len(items),
        relevant=total_relevant,
        baseline_version=BASELINE_VERSION,
        rule_version=SCREENING_VERSION,
        metrics=metrics,
    )
