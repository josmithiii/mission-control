"""Tests for docker-based agent discovery.

Docker is never actually invoked; `list_containers` accepts a runner callable
so we can pass canned tab-delimited strings matching `DOCKER_PS_FORMAT`.
"""

from __future__ import annotations

import pytest

from app.sources import agents as agents_src


def _row(
    *,
    id="abc123",
    name="x",
    image="img:local",
    state="running",
    status="Up 1 hour",
    created_at="2026-04-21 03:00:00 +0000 UTC",
    compose_project="",
    compose_service="",
    working_dir="",
) -> str:
    return "\t".join(
        [
            id, name, image, state, status, created_at,
            compose_project, compose_service, working_dir,
        ]
    )


def test_parse_empty() -> None:
    assert agents_src._parse_containers("") == []
    assert agents_src._parse_containers("\n\n") == []


def test_parse_row() -> None:
    raw = _row(
        name="openclaw-openclaw-gateway-1",
        image="openclaw:local",
        state="running",
        status="Up 2 days (healthy)",
        compose_project="openclaw",
        compose_service="openclaw-gateway",
        working_dir="/l/oc",
    )
    [c] = agents_src._parse_containers(raw)
    assert c.name == "openclaw-openclaw-gateway-1"
    assert c.compose_project == "openclaw"
    assert c.working_dir == "/l/oc"
    assert c.running is True


def test_parse_wrong_field_count_raises() -> None:
    with pytest.raises(ValueError, match="unexpected docker ps row"):
        agents_src._parse_containers("only\ttwo\tfields")


def test_list_containers_catches_docker_unavailable() -> None:
    def bad_runner() -> str:
        raise agents_src.DockerUnavailable("boom")

    result = agents_src.list_containers(runner=bad_runner)
    assert result.containers == []
    assert result.error == "boom"


def test_match_by_compose_project() -> None:
    raw = "\n".join(
        [
            _row(
                name="openclaw-openclaw-gateway-1",
                compose_project="openclaw",
                compose_service="openclaw-gateway",
                working_dir="/l/oc",
            ),
            _row(
                name="hermes-agent-hermes-1",
                compose_project="hermes-agent",
                compose_service="hermes",
                working_dir="/l/ha",
            ),
            _row(
                name="pi-agent-pi-1",
                compose_project="pi-agent",
                compose_service="pi",
                working_dir="/l/pi",
            ),
        ]
    )
    scan = agents_src.list_containers(runner=lambda: raw)
    statuses, unowned = agents_src.match_agents(scan)
    by_id = {s.agent.id: s for s in statuses}
    assert [c.name for c in by_id["oc"].containers] == ["openclaw-openclaw-gateway-1"]
    assert [c.name for c in by_id["ha"].containers] == ["hermes-agent-hermes-1"]
    assert [c.name for c in by_id["pi"].containers] == ["pi-agent-pi-1"]
    assert unowned == []
    assert by_id["oc"].is_running is True


def test_match_by_working_dir_fallback() -> None:
    """Container with no compose project but matching working_dir still attaches."""
    oc_def = agents_src.find_agent("oc")
    raw = _row(
        name="adhoc-oc",
        compose_project="",
        working_dir=str(oc_def.resolved_path),   # resolved path, not the symlink
    )
    scan = agents_src.list_containers(runner=lambda: raw)
    statuses, unowned = agents_src.match_agents(scan)
    oc = next(s for s in statuses if s.agent.id == "oc")
    assert [c.name for c in oc.containers] == ["adhoc-oc"]
    assert unowned == []


def test_unknown_container_goes_to_unowned() -> None:
    raw = _row(name="random", compose_project="some-other-stack")
    scan = agents_src.list_containers(runner=lambda: raw)
    statuses, unowned = agents_src.match_agents(scan)
    assert all(s.containers == [] for s in statuses)
    assert [c.name for c in unowned] == ["random"]


def test_multiple_containers_in_one_agent() -> None:
    """An agent's compose stack can span several services (gateway + cli + sandbox)."""
    raw = "\n".join(
        [
            _row(name="openclaw-gateway-1", compose_project="openclaw",
                 compose_service="openclaw-gateway", state="running"),
            _row(name="openclaw-cli-1", compose_project="openclaw",
                 compose_service="openclaw-cli", state="exited",
                 status="Exited (0) 1 hour ago"),
        ]
    )
    scan = agents_src.list_containers(runner=lambda: raw)
    statuses, _ = agents_src.match_agents(scan)
    oc = next(s for s in statuses if s.agent.id == "oc")
    assert len(oc.containers) == 2
    assert oc.running_count == 1
    assert oc.is_running is True


def test_find_agent() -> None:
    assert agents_src.find_agent("oc").label == "OpenClaw"
    assert agents_src.find_agent("ha").label == "Hermes Agent"
    assert agents_src.find_agent("pi").label == "Pi Agent"
    assert agents_src.find_agent("nope") is None
