"""Skeleton verification tests — no API calls, no network."""
import json
import os
import tempfile

import pytest
from pydantic import ValidationError


# ── Imports ──────────────────────────────────────────────────────────────────

def test_store_imports():
    from chokepoint.store import GraphStore, Node, Edge, ChokepointScore, Brief, PropertyScore  # noqa: F401


def test_tools_imports():
    from chokepoint.tools.sec import sec_lookup_cik, sec_get_filings, sec_fetch_filing  # noqa: F401
    from chokepoint.tools.graph_ops import make_graph_tools  # noqa: F401
    from chokepoint.tools.server import build_mcp_server  # noqa: F401


def test_agents_imports():
    from chokepoint.agents import EXPANDER, SCORER, VERIFIER, BRIEF  # noqa: F401


def test_orchestrator_import():
    from chokepoint.orchestrator import run_pipeline  # noqa: F401


# ── Models — citation enforcement ────────────────────────────────────────────

def test_node_requires_source_url():
    from chokepoint.store.models import Node
    with pytest.raises(ValidationError, match="source_url is required"):
        Node(id="x", type="company", name="X", description="X", source_url="", source_date="2024-01-01")


def test_edge_requires_source_url():
    from chokepoint.store.models import Edge
    with pytest.raises(ValidationError, match="source_url is required"):
        Edge(from_id="a", to_id="b", relationship="supplies", source_url="", source_date="2024-01-01")


def test_brief_requires_disconfirming_evidence():
    from chokepoint.store.models import Brief
    with pytest.raises(ValidationError, match="disconfirming_evidence is mandatory"):
        Brief(
            node_id="x", chain_position="tier-2",
            chokepoint_rationale="...", demand_linkage="...",
            disconfirming_evidence="",
            source_links=["https://example.com"],
            confidence="medium",
        )


def test_valid_node_accepts():
    from chokepoint.store.models import Node
    n = Node(id="nvda", type="company", name="NVIDIA", description="GPU maker",
             source_url="https://sec.gov/nvda-10k", source_date="2024-01-01")
    assert n.id == "nvda"


# ── Graph store ───────────────────────────────────────────────────────────────

@pytest.fixture
def db(tmp_path):
    from chokepoint.store import GraphStore
    return GraphStore(str(tmp_path / "test.db"))


def test_add_and_retrieve_node(db):
    from chokepoint.store.models import Node
    node = Node(id="tsmc", type="company", name="TSMC", description="Foundry",
                source_url="https://sec.gov/tsmc-20f", source_date="2024-01-01")
    db.add_node(node)
    nodes = db.get_nodes()
    assert len(nodes) == 1
    assert nodes[0].id == "tsmc"
    assert nodes[0].source_url == "https://sec.gov/tsmc-20f"


def test_add_and_retrieve_edge(db):
    from chokepoint.store.models import Edge
    edge = Edge(from_id="tsmc", to_id="nvda", relationship="supplies",
                source_url="https://nvda-ir.com/10k", source_date="2024-01-01")
    db.add_edge(edge)
    edges = db.get_edges()
    assert len(edges) == 1
    assert edges[0].from_id == "tsmc"


def test_add_and_retrieve_score(db):
    from chokepoint.store.models import ChokepointScore, PropertyScore
    score = ChokepointScore(
        node_id="tsmc",
        concentration=PropertyScore(score=5, rationale="Single foundry for advanced nodes", source="https://sec.gov/tsmc"),
        vertical_integration=PropertyScore(score=4, rationale="Owns fab + process IP", source="https://tsmc.com/ir"),
        obscurity=PropertyScore(score=2, rationale="Well-covered mega-cap", source="https://bloomberg.com"),
        capacity_constraint=PropertyScore(score=5, rationale="Physical fab capacity hard to replicate", source="https://sec.gov/tsmc-20f"),
        demand_linkage=PropertyScore(score=5, rationale="All AI chips go through TSMC", source="https://nvda-ir.com/10k"),
    )
    score.composite_score = score.compute_composite()
    db.add_score(score)
    scores = db.get_scores()
    assert len(scores) == 1
    assert scores[0].composite_score > 0


