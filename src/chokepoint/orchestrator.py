from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
    query,
)

from .agents import BRIEF, EXPANDER, SCORER, VERIFIER
from .store import ChokepointScore, GraphStore, PropertyScore
from .tools import build_mcp_server

def _log(agent_name: str, msg: str) -> None:
    print(f"  [{agent_name}] {msg}", flush=True)


async def _run_subagent(
    agent_name: str,
    agent_def,
    prompt: str,
    server,
) -> str:
    """Run a single pipeline phase by delegating to a named subagent."""
    result = ""
    async for message in query(
        prompt=f"Use the {agent_name} agent to: {prompt}",
        options=ClaudeAgentOptions(
            tools=[],                    # strip default built-ins from outer context
            allowed_tools=["Agent"],
            mcp_servers={"chokepoint": server},
            agents={agent_name: agent_def},
            permission_mode="bypassPermissions",
        ),
    ):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, ToolUseBlock):
                    # show tool name + first meaningful input field
                    key_input = _summarise_tool_input(block.name, block.input)
                    _log(agent_name, f"→ {block.name}({key_input})")
                elif isinstance(block, TextBlock) and block.text.strip():
                    # show first line of reasoning so user knows Claude is thinking
                    first_line = block.text.strip().splitlines()[0][:120]
                    _log(agent_name, first_line)
        elif isinstance(message, ResultMessage):
            if message.is_error:
                raise RuntimeError(f"[{agent_name}] phase failed: {message.result}")
            result = message.result or ""
    return result


def _summarise_tool_input(_tool_name: str, inp: dict) -> str:
    """Return a short human-readable summary of the most useful input field."""
    priority = ["id", "ticker", "cik", "url", "from_id", "node_id", "query"]
    for key in priority:
        if key in inp:
            val = str(inp[key])[:60]
            return f"{key}={val!r}"
    # fall back to first key
    if inp:
        k, v = next(iter(inp.items()))
        return f"{k}={str(v)[:60]!r}"
    return ""


def _parse_scores(text: str, store: GraphStore) -> list[ChokepointScore]:
    """Extract JSON score objects from scorer output and persist them."""
    scores: list[ChokepointScore] = []
    depth = 0
    buf = ""
    for ch in text:
        if ch == "{":
            depth += 1
        if depth > 0:
            buf += ch
        if ch == "}" and depth > 0:
            depth -= 1
            if depth == 0:
                try:
                    raw = json.loads(buf)
                    score = ChokepointScore(
                        node_id=raw["node_id"],
                        concentration=PropertyScore(**raw["concentration"]),
                        vertical_integration=PropertyScore(**raw["vertical_integration"]),
                        obscurity=PropertyScore(**raw["obscurity"]),
                        capacity_constraint=PropertyScore(**raw["capacity_constraint"]),
                        demand_linkage=PropertyScore(**raw["demand_linkage"]),
                    )
                    score.composite_score = score.compute_composite()
                    store.add_score(score)
                    scores.append(score)
                except Exception:
                    pass
                buf = ""
    return scores


async def run_pipeline(seed: str, db_path: str = "data/graph.db") -> Path | None:
    store = GraphStore(db_path)
    server = build_mcp_server(store)

    print(f"[Phase 1] Expanding supply chain for: {seed}")
    await _run_subagent(
        "expander", EXPANDER,
        f"Expand the supply chain for this seed trend: {seed}",
        server,
    )
    nodes = store.get_nodes()
    print(f"  → {len(nodes)} nodes discovered")

    if not nodes:
        print("  No nodes found. Check that WebSearch/WebFetch are available and the seed is specific.")
        return None

    print("[Phase 2] Scoring nodes on chokepoint properties")
    score_text = await _run_subagent(
        "scorer", SCORER,
        "Score all nodes in the graph on the five chokepoint properties. Output JSON.",
        server,
    )
    scores = _parse_scores(score_text, store)
    print(f"  → {len(scores)} nodes scored")

    top = store.get_top_candidates(n=5)
    if not top:
        print("  No scores found in output. Printing raw scorer output for debugging:")
        print(score_text[:2000])
        return None

    print(f"[Phase 3] Verifying top {len(top)} candidates: {[t[0] for t in top]}")
    top_summary = json.dumps([{"node_id": t[0], "composite_score": t[1]} for t in top])
    await _run_subagent(
        "verifier", VERIFIER,
        f"Verify these top candidates from the graph: {top_summary}",
        server,
    )

    print("[Phase 4] Generating investment briefs")
    brief_text = await _run_subagent(
        "brief", BRIEF,
        "Generate investment briefs for all verified chokepoint candidates in the graph.",
        server,
    )

    out_path = _write_brief(seed, brief_text, db_path)
    print(f"  → {out_path}")
    return out_path


def _write_brief(seed: str, brief_text: str, db_path: str) -> Path:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S")
    out_dir = Path(db_path).parent / "briefs"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{ts}.md"
    header = f"# Chokepoint Briefs\n\n**Seed:** {seed}  \n**Generated:** {ts} UTC\n\n---\n\n"
    out_path.write_text(header + brief_text, encoding="utf-8")
    return out_path
