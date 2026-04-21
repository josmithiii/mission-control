# Mission Control — Plan

A local web app that gives you a window into your OpenClaw agents: what
they're working on, what memories they've accumulated, and (eventually)
what's scheduled. Inspired by Alex Finn's tweet about treating an OpenClaw
like a company with a dashboard.

Repo lives at `~/w/mission-control/` (standalone, not under openclaw).

---

## Status

**v0.1 shipped** (2026-04-21). Read-only dashboard, agents view with
live container status, memory browser, and tasks board. 26 pytest cases
green. Scans memory against the live `~/.claude/projects/` tree and shells
out to `docker ps` for container discovery.

**Next:** v0.2 — seed `tasks.json` and teach OpenClaw how to write to it, so
the board actually shows live work.

### Orient a fresh session

```bash
cd ~/w/mission-control
./doit                      # http://localhost:7830
uv run pytest -q            # 26 tests, ~0.1s
```

Routes: `/` (dashboard), `/agents`, `/agents/<id>`, `/tasks`, `/memory`,
`/memory/<project>/<filename>`, `/health`.

---

## Philosophy

- **Filesystem is the database.** Memories already live as markdown files
  under `~/.claude/projects/<slug>/memory/`. OpenClaw sessions live under
  `~/.openclaw/agents/<agentId>/sessions/*.jsonl`. Mission Control reads
  these directly — no Convex, no Postgres, no sync layer to maintain.
- **Read-mostly in v0.** Mission Control surfaces what OpenClaw has written.
  UI-side writes come later.
- **Fail fast at the parser; soft-collect at the scan.** Individual parse
  failures raise inside `_parse_entry`. The directory-scan wrapper catches
  those, logs a warning, and surfaces them prominently in the UI so one
  malformed file doesn't hide every other memory from view. Matches the
  "numerical failures → WARNINGs" spirit from `~/.claude/CLAUDE.md`.
- **Python-native.** FastAPI + Jinja + HTMX. No npm, no build step, no
  bundler. Every line is readable and editable without a toolchain.
- **Docker-friendly later.** Host-side first at `localhost:7830`. When we
  containerize, mount `~/.claude` and `~/.openclaw` read-only — no app
  changes required.

## Stack

| Layer       | Choice                                          |
|-------------|-------------------------------------------------|
| Language    | Python 3.11+ (uv pulled 3.12.7 in the venv)     |
| Web         | FastAPI + uvicorn                               |
| Templates   | Jinja2                                          |
| Interactive | HTMX + minimal vanilla JS                       |
| Styling     | Pico.css via CDN + a tiny `app.css`             |
| Live push   | Server-Sent Events via `sse-starlette` (v0.3)   |
| File watch  | `watchdog` (v0.3)                               |
| Markdown    | `markdown-it-py` + `python-frontmatter`         |
| Validation  | pydantic v2 (tasks schema)                      |
| Packaging   | `uv` (lockfile committed as `uv.lock`)          |
| Tests       | pytest                                          |

No database. No ORM. No frontend toolchain.

## Data sources

1. **Memory** — read at `~/.claude/projects/*/memory/*.md`
   - Entries carry YAML frontmatter with `name`, `description`, `type`
     (`user|feedback|project|reference`). Missing keys → parse error
     (collected, not fatal).
   - `MEMORY.md` in each project is the index and intentionally has no
     frontmatter. Scanner treats it as type `index`.
2. **Tasks** — `~/.claude/mission-control/tasks.json`
   - Schema: `{"tasks": [{"id","title","status","assignee","project?","updated?","notes?"}]}`
   - Statuses: `todo | in_progress | done`. Assignees: `user | claw`.
   - Missing file is OK (empty board). Malformed JSON or schema violations
     → 500 (fail fast; we want to notice if OpenClaw writes garbage).
3. **Agents** — live `docker ps` output, matched against a small static
   registry (`KNOWN_AGENTS` in `app/sources/agents.py`) of three
   compose-managed agents: `oc` (OpenClaw), `ha` (Hermes), `pi` (Pi).
   Containers are associated by `com.docker.compose.project` label (primary)
   or `com.docker.compose.project.working_dir` label (fallback — compose
   stores the invocation path, which may be a symlink like `/l/oc`). Agent
   paths derive from `$HOME` so the code works on any host.
4. **Sessions** (future) — `~/.openclaw/agents/<agentId>/sessions/*.jsonl`
5. **Calendar** (future) — `CronList` output or a local `calendar.json`.

## v0.1 — shipped

### Views
- `/` — dashboard (agent status + memory + task counts, parse-error count)
- `/agents` — one card per known agent with full container table, plus
  an "Other containers" section for anything unowned
- `/agents/<id>` — per-agent detail combining container status, tasks
  filtered to the agent's `task_projects`, and memory scoped to the
  agent's `claude_slug`
- `/tasks` — 3-column kanban from `tasks.json`; assignee badges on each card
- `/memory` — grouped by project, expandable; shows parse errors at the top
- `/memory/<project>/<filename>` — frontmatter header + rendered markdown body
- `/health` — JSON OK check

### Known gotchas encoded
- Starlette 1.0 changed `TemplateResponse`: pass `request` as the first
  positional arg, NOT as a key inside the context dict. Otherwise Jinja's
  template cache receives a dict key and raises `TypeError: unhashable`.
  Every route already uses the new signature.