def test_top_candidates_ranking(db):
    from chokepoint.store.models import ChokepointScore, PropertyScore, Node

    def make_score(node_id, val):
        s = ChokepointScore(
            node_id=node_id,
            concentration=PropertyScore(score=val, rationale="r", source="https://x.com"),
            vertical_integration=PropertyScore(score=val, rationale="r", source="https://x.com"),
            obscurity=PropertyScore(score=val, rationale="r", source="https://x.com"),
            capacity_constraint=PropertyScore(score=val, rationale="r", source="https://x.com"),
            demand_linkage=PropertyScore(score=val, rationale="r", source="https://x.com"),
        )
        s.composite_score = s.compute_composite()
        return s

    db.add_score(make_score("low", 1))
    db.add_score(make_score("high", 5))
    db.add_score(make_score("mid", 3))

    top = db.get_top_candidates(n=2)
    assert top[0][0] == "high"
    assert top[1][0] == "mid"


# ── MCP server ────────────────────────────────────────────────────────────────

def test_mcp_server_builds(db):
    from chokepoint.tools.server import build_mcp_server
    server = build_mcp_server(db)
    assert server is not None


def test_graph_tools_are_callable(db):
    from chokepoint.tools.graph_ops import make_graph_tools
    tools = make_graph_tools(db)
    assert len(tools) == 5
    names = [t.name for t in tools]
    assert "graph_add_node" in names
    assert "graph_add_edge" in names
    assert "graph_get_nodes" in names
    assert "graph_get_edges" in names
    assert "graph_get_scores" in names


# ── Agent definitions ─────────────────────────────────────────────────────────

def test_agent_definitions_have_required_fields():
    from chokepoint.agents import EXPANDER, SCORER, VERIFIER, BRIEF
    from claude_agent_sdk import AgentDefinition

    for name, agent in [("EXPANDER", EXPANDER), ("SCORER", SCORER),
                        ("VERIFIER", VERIFIER), ("BRIEF", BRIEF)]:
        assert isinstance(agent, AgentDefinition), f"{name} is not AgentDefinition"
        assert agent.description, f"{name} missing description"
        assert agent.prompt, f"{name} missing prompt"


def test_expander_has_write_tools():
    from chokepoint.agents import EXPANDER
    tools = EXPANDER.tools or []
    assert "mcp__chokepoint__graph_add_node" in tools
    assert "mcp__chokepoint__graph_add_edge" in tools
    assert "WebSearch" in tools


def test_scorer_has_only_read_tools():
    from chokepoint.agents import SCORER
    tools = SCORER.tools or []
    assert "mcp__chokepoint__graph_get_nodes" in tools
    assert "mcp__chokepoint__graph_add_node" not in tools, "Scorer must be read-only"


def test_verifier_has_web_access():
    from chokepoint.agents import VERIFIER
    tools = VERIFIER.tools or []
    assert "WebSearch" in tools
    assert "WebFetch" in tools


def test_brief_has_only_read_tools():
    from chokepoint.agents import BRIEF
    tools = BRIEF.tools or []
    assert "mcp__chokepoint__graph_add_node" not in tools, "Brief agent must be read-only"
    assert "mcp__chokepoint__graph_get_scores" in tools, "Brief agent needs graph_get_scores"


# ── Graph tool handlers (async, no network) ───────────────────────────────────

@pytest.mark.asyncio
async def test_graph_add_node_tool(db):
    from chokepoint.tools.graph_ops import make_graph_tools
    tools = {t.name: t for t in make_graph_tools(db)}

    result = await tools["graph_add_node"].handler({
        "id": "iivi", "node_type": "company", "name": "II-VI",
        "description": "Optical component maker",
        "source_url": "https://sec.gov/iivi-10k",
        "source_date": "2024-01-01",
    })
    assert result.get("is_error") is not True
    assert len(db.get_nodes()) == 1


