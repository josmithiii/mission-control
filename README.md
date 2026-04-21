# Mission Control

Local dashboard for OpenClaw agents. See [PLAN.md](PLAN.md) for design.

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
