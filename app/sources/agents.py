"""Discover running agent containers and map them to known agent projects.

Mission Control currently knows three agents, all expected to live under
`~/w/<name>` with a short symlink under `/l/`:

    oc  → OpenClaw       at /l/oc  → ~/w/openclaw
    ha  → Hermes Agent   at /l/ha  → ~/w/hermes-agent
    pi  → Pi Agent       at /l/pi  → ~/w/pi

Each runs as one or more containers under docker compose. We identify them
by the `com.docker.compose.project` label (primary) or, as a fallback, by
the `com.docker.compose.project.working_dir` label matching one of an
agent's known path aliases. An agent's compose stack may grow over time
(sandbox subagents, CLIs, gateways) and we include every container in its
compose project.

Fail-fast boundary mirrors the memory scanner:
  - `_parse_containers` raises on malformed docker output.
  - `list_containers` wraps it, catches missing-docker / daemon-down /
    timeout into `ContainerScanResult.error`, and the UI surfaces that
    instead of 500'ing the dashboard.
"""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class AgentDef:
    id: str                       # short id used in URLs: "oc", "ha", "pi"
    label: str                    # human label: "OpenClaw"
    symlink_path: Path            # /l/oc
    resolved_path: Path           # absolute path to the project dir on this host
    compose_project: str          # docker compose project name
    task_projects: tuple[str, ...]  # accepted values of Task.project for this agent

    @property
    def claude_slug(self) -> str:
        """The ~/.claude/projects/ subdir Claude Code writes for this project.

        Claude Code encodes an absolute project dir by replacing every '/'
        with '-', so /home/user/w/openclaw → -home-user-w-openclaw. We
        derive the slug at runtime instead of hardcoding it so the same
        code works for anyone whose `$HOME` isn't the author's.
        """
        return str(self.resolved_path).replace("/", "-")

    @property
    def working_dir_aliases(self) -> tuple[str, ...]:
        return (str(self.symlink_path), str(self.resolved_path))


_W = Path.home() / "w"

KNOWN_AGENTS: tuple[AgentDef, ...] = (
    AgentDef(
        id="oc",
        label="OpenClaw",
        symlink_path=Path("/l/oc"),
        resolved_path=_W / "openclaw",
        compose_project="openclaw",
        task_projects=("openclaw", "oc"),
    ),
    AgentDef(
        id="ha",
        label="Hermes Agent",
        symlink_path=Path("/l/ha"),
        resolved_path=_W / "hermes-agent",
        compose_project="hermes-agent",
        task_projects=("hermes-agent", "hermes", "ha"),
    ),
    AgentDef(
        id="pi",
        label="Pi Agent",
        symlink_path=Path("/l/pi"),
        resolved_path=_W / "pi",
        compose_project="pi-agent",
        task_projects=("pi-agent", "pi"),
    ),
)


def find_agent(agent_id: str) -> AgentDef | None:
    for a in KNOWN_AGENTS:
        if a.id == agent_id:
            return a
    return None


@dataclass(frozen=True)
class ContainerInfo:
    id: str
    name: str
    image: str
    state: str           # "running", "exited", "paused", ...
    status: str          # human text: "Up 2 days (healthy)"
    created_at: str
    compose_project: str    # "" if not compose-managed
    compose_service: str
    working_dir: str        # compose invocation dir, may be a symlink path

    @property
    def running(self) -> bool:
        return self.state == "running"


@dataclass
class ContainerScanResult:
    containers: list[ContainerInfo] = field(default_factory=list)
    error: str | None = None


class DockerUnavailable(RuntimeError):
    """Raised when the docker CLI is missing, errors, or times out."""


# Field order must match DOCKER_PS_FORMAT below.
_FIELDS = (
    "id",
    "name",
    "image",
    "state",
    "status",
    "created_at",
    "compose_project",
    "compose_service",
    "working_dir",
)

DOCKER_PS_FORMAT = "\t".join(
    [
        "{{.ID}}",
        "{{.Names}}",
        "{{.Image}}",
        "{{.State}}",
        "{{.Status}}",
        "{{.CreatedAt}}",
        '{{.Label "com.docker.compose.project"}}',
        '{{.Label "com.docker.compose.service"}}',
        '{{.Label "com.docker.compose.project.working_dir"}}',
    ]
)


def _default_runner() -> str:
    """Invoke `docker ps` and return its stdout as a tab-delimited string.

    Raises DockerUnavailable if the binary is missing, the daemon is down,
    or the call times out. The 3-second timeout keeps a wedged daemon
    from freezing the dashboard.
    """
    try:
        result = subprocess.run(
            [
                "docker", "ps", "-a", "--no-trunc",
                "--format", DOCKER_PS_FORMAT,
            ],
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
        )
    except FileNotFoundError as e:
        raise DockerUnavailable("docker binary not found in PATH") from e
    except subprocess.TimeoutExpired as e:
        raise DockerUnavailable("docker ps timed out after 3s") from e
    if result.returncode != 0:
        msg = result.stderr.strip() or f"docker ps exit {result.returncode}"
        raise DockerUnavailable(msg)
    return result.stdout


def _parse_containers(raw: str) -> list[ContainerInfo]:
    out: list[ContainerInfo] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != len(_FIELDS):
            raise ValueError(
                f"*** unexpected docker ps row — got {len(parts)} fields, "
                f"expected {len(_FIELDS)}: {line!r}"
            )
        out.append(ContainerInfo(**dict(zip(_FIELDS, parts))))
    return out


def list_containers(runner=_default_runner) -> ContainerScanResult:
    """Return every container (running or not) known to the local docker daemon.

    `runner` is a zero-arg callable returning the raw tab-delimited output of
    `docker ps`; tests inject canned strings. On DockerUnavailable we return
    an empty result with `error` set — one missing daemon shouldn't hide the
    rest of the dashboard.
    """
    try:
        raw = runner()
    except DockerUnavailable as e:
        log.warning("docker unavailable: %s", e)
        return ContainerScanResult(error=str(e))
    return ContainerScanResult(containers=_parse_containers(raw))


@dataclass
class AgentStatus:
    agent: AgentDef
    containers: list[ContainerInfo] = field(default_factory=list)

    @property
    def running_count(self) -> int:
        return sum(1 for c in self.containers if c.running)

    @property
    def is_running(self) -> bool:
        return self.running_count > 0


def match_agents(
    scan: ContainerScanResult,
    agents: tuple[AgentDef, ...] = KNOWN_AGENTS,
) -> tuple[list[AgentStatus], list[ContainerInfo]]:
    """Group containers under their owning agent.

    Returns (agent_statuses, unowned_containers). Matching is:
      1. compose_project == agent.compose_project (primary), else
      2. working_dir in agent.working_dir_aliases (fallback for ad-hoc runs).
    A container can belong to at most one agent; the first match wins.
    """
    by_id: dict[str, AgentStatus] = {a.id: AgentStatus(agent=a) for a in agents}
    unowned: list[ContainerInfo] = []
    for c in scan.containers:
        owner: AgentDef | None = None
        for a in agents:
            if c.compose_project and c.compose_project == a.compose_project:
                owner = a
                break
        if owner is None:
            for a in agents:
                if c.working_dir and c.working_dir in a.working_dir_aliases:
                    owner = a
                    break
        if owner is None:
            unowned.append(c)
        else:
            by_id[owner.id].containers.append(c)
    return [by_id[a.id] for a in agents], unowned
