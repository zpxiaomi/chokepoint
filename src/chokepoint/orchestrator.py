from __future__ import annotations

import json
from pathlib import Path

from collections.abc import Callable

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    SystemMessage,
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
    resume_session: str | None = None,
    on_session_id: Callable[[str], None] | None = None,
) -> str:
    """Run a pipeline phase directly using the agent's system prompt.

    Uses system_prompt + allowed_tools from the AgentDefinition so the phase
    runs without an outer wrapper agent that might intercept tool calls.
    Captures session_id immediately on init for mid-phase resume support.
    Falls back to a fresh start if the session has expired.
    """
    if resume_session:
        _log(agent_name, f"↩ resuming session {resume_session[:16]}…")

    result = ""
    try:
        async for message in query(
            prompt=prompt,
            options=ClaudeAgentOptions(
                system_prompt=agent_def.prompt,
                tools=[],
                allowed_tools=agent_def.tools or [],
                mcp_servers={"chokepoint": server},
                permission_mode="bypassPermissions",
                resume=resume_session,
            ),
        ):
            if isinstance(message, SystemMessage) and message.subtype == "init":
                sid = message.data.get("session_id")
                if sid and on_session_id:
                    on_session_id(sid)
            elif isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, ToolUseBlock):
                        key_input = _summarise_tool_input(block.name, block.input)
                        _log(agent_name, f"→ {block.name}({key_input})")
                    elif isinstance(block, TextBlock) and block.text.strip():
                        first_line = block.text.strip().splitlines()[0][:120]
                        _log(agent_name, first_line)
            elif isinstance(message, ResultMessage):
                if message.is_error:
                    raise RuntimeError(f"[{agent_name}] phase failed: {message.result}")
                result = message.result or ""
    except Exception as e:
        if resume_session and _is_session_error(e):
            _log(agent_name, "Session expired — starting fresh")
            return await _run_subagent(
                agent_name, agent_def, prompt, server,
                on_session_id=on_session_id,
            )
        raise
    return result


def _is_session_error(e: Exception) -> bool:
    msg = str(e).lower()
    return any(k in msg for k in ("session", "not found", "expired", "invalid"))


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


async def run_pipeline(
    seed: str,
    db_path: str = "data/graph.db",
    run_id: str | None = None,
) -> Path | None:
    store = GraphStore(db_path)
    server = build_mcp_server(store)

    if run_id is None:
        run_id = store.create_run(seed)
        print(f"  Run ID: {run_id}")
    else:
        print(f"  Resuming run: {run_id}")
        # Clear any stale sessions for incomplete phases. Session IDs are only
        # safe to resume within the same process (in-process interruption).
        # Across restarts the old session context is stale and causes hangs.
        for phase in range(1, 5):
            if not store.is_phase_complete(run_id, phase):
                store.clear_phase_session(run_id, phase)

    def _session_saver(phase: int) -> Callable[[str], None]:
        return lambda sid: store.save_phase_session(run_id, phase, sid)

    # ── Phase 1: Expand ───────────────────────────────────────────────────────
    if store.is_phase_complete(run_id, 1):
        nodes = store.get_nodes()
        print(f"[Phase 1] Skipping — already complete ({len(nodes)} nodes in graph)")
    else:
        print(f"[Phase 1] Expanding supply chain for: {seed}")
        await _run_subagent(
            "expander", EXPANDER,
            f"Expand the supply chain for this seed trend: {seed}",
            server,
            resume_session=store.get_phase_session(run_id, 1),
            on_session_id=_session_saver(1),
        )
        nodes = store.get_nodes()
        print(f"  → {len(nodes)} nodes discovered")
        if not nodes:
            print("  No nodes found. Check that WebSearch/WebFetch are available and the seed is specific.")
            return None
        store.mark_phase_complete(run_id, 1)

    # ── Phase 2: Score ────────────────────────────────────────────────────────
    if store.is_phase_complete(run_id, 2):
        scores = store.get_scores()
        print(f"[Phase 2] Skipping — already complete ({len(scores)} nodes scored)")
    else:
        print("[Phase 2] Scoring nodes on chokepoint properties")
        score_text = await _run_subagent(
            "scorer", SCORER,
            "Score all nodes in the graph on the five chokepoint properties. Output JSON.",
            server,
            resume_session=store.get_phase_session(run_id, 2),
            on_session_id=_session_saver(2),
        )
        scores = _parse_scores(score_text, store)
        print(f"  → {len(scores)} nodes scored")
        if not scores:
            print("  No scores found in output. Printing raw scorer output for debugging:")
            print(score_text[:2000])
            return None
        store.mark_phase_complete(run_id, 2)

    # ── Phase 3: Verify ───────────────────────────────────────────────────────
    top = store.get_top_candidates(n=5)
    if store.is_phase_complete(run_id, 3):
        print(f"[Phase 3] Skipping — already complete ({len(top)} candidates verified)")
    else:
        print(f"[Phase 3] Verifying top {len(top)} candidates: {[t[0] for t in top]}")
        top_summary = json.dumps([{"node_id": t[0], "composite_score": t[1]} for t in top])
        await _run_subagent(
            "verifier", VERIFIER,
            f"Verify these top candidates from the graph: {top_summary}",
            server,
            resume_session=store.get_phase_session(run_id, 3),
            on_session_id=_session_saver(3),
        )
        store.mark_phase_complete(run_id, 3)

    # ── Phase 4: Brief ────────────────────────────────────────────────────────
    if store.is_phase_complete(run_id, 4):
        existing = store.get_brief_path(run_id)
        print(f"[Phase 4] Skipping — briefs already written to: {existing}")
        return Path(existing) if existing else None

    print("[Phase 4] Generating investment briefs")
    brief_text = await _run_subagent(
        "brief", BRIEF,
        "Generate investment briefs for all verified chokepoint candidates in the graph.",
        server,
        resume_session=store.get_phase_session(run_id, 4),
        on_session_id=_session_saver(4),
    )
    out_path = _write_brief(run_id, seed, brief_text, db_path)
    store.mark_phase_complete(run_id, 4, brief_path=str(out_path))
    print(f"  → {out_path}")
    return out_path


def _write_brief(run_id: str, seed: str, brief_text: str, db_path: str) -> Path:
    out_dir = Path(db_path).parent / "briefs"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{run_id}.md"
    header = f"# Chokepoint Briefs\n\n**Seed:** {seed}  \n**Run:** {run_id}\n\n---\n\n"
    out_path.write_text(header + brief_text, encoding="utf-8")
    return out_path
