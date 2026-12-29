import socket
from datetime import UTC, datetime

import pytest

from needradar.storage import database, get_topic


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("NEEDRADAR_HOME", str(tmp_path))
    for name in ("V2EX_TOKEN", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "NEEDRADAR_API_KEY"):
        monkeypatch.delenv(name, raising=False)

    def offline(*args, **kwargs):
        pytest.fail("unexpected network access")

    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr("needradar.collectors.base.time.sleep", lambda *_: None)


@pytest.fixture
def db():
    with database() as db:
        yield db


@pytest.fixture
def topic(db):
    return get_topic(db, "ai-coding")


@pytest.fixture
def now():
    return datetime(2026, 1, 8, 12, tzinfo=UTC)


@pytest.fixture
def issue():
    return dict(
        id=123,
        html_url="https://github.com/example/test/issues/1",
        title="Test issue",
        created_at="2026-01-08T10:00:00Z",
        user={"login": "alice"},
        body="I wrote a script. <p>Every day I lose 2 hours.</p>",
    )


@pytest.fixture
def story():
    return dict(
        objectID="456",
        _tags=["story", "ask_hn"],
        created_at="2026-01-07T12:00:00Z",
        title="Ask HN: test?",
        story_text="<p>One &amp; two.</p><script>hidden</script>Three.",
        url="https://example.invalid",
        author="alice",
    )


@pytest.fixture
def card():
    return dict(
        title="title",
        solo=True,
        mvp="prototype",
        alternative_gap="slow",
        business="unknown",
        channel="community",
        stop_if="no use",
        audience="dev",
        scenario="task",
        pain="slow",
        workaround="script",
        evidence=[dict(ref=1, claim="wrote a script", signals=["workaround"])],
        payment=dict(type="none", target="unknown", refs=[]),
        hypothesis="tool",
        risk="fixed upstream",
        experiment="try",
        interview_question="why?",
        assessment={
            k: dict(value=v, reason="test")
            for k, v in dict(pain=3, action=5, feasibility=4, reachability=3).items()
        },
    )
