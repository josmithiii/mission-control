# Mission Control

Local dashboard for OpenClaw / Hermes / Pi agents. See [PLAN.md](PLAN.md) for design.

> **Status:** v0.1 working snapshot (April 2026). Read-only against
> `~/.claude`; portability work is deferred (see PLAN.md open questions).

## Related

- [openclaw](https://github.com/josmithiii/openclaw) — the personal AI
  assistant framework these agents run on
- [claude-mem-jos](https://github.com/josmithiii/claude-mem-jos) — the
  file-based memory whose files this dashboard reads

## Run

```bash
./doit              # serves on http://localhost:7830
```

Or directly:

```bash
uv run uvicorn app.main:app --reload --port 7830
```

## Test

```bash
uv run pytest
```

## Data sources (v0)

Read-only — points at your real home dir:

- `~/.claude/projects/*/memory/*.md` — memory files (YAML frontmatter + markdown)
- `~/.claude/mission-control/tasks.json` — task board state (created on demand)

Override with env vars:

- `MC_CLAUDE_HOME` — default `~/.claude`
- `MC_TASKS_FILE` — default `$MC_CLAUDE_HOME/mission-control/tasks.json`
- `MC_PORT` — default `7830`

## License

MIT — see [LICENSE](LICENSE).
