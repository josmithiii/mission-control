# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
./doit                        # dev server on http://localhost:7830 (MC_PORT overrides)
uv run uvicorn app.main:app --reload --port 7830    # equivalent direct launch
uv run pytest                 # all tests (pyproject pins testpaths=tests, pythonpath=.)
uv run pytest tests/test_memory.py::test_parses_valid_entry   # single test
```

Dependencies are managed by `uv`. `uv.lock` is committed (but also in `.gitignore` — intentional: deps are updated explicitly, not auto-regenerated).

## Architecture

**Filesystem is the database.** Two read-only data sources feed every view; there is no DB, no ORM, no sync layer, no frontend build step.

1. **Memory** — `~/.claude/projects/<project-slug>/memory/*.md`, YAML frontmatter (`name`, `description`, `type ∈ {user,feedback,project,reference}`). `MEMORY.md` is a frontmatter-less index file (treated as `type=index`). Project slug = the absolute path with `/` → `-` (leading `-` preserved); `ProjectGroup.display_name` reverses this for the UI.
2. **Tasks** — `~/.claude/mission-control/tasks.json`, validated by pydantic v2 (`Task`/`TaskBoard` in `app/sources/tasks.py`). Statuses: `todo | in_progress | done`; assignees: `user | claw` (human vs. agent). OpenClaw writes; Mission Control only reads.
3. **Agents** — `docker ps` output parsed in `app/sources/agents.py`. `KNOWN_AGENTS` is a hardcoded registry of three compose-managed agents (`oc` → OpenClaw, `ha` → Hermes Agent, `pi` → Pi Agent), each with a `compose_project`, resolved + symlink paths (compose's `working_dir` label stores the symlink form like `/l/oc`, not the resolved path — matching handles both), a `claude_slug` into the memory tree, and a `task_projects` tuple for filtering the task board. Containers match their agent by compose project first, working_dir second; anything else falls into an "other" bucket. The `/agents/{id}` detail page assembles status + agent-scoped memory + filtered tasks in one view. To add a new agent, append to `KNOWN_AGENTS`; no other code changes.

All paths resolve through `Paths.from_env()` (`app/config.py`), overridable via `MC_CLAUDE_HOME`, `MC_TASKS_FILE`, `MC_PORT`. Tests and a future Docker build inject their own `Paths` via `create_app(paths=...)`.

### Fail-fast boundary

Research code fails fast — but a single bad memory file must not hide the other 31. The boundary:

- `_parse_entry` (low-level) **raises** `MemoryParseError` on missing/invalid frontmatter. Tests lock this in.
- `scan_memories` (directory walker) **catches** those, logs a warning, and collects them into `ScanResult.errors`, which the UI surfaces at the top of `/memory`.
- Tasks: missing `tasks.json` → empty board (not an error). Malformed JSON or schema violation → raise (fail fast; we want to notice if OpenClaw writes garbage).
- Agents: `_parse_containers` raises on malformed docker output. `list_containers` catches `DockerUnavailable` (missing binary, daemon down, 3s timeout) into `ContainerScanResult.error`; the UI shows a "Docker unavailable" warning without breaking the page. The docker call is injected via a `runner` callable so tests pass canned tab-delimited strings instead of shelling out.

When adding a new data source, preserve this shape: strict parser + lenient scan wrapper that surfaces errors to the UI.

### Routes (FastAPI, `app/main.py`)

`/` dashboard · `/agents` status overview · `/agents/{id}` per-agent detail · `/tasks` kanban · `/memory` grouped list · `/memory/{project}/{filename}` rendered detail · `/health`. The memory detail route rejects `/` and `..` in path segments before touching the filesystem.

### Templating gotcha

Starlette 1.0 changed `TemplateResponse`: `request` must be the **first positional arg**, not a key in the context dict. Otherwise Jinja's template cache gets a dict key and raises `TypeError: unhashable`. Every route already follows this signature — keep it that way when adding routes.

### Roadmap lives in PLAN.md

`PLAN.md` is the canonical roadmap: v0.1 shipped (read-only dashboard, memory, tasks), v0.2 adds OpenClaw-owned `tasks.json` seeding, v0.3 adds watchdog + SSE live refresh, v0.4 adds search, v1.0 adds calendar + session timeline. Planned files (`app/watcher.py`, `scripts/seed_tasks.py`) don't exist yet. Read PLAN.md before starting feature work.

## Project-specific conventions

- **No write path from the UI** in v0.x — OpenClaw owns writes to `tasks.json`. Resist adding POST/PUT routes until v1.0+.
- **No JS toolchain.** Styling is Pico.css via CDN plus a small `app/static/app.css`. Interactivity is HTMX + minimal vanilla JS. Don't introduce a bundler.
- **Localhost-only.** No auth, no CORS, no multi-user. Don't add any of these without an explicit reason.
- Global rules that apply here: no fallbacks, fail fast, no backward-compat shims, prefix unexpected-behavior console output with `***`, use type hints, and add a unit test under `tests/` for every new capability.
