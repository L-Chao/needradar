# NeedRadar · 拾需

[中文](README.md) · [Real report in Chinese](examples/ai-coding-v2-2026-12-28.md) · [Roadmap](docs/ROADMAP.md)

Find problems people already spend time or money solving. Use their original discussions to decide who to interview and what to ask.

NeedRadar is a local research tool for independent developers. Python collects public GitHub Issues, Ask HN and optional V2EX posts, deduplicates and ranks them, validates references and exports Markdown and JSON. Your current AI session identifies pain points, groups related needs, examines willingness to pay and counterevidence, and proposes small experiments. **No separate model API key is needed.** Your host's usage limits apply. A cloud host can see the public text you give it.

## Start with the Skill

Install uv, open the repository root and run the following commands. The project pins Python 3.12.

```sh
uv sync --locked
uv run needradar init
uv run needradar doctor
uv run needradar topics
```

Open the repository in Codex with permission to read and write local files, run commands and access public sources. Try this request.

> Use $needradar to collect the last seven days of AI coding discussions. Focus on developers who wrote scripts to solve a problem. Group similar needs and report up to three opportunities with original links, workarounds, buying signals, counterevidence and interview questions.

For offline review, ask the host to analyze only pending local material. If discovery is unavailable, ask it to follow the [project Skill](.agents/skills/needradar/SKILL.md) directly. The workflow was exercised in Codex. The Claude Code entry is a synchronized regular file, so Windows needs no symlinks. Live Claude Code testing is pending. No server, scheduler or independent model runs in this MVP.

On Windows, use PowerShell 7 in the project root. Keep the same data directory in each terminal. Use your existing directory if you already have a database.

```powershell
$env:NEEDRADAR_HOME = "$PWD\.needradar"
$env:PYTHONUTF8 = "1"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
uv sync --locked
uv run needradar init
uv run needradar doctor
```

Use `.venv\Scripts\needradar.exe` for local access and `import-analysis --id BATCH_ID --file analysis.json` in PowerShell. Save JSON as UTF-8. PowerShell 7.4 or newer supports direct native command redirection.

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
- By default, prepare returns up to 12 items with up to 1,200 body characters each. Quote within one continuous excerpt. Weighted signals and source quotas prioritize review. Unselected posts remain queued, including older material. An unfinished batch with the same analysis settings is returned first. A successful import, including a genuine `{"opportunities":[]}`, marks the batch complete.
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

## Templates, fit and interview tracking

```sh
uv run needradar templates
uv run needradar subscribe indie-hacker
uv run needradar subscribe ai-coding --v2ex
uv run needradar doctor --online
uv run needradar history --days 7
uv run needradar opportunities --grade A
uv run needradar search "workflow"
uv run needradar stats --days 14
```

Six templates cover AI coding, indie development, developer tools, AI agents, productivity and small businesses. Only ai-coding is enabled on first use. No scheduler is installed. For optional V2EX, set V2EX_TOKEN in your private environment using a [personal token](https://www.v2ex.com/help/api). Discovery checks up to three pages per node and applies local keywords. Only content independently available from the anonymous public topic API is saved. Missing credentials skip V2EX. The other two sources need no token. The online diagnostic uses the default AI coding probes and includes V2EX when configured.

Markdown recommends up to three opportunities. Grade A has concrete action, a reachable audience and a solo experiment feasible within two weeks. B needs investigation. C stays in the full JSON archive. Fit is separate from the evidence score. Each proposal includes an alternative gap, a prototype, an interview channel, a monetization hypothesis and a stopping condition.

Use `feedback ID --status investigate` with an opportunity ID to save your judgment. States are saved, investigate, validating, validated, rejected and ignored. Use --reason for validated and rejected decisions. Future v2 recommendations skip ignored and rejected opportunities with the same evidence. They remain searchable, and past reports stay unchanged. Feedback stays local and is tied to an exact topic and evidence set. The repeat rate counts repeated recommendations with that same identity.

Use `prepare --from-batch BATCH_ID` to replay an archived packet and schema. Opening an older database migrates it automatically. Old pending packets and reports remain usable. A new prompt version can revisit previously analyzed material.

## Track needs across reports

```sh
uv run needradar track suggest --topic ai-coding
uv run needradar track list
uv run needradar track show 1
```

Migration 004 preserves old reports and feedback. Suggestions compare different batches within a topic using weighted word and Chinese bigram overlap. Review the evidence before confirming. The initial threshold is 0.35, with up to three suggestions per new card. Nothing is linked automatically.

Use the following examples individually after substituting real IDs. Create and reject take opportunity IDs. Other changes start with the track ID.

```sh
uv run needradar track create 1 3 --name "Usage diagnostics"
uv run needradar track add 1 5
uv run needradar track remove 1 5
uv run needradar track reject 1 4
uv run needradar track rename 1 --name "Local diagnostics"
uv run needradar track archive 1
uv run needradar track list --archived
uv run needradar track restore 1
```

An opportunity can belong to one active track. Restoring a group with conflicting members fails atomically. Removing the last member archives the empty group permanently. Rejecting a suggestion hides the pair until manual confirmation. Track names appear in reports, so avoid private details. The digest counts newly included posts and updates separately, including older evidence when first linked. Replays and re-adding a member do not inflate counts. Detail compares the last seven local days including today with the preceding seven, using the first analysis date of each distinct post among member cards. Missing authors and cross-platform accounts limit interpretation.

## Quality checks

`uv run needradar evaluate` compares rule matches on 90 synthetic cases. Use `evaluate --template BATCH_ID > review.json` to export a private review form. Fill in the host model, first_parse boolean, relevant booleans in report JSON order and payment_by_ref for every material (none, interest, request, budget or paid). Keep materials unchanged. Run `evaluate --labels review.json` to compare labels, references and original URLs with the frozen batch. A null metric has no denominator. Initial parse rates cover reviewed, eventually imported batches only.

Use the numeric run ID returned by collect to compare the same frozen post versions with v0.2.0. These commands do not create batches. Plain inspect ranks the pending queue. An unfinished batch still takes precedence in prepare.

```sh
uv run needradar inspect --topic ai-coding --limit 12
uv run needradar inspect --run 1
uv run needradar evaluate --compare-run 1
uv run needradar evaluate --candidate-template 1 > review-candidates.json
uv run needradar evaluate --candidate-labels review-candidates.json
```

Inspect shows matching text, weights, rank and selection reasons. The comparison lists entering and dropped version IDs for a 12-post selection. The private review template includes full cleaned bodies, including unselected posts. Keep the order and materials intact. Before running the last command, label each post with relevant (boolean), action (none, self_built, workaround, switching, other), payment_type (none, interest, request, budget, paid) and payment_object (unknown only for none, otherwise software or service). Metrics cover selected relevance, missed relevant posts, actions and purchase signal precision and recall across all candidates. Ranking changes alone cannot establish quality.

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

Run `uv run pytest -q`, `uv run ruff check` and `uv run ruff format --check` before contributing. See [AGENTS.md](AGENTS.md), [contributing](CONTRIBUTING.md) and [security](SECURITY.md). The project name and license are pending confirmation before release.
