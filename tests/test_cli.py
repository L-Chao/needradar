import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import yaml
from typer.testing import CliRunner

from needradar.cli import app


def test_help():
    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "NeedRadar" in result.stdout


def test_skill_flow(monkeypatch, tmp_path, issue, story, card):
    runner = CliRunner()
    calls = []

    def send(client, request, **kwargs):
        calls.append(request.url.host)
        if request.url.host == "api.github.com":
            return httpx.Response(200, json=dict(items=[issue], total_count=1))
        assert request.url.host == "hn.algolia.com"
        return httpx.Response(200, json=dict(hits=[story], nbHits=1))

    def invoke(*args, data=None):
        result = runner.invoke(app, list(args), input=data)
        assert result.exit_code == 0, result.output
        return json.loads(result.stdout)

    for post in (issue, story):
        post["created_at"] = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    monkeypatch.setattr(httpx.Client, "send", send)
    for _ in range(2):
        assert runner.invoke(app, ["init"]).exit_code == 0
    assert invoke("collect", "--topic", "ai-coding")["new"] == 2
    packet = invoke("prepare", "--topic", "ai-coding", "--limit", "12", "--format", "json")
    assert len(packet["materials"]) == 2
    args = ["import-analysis", "--id", packet["id"]]
    bad = runner.invoke(app, args + ["--stdin"], input='{"opportunities":[{}]}')
    assert bad.exit_code == 1 and "title" in bad.output
    data = json.dumps(dict(opportunities=[card]))
    paths = invoke(*args, "--stdin", data=data)
    assert issue["html_url"] in Path(paths["md"]).read_text(encoding="utf8")
    path = tmp_path / "analysis.json"
    path.write_text(data)
    assert invoke(*args, "--file", str(path)) == paths
    assert invoke("report", "--id", packet["id"]) == paths
    assert invoke("collect")["new"] == 0
    assert invoke("prepare")["status"] == "no_pending"
    assert len(calls) == 10

    monkeypatch.setattr(httpx.Client, "send", lambda *a, **kw: httpx.Response(429))
    failed = runner.invoke(app, ["collect"])
    assert failed.exit_code == 2 and json.loads(failed.stdout)["last_report"]
    assert invoke("report") == paths


def test_topic_yaml(tmp_path):
    runner = CliRunner()
    src = runner.invoke(app, ["topic-export"])
    assert src.exit_code == 0
    config = yaml.safe_load(src.stdout)
    config.update(id="other", name="第二主题")
    path = tmp_path / "other.yaml"
    path.write_text(yaml.safe_dump(config))
    args = ["topic-import", str(path)]
    assert runner.invoke(app, args).exit_code == 0
    assert runner.invoke(app, args).exit_code == 1
    config.update(enabled=False, archived=True)
    path.write_text(yaml.safe_dump(config))
    assert runner.invoke(app, args + ["--replace"]).exit_code == 0
    assert runner.invoke(app, ["collect", "--topic", "other"]).exit_code == 1
    after = runner.invoke(app, ["topic-export", "--topic", "other"])
    assert yaml.safe_load(after.stdout) == config
    assert len(json.loads(runner.invoke(app, ["topics"]).stdout)) == 2
    for bad in (dict(id="../bad"), dict(unknown="x"), dict(collection={"max_per_query": 0})):
        path.write_text(yaml.safe_dump(config | bad))
        assert runner.invoke(app, args + ["--replace"]).exit_code == 1
    assert runner.invoke(app, ["topic-export"]).stdout == src.stdout
