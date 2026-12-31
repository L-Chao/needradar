import json
from pathlib import Path

import pytest
from test_flow import run
from typer.testing import CliRunner

from needradar.analysis import Opportunity, grade, validate
from needradar.batches import prepare, replay, submit
from needradar.cli import app
from needradar.library import feedback, opportunities, stats
from needradar.processing import excerpts, priority, select, signals
from needradar.reports import markdown
from needradar.storage import encode


def test_segment_provenance(card):
    body = "Background" + "a" * 2000 + " I paid for this tool. " + "b" * 1500 + "每次手动"
    parts = excerpts(body)
    assert len(parts) > 1 and sum(len(p["text"]) for p in parts) <= 1200
    assert all(body[p["start"] :].startswith(p["text"]) for p in parts)
    packet = dict(
        version="host-v2",
        topic={"analysis": {"max_opportunities": 1}},
        materials=[dict(ref=1, title="Title", excerpts=parts)],
    )
    card["payment"].update(type="paid", target="software", refs=[1])
    e = card["evidence"][0]
    e.update(quote="I paid for this tool.", signals=["purchase"])
    validate(encode(dict(opportunities=[card])), packet)
    e["quote"] = parts[0]["text"][-10:] + parts[1]["text"][:110]
    with pytest.raises(ValueError, match="quote"):
        validate(encode(dict(opportunities=[card])), packet)


def test_rules_selection():
    assert not signals("not willing to pay. 已经没有预算")
    assert "purchase" not in signals("I paid for my subscription")
    assert priority(signals("I built a script")) > priority(signals("manually"))
    rows = [
        dict(
            id=i,
            title="I built a tool" if i < 14 else "time",
            body="",
            created=str(i),
            url=f"https://github.com/owner/{i // 14}/issues/{i}",
            source="github" if i < 20 else "hackernews",
        )
        for i in range(24)
    ]
    result = select(rows, 12)
    assert len(result) == 12 and sum(r["source"] == "hackernews" for r in result) >= 2
    assert sum(r["id"] < 14 for r in result) <= 6
    assert len(select(rows[:13], 12)) == 12
    assert len(select([], 12)) == 0


def test_grades(card):
    assert grade(Opportunity.model_validate(card)) == "A"
    card["evidence"][0]["signals"] = ["seeking"]
    assert grade(Opportunity.model_validate(card)) == "B"
    card["solo"] = False
    assert grade(Opportunity.model_validate(card)) == "C"


def test_feedback_replay_snapshot(db, topic, issue, now, card):
    run(db, topic, now, issue)
    packet = prepare(db, topic)
    raw = encode(dict(opportunities=[card]))
    r = submit(db, packet["id"], raw)
    oid = r["recommended"][0]
    with pytest.raises(ValueError):
        feedback(db, oid, "validated", "")
    feedback(db, oid, "saved", "private")
    feedback(db, oid, "validating", "private")
    run(db, topic, now, dict(issue, body="edited"))
    again = replay(db, packet["id"])
    assert again["id"] != packet["id"] and again["materials"] == packet["materials"]
    r2 = submit(db, again["id"], raw)
    assert r2["recommended"] == [oid] and r2["revision"] == 2
    assert "private" not in markdown(r2) and "private" not in encode(r2)
    assert list(opportunities(db, status="validating", grade="A"))[0]["id"] == oid
    assert stats(db, topic.id, 14)["repeat_rate"] == 0.5
    assert prepare(db, topic)["materials"][0]["excerpts"][0]["text"] == "edited"


def test_legacy_frozen_import(db, topic, issue, now, card):
    from hashlib import sha256

    run(db, topic, now, issue)
    packet = prepare(db, topic)
    packet["version"] = "host-v1"
    m = packet["materials"][0]
    m["body"] = m.pop("excerpts")[0]["text"]
    legacy_key = sha256(encode(["host-v1", packet["topic"]]).encode()).hexdigest()
    with db:
        db.execute("UPDATE batches SET packet=?, config_key=?", (encode(packet), legacy_key))
    assert prepare(db, topic) == packet
    for k in ("solo", "mvp", "channel", "alternative_gap", "business", "stop_if"):
        del card[k]
    r = submit(db, packet["id"], encode(dict(opportunities=[card])))
    assert "grade" not in r["opportunities"][0]
    assert "700" in markdown(r)
    assert list(opportunities(db))[0]["id"] == 1


