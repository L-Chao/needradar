# NeedRadar · 拾需

[中文](README.md) · [Real report in Chinese](examples/ai-coding-2026-12-28.md) · [Roadmap](docs/ROADMAP.md)

Find problems people already spend time or money solving. Use their original discussions to decide who to interview and what to ask.

NeedRadar is a local research tool for independent developers. Python collects public GitHub Issues and Ask HN posts, deduplicates and ranks them, validates references and exports Markdown and JSON. Your current AI session identifies pain points, groups related needs, examines willingness to pay and counterevidence, and proposes small experiments. **No separate model API key is needed.** Your host's usage limits apply. A cloud host can see the public text you give it.

## Start with the Skill

Install uv, open the repository root and run the following commands. The project pins Python 3.12.

```sh
uv sync --locked
uv run needradar init
uv run needradar topics
```

Open the repository in Codex with permission to read and write local files, run commands and access public sources. Try this request.

> Use $needradar to collect the last seven days of AI coding discussions. Focus on developers who wrote scripts to solve a problem. Group similar needs and report up to three opportunities with original links, workarounds, buying signals, counterevidence and interview questions.

For offline review, ask the host to analyze only pending local material. If discovery is unavailable, ask it to follow the [project Skill](.agents/skills/needradar/SKILL.md) directly. The workflow was exercised in Codex. Claude Code has not been tested. No server, scheduler or independent model runs in this MVP.

## Manual workflow

```sh
uv run needradar collect --topic ai-coding
uv run needradar prepare --topic ai-coding --limit 12 --format json > materials.json
```

Stop if materials is empty. Review the packet, then ask your current session to follow its prompt and schema and return only JSON. Save that result as analysis.json. Substitute the packet's top-level id for BATCH_ID.

```sh
uv run needradar import-analysis --id BATCH_ID --stdin < analysis.json
uv run needradar report --topic ai-coding
```

You can also pass `--file analysis.json` instead of stdin. Import writes both report formats and returns paths and original links. Use `report --id BATCH_ID` to regenerate an archived revision. Each batch has its own snapshot. Never interpolate posts or AI output into shell commands.

- Cite one-based refs from that packet. A positive payment assessment requires a target (service or software), matching signal and exact excerpt. Existing subscriptions, job listings and advertising do not establish demand for the proposed tool. Verify meaning manually.
- By default, prepare returns up to 12 items with 700 body characters each. Keyword matches prioritize review. Unselected posts remain queued, including older material. An unfinished batch with the same analysis settings is returned first. A successful import, including a genuine `{"opportunities":[]}`, marks the batch complete.
- Posts are unique by platform and external ID. Changed content creates a version when sampled again. Creation windows and query caps limit update coverage. Reimporting an identical result is safe. Use `prepare --force` for an explicit new review of top-ranked material.
- The six weights are pain 25, action 20, payment 20, distinct accounts 15, feasibility 10 and reachability 10. Evidence ranges from E1 (wish) to E5 (actual spending). Scores prioritize interviews. See the [design](docs/DESIGN.md).

## Track another topic

```sh
uv run needradar topic-import examples/dev-workflow.yaml
uv run needradar collect --topic dev-workflow
uv run needradar prepare --topic dev-workflow
uv run needradar topic-export --topic dev-workflow > my-topic.yaml
```

Give each new domain a unique id. See the [default topic](src/needradar/ai-coding.yaml) and [CI example](examples/dev-workflow.yaml). SQLite holds the active configuration. Review your edits and run `uv run needradar topic-import my-topic.yaml --replace` to update it. Use enabled=false to disable a topic and archived=true with enabled=false to archive it. Set analysis.language to en for English analysis. Fixed report headings and CLI messages are in Chinese.

## Storage and troubleshooting

Set `NEEDRADAR_HOME` before initialization to override `~/.needradar/`. Keep it consistent across commands. This directory holds needradar.db and `reports/YYYY-MM-DD/<topic>/report-vN.md` with its JSON companion. Keep runtime data and packets private. Queries go to the corresponding public platform, so exclude secrets and private details.

| Status | Action |
|---|---|
| partial or truncated | Check individual queries. Results are a sample |
| rate_limited or timeout | Retry later. A rate limit stops further queries to that source for this run |
| failed | All sources failed. Exit code 2 preserves previous reports |
| empty or no_pending | No matches in this run or no queued material, respectively |
| Invalid result | Correct the reported fields and resubmit the same batch |
| Network unavailable | After setup, use .venv/bin/needradar for local preparation and import |

Run `uv run pytest -q`, `uv run ruff check` and `uv run ruff format --check` before contributing. See [AGENTS.md](AGENTS.md). The project name and license are pending confirmation before release.