@pytest.mark.asyncio
async def test_graph_add_node_tool_rejects_missing_source(db):
    from chokepoint.tools.graph_ops import make_graph_tools
    tools = {t.name: t for t in make_graph_tools(db)}

    result = await tools["graph_add_node"].handler({
        "id": "bad", "node_type": "company", "name": "Bad",
        "description": "No source",
        "source_url": "",
        "source_date": "2024-01-01",
    })
    assert result.get("is_error") is True


@pytest.mark.asyncio
async def test_graph_get_nodes_tool(db):
    from chokepoint.store.models import Node
    from chokepoint.tools.graph_ops import make_graph_tools

    db.add_node(Node(id="n1", type="component", name="InP Substrate",
                     description="Semiconductor substrate",
                     source_url="https://example.com", source_date="2024-01-01"))

    tools = {t.name: t for t in make_graph_tools(db)}
    result = await tools["graph_get_nodes"].handler({})
    text = result["content"][0]["text"]
    data = json.loads(text)
    assert any(n["id"] == "n1" for n in data)


# ── Run tracking ──────────────────────────────────────────────────────────────

def test_create_run_returns_id(db):
    run_id = db.create_run("test seed")
    assert run_id  # non-empty string


def test_phase_not_complete_initially(db):
    run_id = db.create_run("test seed")
    for phase in range(1, 5):
        assert not db.is_phase_complete(run_id, phase)


def test_mark_and_check_phases(db):
    run_id = db.create_run("test seed")
    db.mark_phase_complete(run_id, 1)
    db.mark_phase_complete(run_id, 2)
    assert db.is_phase_complete(run_id, 1)
    assert db.is_phase_complete(run_id, 2)
    assert not db.is_phase_complete(run_id, 3)
    assert not db.is_phase_complete(run_id, 4)


def test_mark_phase4_stores_brief_path(db):
    run_id = db.create_run("test seed")
    db.mark_phase_complete(run_id, 4, brief_path="/some/path/brief.md")
    assert db.get_brief_path(run_id) == "/some/path/brief.md"


def test_list_runs(db):
    run_id = db.create_run("seed A")
    db.mark_phase_complete(run_id, 1)
    db.mark_phase_complete(run_id, 2)
    runs = db.list_runs()
    assert len(runs) == 1
    assert runs[0]["run_id"] == run_id
    assert runs[0]["phases_done"] == {1, 2}


def test_get_latest_incomplete_run(db):
    r1 = db.create_run("seed A")
    db.mark_phase_complete(r1, 1)
    r2 = db.create_run("seed A")
    db.mark_phase_complete(r2, 1)
    db.mark_phase_complete(r2, 2)
    db.mark_phase_complete(r2, 3)
    db.mark_phase_complete(r2, 4)
    # r2 is complete; r1 is not — latest incomplete should be r1
    latest = db.get_latest_incomplete_run(seed="seed A")
    assert latest == r1


def test_get_latest_incomplete_returns_none_when_all_complete(db):
    run_id = db.create_run("seed A")
    for p in range(1, 5):
        db.mark_phase_complete(run_id, p)
    assert db.get_latest_incomplete_run(seed="seed A") is None


# ── Session tracking ──────────────────────────────────────────────────────────

def test_save_and_get_phase_session(db):
    run_id = db.create_run("test seed")
    db.save_phase_session(run_id, 1, "sess-abc-123")
    assert db.get_phase_session(run_id, 1) == "sess-abc-123"


def test_get_phase_session_returns_none_when_absent(db):
    run_id = db.create_run("test seed")
    assert db.get_phase_session(run_id, 1) is None


def test_save_phase_session_overwrites(db):
    run_id = db.create_run("test seed")
    db.save_phase_session(run_id, 1, "old-session")
    db.save_phase_session(run_id, 1, "new-session")
    assert db.get_phase_session(run_id, 1) == "new-session"


def test_session_stored_independently_per_phase(db):
    run_id = db.create_run("test seed")
    db.save_phase_session(run_id, 1, "sess-phase-1")
    db.save_phase_session(run_id, 2, "sess-phase-2")
    assert db.get_phase_session(run_id, 1) == "sess-phase-1"
    assert db.get_phase_session(run_id, 2) == "sess-phase-2"
    assert db.get_phase_session(run_id, 3) is None