def test_cli_v2(db, topic, now, issue, card, monkeypatch):
    runner = CliRunner()

    def invoke(*args):
        result = runner.invoke(app, list(args))
        assert result.exit_code == 0, result.output
        return json.loads(result.stdout)

    assert len(invoke("templates")) == 6
    assert len(invoke("topics")) == 1
    monkeypatch.setenv("V2EX_TOKEN", "hidden")
    assert "hidden" not in encode(invoke("doctor"))
    assert invoke("subscribe", "developer-tools", "--v2ex")["sources"]["v2ex"]["enabled"]
    assert len(invoke("topics")) == 2
    run(db, topic, now, issue)
    batch = prepare(db, topic)
    r = submit(db, batch["id"], encode(dict(opportunities=[card])))
    assert invoke("history", "--days", "7")[0]["batch"] == batch["id"]
    oid = r["recommended"][0]
    assert invoke("feedback", str(oid), "--status", "saved")["id"] == oid
    assert invoke("opportunities", "--grade", "A")[0]["status"] == "saved"
    assert invoke("search", "TITLE")[0]["id"] == oid
    assert invoke("stats")["latest_feedback"] == {"saved": 1}
    assert invoke("prepare", "--from-batch", batch["id"])["replay_of"] == batch["id"]


def test_skill_discovery():
    src = Path(".agents/skills/needradar/SKILL.md")
    target = Path(".claude/skills/needradar/SKILL.md")
    assert not target.parent.is_symlink() and not target.is_symlink()
    assert src.read_text(encoding="utf8") == target.read_text(encoding="utf8")
    import yaml

    header = yaml.safe_load(src.read_text(encoding="utf8").split("---")[1])
    assert header["name"] == "needradar" and 0 < len(header["description"]) <= 1024


def test_evaluation_no_payment_and_missed(db, topic, now, issue, card, tmp_path):
    from needradar.evaluation import evaluate, regression, template

    assert regression()["cases"] >= 50 and not regression()["errors"]["current"]
    run(db, topic, now, issue)
    batch = prepare(db, topic)
    submit(db, batch["id"], encode(dict(opportunities=[card])))
    review = template(db, batch["id"])
    assert review["materials"] == batch["materials"]
    review.update(
        first_parse=True, model="fixture", relevant=[True], payment_by_ref={"1": "budget"}
    )
    path = tmp_path / "review.json"
    path.write_text(encode([review]))
    result = evaluate(db, path)
    assert result["payment_precision"]["rate"] is None
    assert result["payment_recall"]["rate"] == 0
    assert result["errors"][0]["error"] == "missed"
    review.update(payment_by_ref={})
    path.write_text(encode([review]))
    with pytest.raises(ValueError):
        evaluate(db, path)


def test_c_archive_and_recommendation_limit(db, topic, now, issue, card):
    from copy import deepcopy

    for i in range(5):
        run(db, topic, now, dict(issue, id=100 + i))
    packet = prepare(db, topic)
    result = []
    for ref in range(1, 6):
        item = deepcopy(card)
        item["title"] = f"item {ref}"
        item["evidence"][0]["ref"] = ref
        item["solo"] = ref != 1
        result.append(item)
    report = submit(db, packet["id"], encode(dict(opportunities=result)))
    assert len(report["recommended"]) == 3
    assert len(report["opportunities"]) == 5
    assert "item 1" not in markdown(report)
    assert len(list(opportunities(db, grade="C"))) == 1


@pytest.mark.parametrize("status", ["ignored", "rejected"])
def test_feedback_filters_future_recommendations_without_rewriting_history(
    db, topic, now, issue, card, status
):
    from needradar.batches import snapshot

    run(db, topic, now, issue)
    batch = prepare(db, topic)
    raw = encode(dict(opportunities=[card]))
    original = submit(db, batch["id"], raw)
    oid = original["recommended"][0]
    feedback(db, oid, status, "private review")
    new = submit(db, replay(db, batch["id"])["id"], raw)
    assert not new["recommended"]
    assert new["opportunities"][0]["id"] == oid
    assert "private review" not in encode(new)
    assert snapshot(db, batch=batch["id"]) == original
    assert list(opportunities(db, keyword="alternative_gap")) == []
    assert list(opportunities(db, keyword="WROTE A SCRIPT"))[0]["status"] == status
    feedback(db, oid, "investigate", "")
    assert submit(db, replay(db, batch["id"])["id"], raw)["recommended"] == [oid]


def test_review_checks_frozen_content_and_source(db, topic, now, issue, card, tmp_path):
    from needradar.evaluation import evaluate, template

    run(db, topic, now, issue)
    batch = prepare(db, topic)
    report = submit(db, batch["id"], encode(dict(opportunities=[card])))
    review = template(db, batch["id"])
    review.update(first_parse=True, model="fixture", relevant=[True], payment_by_ref={"1": "none"})
    file = tmp_path / "review.json"
    file.write_text(encode([review]))
    assert evaluate(db, file)["reference_range"]["rate"] == 1
    report["opportunities"][0]["evidence"][0]["url"] = "https://example.invalid"
    with db:
        db.execute("UPDATE reports SET snapshot=? WHERE batch=?", (encode(report), batch["id"]))
    evaluation = evaluate(db, file)
    assert evaluation["reference_range"]["rate"] == 0
    assert evaluation["errors"][0]["error"] == "invalid_reference"
    review["materials"][0]["title"] = "Edited"
    file.write_text(encode([review]))
    with pytest.raises(ValueError, match="冻结批次"):
        evaluate(db, file)
