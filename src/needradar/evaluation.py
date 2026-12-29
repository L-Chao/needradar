"""Deterministic rule regression and optional human-reviewed batch evaluation."""

import json
import re
from pathlib import Path
from typing import Literal

from .batches import snapshot
from .processing import signals
from .topics import Model

# Frozen v0.1 patterns. They only serve as a baseline for the offline fixtures.
BASELINE = {
    "workaround": r"workaround|wrote (?:a |my own )?script|manually|hacky|手动|自制|绕过",
    "quantified_impact": r"\d+\s*(?:hours?|mins?|minutes?|seconds?|%|tokens?|小时|分钟|次)",
    "recurring": r"every (?:day|time|week)|keeps? |repeated|frequently|反复|每天|每次",
    "seeking": r"looking for|alternative|how (?:do|can) (?:i|you)|替代|求推荐",
    "switching": r"switched to|migrated to|换成|迁移到",
    "budget": r"budget|would pay|willing to pay|愿意付|预算",
    "purchase": r"\bpaid\b|bought|purchased|付费|花了",
}


def ratio(n, d):
    return dict(numerator=n, denominator=d, rate=n / d if d else None)


def regression():
    lines = Path(__file__).with_name("regression.jsonl").read_text(encoding="utf8").splitlines()
    errors = {"baseline": [], "current": []}
    for i, line in enumerate(lines, 1):
        row = json.loads(line)
        text = row["text"]
        expected = [row["signal"]] if row["signal"] else []
        old = [k for k, pattern in BASELINE.items() if re.search(pattern, text, re.I)]
        for name, actual in [("baseline", old), ("current", signals(text))]:
            if actual != expected:
                errors[name].append(dict(line=i, expected=expected, actual=actual))
    return dict(
        dataset="synthetic-single-signal",
        cases=len(lines),
        errors=errors,
        exact_match={k: ratio(len(lines) - len(v), len(lines)) for k, v in errors.items()},
    )


class Review(Model):
    batch: str
    model: str
    materials: list[dict] = []
    first_parse: bool
    relevant: list[bool]
    payment_by_ref: dict[str, Literal["none", "interest", "request", "budget", "paid"]]


def template(db, batch):
    r = snapshot(db, batch=batch)
    packet = json.loads(db.execute("SELECT packet FROM batches WHERE id=?", (batch,)).fetchone()[0])
    return dict(
        batch=batch,
        materials=packet["materials"],
        model="",
        first_parse=None,
        relevant=[None] * len(r["opportunities"]),
        payment_by_ref={str(i): None for i in range(1, r["analyzed"] + 1)},
    )


def evaluate(db, file):
    cases = json.loads(file.read_text(encoding="utf8"))
    if not isinstance(cases, list) or not cases:
        raise ValueError("需要非空的复核 JSON 数组")
    total = good = correct = predicted = actual = parsed = valid = references = 0
    versions = set()
    seen = set()
    errors = []
    for case in cases:
        review = Review.model_validate(case)
        if not review.model.strip() or review.batch in seen:
            raise ValueError("请填写宿主模型且避免重复批次")
        seen.add(review.batch)
        report = snapshot(db, batch=review.batch)
        if review.materials and review.materials != template(db, review.batch)["materials"]:
            raise ValueError("复核材料与冻结批次不符，请重新导出复核表")
        versions.add((review.model, report["version"]))
        cards = report["opportunities"]
        refs = {str(i) for i in range(1, report["analyzed"] + 1)}
        if len(cards) != len(review.relevant) or set(review.payment_by_ref) != refs:
            raise ValueError("需按报告 JSON 顺序复核所有卡片和全部材料")
        parsed += review.first_parse
        good += sum(review.relevant)
        total += len(cards)
        truth = {(ref, kind) for ref, kind in review.payment_by_ref.items() if kind != "none"}
        guesses = set()
        urls = dict(
            db.execute(
                "SELECT i.ref, v.url FROM items i JOIN versions v ON v.id=i.version WHERE i.batch=?",
                (review.batch,),
            )
        )
        for i, c in enumerate(cards):
            if not review.relevant[i]:
                errors.append(dict(batch=review.batch, card=i + 1, error="irrelevant"))
            for e in c["evidence"]:
                references += 1
                if str(e["ref"]) in refs and urls.get(e["ref"]) == e["url"]:
                    valid += 1
                else:
                    errors.append(dict(batch=review.batch, ref=e["ref"], error="invalid_reference"))
            guesses.update((str(ref), c["payment"]["type"]) for ref in c["payment"]["refs"])
        correct += len(truth & guesses)
        actual += len(truth)
        predicted += len(guesses)
        for ref, kind in sorted(guesses ^ truth):
            errors.append(
                dict(
                    batch=review.batch,
                    ref=ref,
                    kind=kind,
                    error="missed" if (ref, kind) in truth else "false_positive",
                )
            )
    return dict(
        models=sorted(versions),
        batches=len(seen),
        relevance=ratio(good, total),
        payment_precision=ratio(correct, predicted),
        payment_recall=ratio(correct, actual),
        first_parse=ratio(parsed, len(seen)),
        reference_range=ratio(valid, references),
        errors=errors,
    )
