# Contributing to NeedRadar

Work from a clone with uv and Python 3.12. Review [AGENTS.md](AGENTS.md) and the [roadmap](docs/ROADMAP.md).

```sh
uv sync --locked
uv run python scripts/sync_skill.py --check
uv run ruff check
uv run ruff format --check
uv run pytest -q
uv build --wheel
```

Edit the project Skill under `.agents`, then run `uv run python scripts/sync_skill.py` to refresh the regular file under `.claude`. Commit both files together. No symlink privileges are required.

Keep tests offline. Use HTTPX MockTransport and temporary data directories. Include a failure case and a recovery case for new collectors. Keep evidence validation separate from interpretation by the host. Extend the regression fixtures with synthetic text and describe any shift in ranking. For contract changes, update the version and retain old input and report tests.

Use a dedicated private directory for manual trials. Never submit credentials, databases, feedback, raw discussions or evaluation files. Summarize actual verification, limitations and migration impact in your pull request.

See [SECURITY.md](SECURITY.md) for private disclosures. Publication and licensing are pending a separate decision.