- Memory files written by hand (e.g. `~/.claude/projects/<project-slug>/memory/docker-w.md`)
  may lack frontmatter. That's surfaced in the `/memory` UI; fix the file
  OR leave it and accept the warning banner.
- Docker compose records the invocation directory in its `working_dir`
  label as the literal symlink (`/l/oc`), not the resolved path. The
  matcher in `app/sources/agents.py` accepts either, so both forms work.
- `docker ps` can hang if the daemon is wedged. `_default_runner` uses a
  3-second timeout and collects any failure into `ContainerScanResult.error`
  so one unhealthy daemon never freezes the dashboard.

## v0.2 — seed tasks + teach OpenClaw to write them

Goal: the tasks board shows live work without UI-side editing.

- Create `~/.claude/mission-control/tasks.json` with a starter array.
- Add a short blurb to `~/.claude/CLAUDE.md` telling OpenClaw to append /
  update entries whenever a task starts, finishes, or is blocked.
- Optional: a small `scripts/seed_tasks.py` for convenience.
- Keep Mission Control read-only on this file; OpenClaw owns writes.

## v0.3 — live refresh

- `watchdog` observer on `~/.claude/projects` and the tasks file.
- Debounced queue → `sse-starlette` `EventSourceResponse` at `/stream`.
- HTMX listens for an SSE `refresh` event on a wrapping element and re-GETs
  the current page's content partial. (No JSON payload needed; a nudge is
  enough.)

## v0.4 — search + richer memory rendering

- Full-text search across memory bodies + frontmatter (simple `str.find`
  first; only reach for a real index if corpus grows past ~thousands).
- Filter chips for type (user/feedback/project/reference).
- Syntax highlighting inside memory markdown — probably `pygments` via
  `markdown-it-py` plugin rather than a JS highlighter.

## v1.0 — calendar + session timeline

- **Calendar**: read `CronList` output (shell out to `openclaw` CLI or
  scrape a local file if that's easier) and render a week view.
- **Session timeline**: tail the newest
  `~/.openclaw/agents/<agentId>/sessions/*.jsonl`, summarize each turn,
  and surface "what this agent is doing right now" on `/agents/<id>`.

## Out of scope (still)

- **Team** screen (named subagents with roles)
- **Content Pipeline** (Idea → Script → Thumbnail → Film)
- **Office** (avatar eye candy)
- **Write path from UI** (tasks/memory edits from the browser)
- **Multi-user / auth** (localhost-only; never add without a reason)

## Directory layout (actual, not aspirational)

```
mission-control/
├── PLAN.md                      (this file)
├── README.md                    (how to run)
├── CLAUDE.md                    (orientation for Claude Code sessions)
├── LICENSE                      (MIT)
├── pyproject.toml               (uv deps; tool.pytest config)
├── uv.lock                      (committed)
├── doit                         (bash: launch server)
├── .gitignore
├── app/
│   ├── __init__.py
│   ├── main.py                  (FastAPI factory + 7 routes)
│   ├── config.py                (env-overridable Paths dataclass)
│   ├── sources/
│   │   ├── __init__.py
│   │   ├── agents.py            (AgentDef, ContainerInfo, match_agents)
│   │   ├── memory.py            (MemoryEntry, ScanResult, scan_memories)
│   │   └── tasks.py             (Task, TaskBoard, load_tasks)
│   ├── templates/
│   │   ├── base.html            (Pico + HTMX CDN, nav)
│   │   ├── dashboard.html
│   │   ├── agents_list.html
│   │   ├── agent_detail.html
│   │   ├── tasks.html
│   │   ├── memory_list.html
│   │   └── memory_detail.html
│   └── static/
│       └── app.css
└── tests/
    ├── __init__.py
    ├── test_agents.py           (9 cases)
    ├── test_memory.py           (10 cases)
    └── test_tasks.py            (6 cases)
```

Planned but not yet created: `app/watcher.py` (lands in v0.3),
`scripts/seed_tasks.py` (v0.2).

## Settled decisions

- Tasks live at `~/.claude/mission-control/tasks.json` (sibling to memory),
  not under `~/.openclaw/`. Rationale: memory already anchors there and
  mission-control is a Claude-side concept.
- Port `7830` (override via `MC_PORT`).
- Fail-fast softened at the *scan* level: individual file errors are
  collected into `ScanResult.errors` and shown in the UI rather than
  500'ing the page. The per-file `_parse_entry` still raises; the test
  suite covers both behaviors.
- No CSS build step. Pico.css via CDN + a ~50-line `app.css` for custom bits.

## Open questions

- **Session log view**: do we want it in v1.0, or pull it forward to v0.3
  once we have SSE infrastructure?
- **tasks.json concurrency**: multiple OpenClaw sessions could race on the
  file. Atomic write (tmp + rename) when we add UI-side writes; for now
  OpenClaw is the only writer so not urgent.
- **Memory search ranking**: substring match first — do we ever need fuzzy
  or ranked search, or is the corpus small enough forever?
- **Portability for cloners**: the agent base dir (`~/w`) and the static
  `KNOWN_AGENTS` list in `app/sources/agents.py` are still opinionated.
  Likely fix when someone actually clones: an `MC_AGENTS_BASE` env var
  (default `~/w`) plus an optional `~/.config/mission-control/agents.toml`
  that replaces the hardcoded registry. Deferred until there's a second
  user.
