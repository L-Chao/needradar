import json
import sqlite3

import pytest

from needradar.similarity import compare, suggest


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("开发者手动查看日志", "developer manual search log"),
        ("程序员手动调试错误", "developer manual debug error"),
        ("团队重复配置测试", "team repeat config test"),
        ("开发人员脚本同步数据", "developer script sync data"),
        ("工程师搜索会话日志", "developer search session log"),
        ("开发者排查上下文成本", "developer debug context cost"),
        ("团队手动测试代码", "team manual test code"),
        ("程序员脚本调试日志", "developer script debug log"),
        ("团队自动化测试代码", "team automation test code"),
        ("开发者重复搜索错误", "developer repeat search error"),
        ("开发者手动配置会话", "developer manual config session"),
        ("工程师查找代码错误", "developer search code error"),
        ("团队脚本同步日志", "team script sync log"),
        ("程序员调试缓慢测试", "developer debug slow test"),
        ("开发者排查费用日志", "developer debug cost log"),
    ],
)
def test_bilingual_positive_pairs(a, b):
    left = dict.fromkeys(("pain", "scenario", "audience", "workaround", "title"), a)
    right = dict.fromkeys(left, b)
    score, fields = compare(left, right)
    assert score >= 0.35
    assert fields


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Cursor 配置日志", "Cursor 搜索代码"),
        ("Claude 手动同步", "Claude 自动化测试"),
        ("GitHub 错误调试", "GitHub 团队费用"),
        ("Copilot 会话成本", "Copilot 脚本测试"),
        ("开发者日志", "developer search code"),
        ("手动测试", "manual debug log"),
        ("上下文错误", "context automation data"),
        ("团队代码", "team session cost"),
        ("脚本配置", "script slow search"),
        ("重复调试", "repeat sync data"),
        ("日志成本", "log automation test"),
        ("会话同步", "session config code"),
        ("数据搜索", "data debug error"),
        ("测试缓慢", "test manual script"),
        ("未知", "unknown"),
    ],
)
def test_bilingual_negative_pairs(a, b):
    left = dict.fromkeys(("pain", "scenario", "audience", "workaround", "title"), a)
    right = dict.fromkeys(left, b)
    assert compare(left, right)[0] < 0.35


@pytest.fixture
def db():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE reports(batch TEXT,topic TEXT,day TEXT,revision INTEGER,snapshot TEXT);
        CREATE TABLE opportunities(id INTEGER,topic TEXT,evidence_key TEXT);
        CREATE TABLE items(batch TEXT,ref INTEGER,version INTEGER);
        CREATE TABLE feedback(id INTEGER PRIMARY KEY,opportunity INTEGER,status TEXT,reason TEXT);
        CREATE TABLE track_members(track INTEGER,opportunity INTEGER,active INTEGER);
        CREATE TABLE track_events(id INTEGER PRIMARY KEY,opportunity INTEGER,other_opportunity INTEGER,action TEXT);
    """)
    yield db
    db.close()


def add(db, oid, *, topic="ai-coding", day="2026-01-01", legacy=False, text="开发者手动查看日志"):
    batch = f"b{oid}-{day}"
    card = dict.fromkeys(("title", "pain", "scenario", "audience", "workaround"), text)
    card.update(
        score=1,
        evidence=[
            dict(ref=1, source="hn", url=f"https://example.com/{oid}", created=day, claim="public")
        ],
    )
    if not legacy:
        card["id"] = oid
    report = dict(batch=batch, topic=topic, day=day, opportunities=[card])
    db.execute("INSERT INTO reports VALUES(?,?,?,?,?)", (batch, topic, day, 1, json.dumps(report)))
    db.execute("INSERT INTO opportunities VALUES(?,?,?)", (oid, topic, json.dumps([oid])))
    db.execute("INSERT INTO items VALUES(?,?,?)", (batch, 1, oid))


def test_suggestions_latest_legacy_filter_and_no_private_data(db):
    add(db, 1, legacy=True)
    add(db, 2, text="developer manual search log")
    add(db, 3, topic="other")
    add(db, 4)
    db.execute("INSERT INTO feedback VALUES(1,4,'ignored','private secret')")
    before = db.total_changes
    result = suggest(db, new_ids=[2])
    assert len(result) == 1
    assert (result[0]["left"]["id"], result[0]["right"]["id"]) == (2, 1)
    assert result[0]["right"]["evidence"][0]["url"] == "https://example.com/1"
    assert result[0]["fields"] and result[0]["keywords"]
    assert "private" not in json.dumps(result)
    assert db.total_changes == before
    assert suggest(db, new_ids=[]) == []


def test_rejection_confirmation_group_and_limits(db):
    for oid in range(1, 7):
        add(db, oid)
    db.execute("INSERT INTO track_events VALUES(1,1,2,'reject')")
    db.execute("INSERT INTO track_members VALUES(1,1,1)")
    db.execute("INSERT INTO track_members VALUES(1,3,1)")
    pairs = suggest(db, new_ids=[1])
    assert [p["right"]["id"] for p in pairs] == [4, 5, 6]
    db.execute("INSERT INTO track_events VALUES(2,1,2,'confirm')")
    assert suggest(db, new_ids=[1])[0]["right"]["id"] == 2
    assert len(suggest(db, new_ids=[1])) == 3


def test_incoming_cards_product_names_and_english_boundaries(db):
    add(db, 1, text="开发者手动查看日志")
    card = dict.fromkeys(
        ("title", "pain", "scenario", "audience", "workaround"), "developer manual search log"
    )
    card.update(id=2, evidence=[])
    assert suggest(db, new_ids=[2], incoming=[card])[0]["left"]["id"] == 2
    assert (
        compare(dict.fromkeys(card, "Claude Code Codex"), dict.fromkeys(card, "Claude Code Codex"))[
            0
        ]
        == 0
    )
    assert compare(dict.fromkeys(card, "manual"), dict.fromkeys(card, "manuallycrafted"))[0] == 0


def test_latest_snapshot_and_repeated_calls(db):
    add(db, 1)
    add(db, 2)
    report = dict(
        batch="newer",
        topic="ai-coding",
        day="2026-02-01",
        opportunities=[
            dict(
                id=1,
                score=1,
                title="旅行",
                pain="饮食",
                scenario="旅游",
                audience="游客",
                workaround="烹饪",
                evidence=[],
            )
        ],
    )
    db.execute(
        "INSERT INTO reports VALUES(?,?,?,?,?)",
        ("newer", "ai-coding", "2026-02-01", 1, json.dumps(report)),
    )
    assert suggest(db) == []
    assert suggest(db) == []
