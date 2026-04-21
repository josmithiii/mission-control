"""Mission Control — FastAPI app factory and routes.

v0.1 is read-only. Routes:

    GET /                       dashboard (counts + links)
    GET /tasks                  kanban board grouped by status/assignee
    GET /memory                 list all memory entries grouped by project
    GET /memory/{project}/{fn}  render a single memory file
    GET /health                 "ok" JSON

Live updates (v0.3) will add a /stream SSE endpoint.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markdown_it import MarkdownIt

from app.config import Paths
from app.sources import agents as agents_src
from app.sources import memory as memory_src
from app.sources import tasks as tasks_src


APP_DIR = Path(__file__).parent
TEMPLATES = Jinja2Templates(directory=str(APP_DIR / "templates"))
MD = MarkdownIt("commonmark", {"html": False, "linkify": True, "breaks": False})


def create_app(paths: Paths | None = None) -> FastAPI:
    paths = paths or Paths.from_env()

    app = FastAPI(title="Mission Control", version="0.1.0")
    app.state.paths = paths
    app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")

    @app.get("/health")
    def health() -> JSONResponse:
        return JSONResponse({"status": "ok"})

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request) -> HTMLResponse:
        scan = memory_src.scan_memories(paths.projects_dir)
        board = tasks_src.load_tasks(paths.tasks_file)
        container_scan = agents_src.list_containers()
        agent_statuses, _unowned = agents_src.match_agents(container_scan)
        ctx = {
            "memory_count": len(scan.entries),
            "project_count": len({e.project for e in scan.entries}),
            "memory_error_count": len(scan.errors),
            "task_counts": {
                s: len(v) for s, v in board.grouped_by_status().items()
            },
            "agents": agent_statuses,
            "agents_running": sum(1 for s in agent_statuses if s.is_running),
            "agents_total": len(agent_statuses),
            "docker_error": container_scan.error,
            "paths": paths,
        }
        return TEMPLATES.TemplateResponse(request, "dashboard.html", ctx)

    @app.get("/agents", response_class=HTMLResponse)
    def agents_view(request: Request) -> HTMLResponse:
        container_scan = agents_src.list_containers()
        agent_statuses, unowned = agents_src.match_agents(container_scan)
        ctx = {
            "agents": agent_statuses,
            "unowned": unowned,
            "docker_error": container_scan.error,
        }
        return TEMPLATES.TemplateResponse(request, "agents_list.html", ctx)

    @app.get("/agents/{agent_id}", response_class=HTMLResponse)
    def agent_detail(request: Request, agent_id: str) -> HTMLResponse:
        agent = agents_src.find_agent(agent_id)
        if agent is None:
            raise HTTPException(status_code=404, detail="unknown agent")
        container_scan = agents_src.list_containers()
        statuses, _ = agents_src.match_agents(container_scan)
        status = next(s for s in statuses if s.agent.id == agent.id)

        mem_scan = memory_src.scan_memories(paths.projects_dir)
        mem_entries = [e for e in mem_scan.entries if e.project == agent.claude_slug]
        mem_errors = [e for e in mem_scan.errors if e.project == agent.claude_slug]

        board = tasks_src.load_tasks(paths.tasks_file)
        agent_tasks = [
            t for t in board.tasks if t.project in agent.task_projects
        ]
        # Mirror the /tasks column grouping for just this agent's tasks.
        task_columns: dict[str, list] = {s: [] for s in tasks_src.STATUS_ORDER}
        for t in agent_tasks:
            task_columns[t.status].append(t)

        ctx = {
            "status": status,
            "mem_entries": mem_entries,
            "mem_errors": mem_errors,
            "task_columns": task_columns,
            "status_order": tasks_src.STATUS_ORDER,
            "docker_error": container_scan.error,
        }
        return TEMPLATES.TemplateResponse(request, "agent_detail.html", ctx)

    @app.get("/tasks", response_class=HTMLResponse)
    def tasks_view(request: Request) -> HTMLResponse:
        board = tasks_src.load_tasks(paths.tasks_file)
        ctx = {
            "columns": board.grouped_by_status(),
            "status_order": tasks_src.STATUS_ORDER,
            "tasks_file": paths.tasks_file,
            "tasks_file_exists": paths.tasks_file.exists(),
        }
        return TEMPLATES.TemplateResponse(request, "tasks.html", ctx)

    @app.get("/memory", response_class=HTMLResponse)
    def memory_list(request: Request) -> HTMLResponse:
        scan = memory_src.scan_memories(paths.projects_dir)
        groups = memory_src.group_by_project(scan)
        ctx = {
            "groups": groups,
            "total": len(scan.entries),
            "errors": scan.errors,
        }
        return TEMPLATES.TemplateResponse(request, "memory_list.html", ctx)

    @app.get("/memory/{project}/{filename}", response_class=HTMLResponse)
    def memory_detail(
        request: Request, project: str, filename: str
    ) -> HTMLResponse:
        # Reject path traversal outright.
        if "/" in project or "/" in filename or ".." in project or ".." in filename:
            raise HTTPException(status_code=400, detail="invalid path")
        entry = memory_src.find_entry(paths.projects_dir, project, filename)
        if entry is None:
            raise HTTPException(status_code=404, detail="memory not found")
        ctx = {
            "entry": entry,
            "body_html": MD.render(entry.body),
        }
        return TEMPLATES.TemplateResponse(request, "memory_detail.html", ctx)

    return app


app = create_app()
