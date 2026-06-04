# Chokepoint Discovery Agent

A supply-chain research tool for the AI/semiconductor sector. Given a demand-side seed trend, it traverses the supply chain downward, scores each node on five chokepoint properties, verifies claims against primary sources, and produces grounded investment research briefs.

## The one rule

**No claim without a source.** `source_url` is enforced in code (Pydantic validators), not just in prompts. `graph_add_node` and `graph_add_edge` raise `ValidationError` if `source_url` is empty. Never weaken this check.

## Architecture

Four pipeline phases, each a separate `query()` call in `orchestrator.py`. Data flows through SQLite (`data/graph.db`), not through session state. Keep these as hard module boundaries.

```
seed trend → Expander → Scorer → Verifier → Brief generator → stdout
               ↓          ↓         ↓             ↓
            graph.db   graph.db  graph.db      graph.db
          (nodes/edges) (scores) (verified)    (briefs)
```

## Project layout

```
src/chokepoint/
  store/
    models.py       — Pydantic models: Node, Edge, ChokepointScore, Brief
    graph.py        — SQLite GraphStore (add/get nodes, edges, scores, briefs)
  tools/
    sec.py          — @tool: sec_lookup_cik, sec_get_filings, sec_fetch_filing
    graph_ops.py    — @tool: graph_add_node, graph_add_edge, graph_get_nodes,
                             graph_get_edges, graph_get_scores
    server.py       — build_mcp_server(store) → McpSdkServerConfig
  agents/
    expander.py     — EXPANDER: traverses supply chain, writes to graph
    scorer.py       — SCORER: rates nodes on 5 properties, outputs JSON
    verifier.py     — VERIFIER: re-checks claims, treats them as hypotheses
    brief.py        — BRIEF: produces final brief with mandatory bear case
  orchestrator.py   — run_pipeline(seed, db_path): 4-phase pipeline runner
  main.py           — CLI entry point
seeds.json          — user-maintained seed trends registry
tests/
  test_skeleton.py  — 22 unit tests (no network, no API)
```

## Development commands

```bash
uv sync --group dev      # install all deps including pytest
uv run pytest tests/ -v  # run tests (must all pass before any commit)
uv run python -m chokepoint --seed "..."  # run the full pipeline
```

Briefs are written to `data/briefs/YYYY-MM-DD_HHMMSS.md`. The CLI prints the path on completion.

## SDK patterns used

**Custom tools** — defined with `@tool(name, description, schema)` decorator, bundled with `create_sdk_mcp_server`. Tool name format in `allowed_tools`: `mcp__chokepoint__<tool_name>`.

**Subagents** — each pipeline phase dispatches via `agents={name: AgentDefinition(...)}` in `ClaudeAgentOptions`. The outer `query()` call uses `tools=[]` (strips built-ins from outer context) + `allowed_tools=["Agent"]`.

**Error handling** — `_run_subagent` checks `message.is_error` on `ResultMessage` and raises `RuntimeError` if a phase fails.

## Adding a new phase or agent

1. Add an `AgentDefinition` in `src/chokepoint/agents/<name>.py` with `description`, `prompt`, and `tools`
2. Export it from `src/chokepoint/agents/__init__.py`
3. If it needs new data access, add an `@tool` to `graph_ops.py` and include it in `make_graph_tools()`
4. Add the tool to the agent's `tools` list using the `mcp__chokepoint__<tool_name>` prefix
5. Call `_run_subagent(name, AGENT, prompt, server)` in `orchestrator.py`
6. Add tests in `test_skeleton.py` covering the new tool and agent tool-list invariants

## Adding new data sources

SEC tools live in `src/chokepoint/tools/sec.py`. Each tool must:
- Use `User-Agent: chokepoint-agent/0.1` header (SEC rate limit compliance)
- Return the source URL in the response text so the agent can cite it
- Return `{"is_error": True, ...}` on failure (keeps the agent loop alive)

New source tools go in the same file or a new file in `tools/`, then get added to `build_mcp_server()` in `server.py`.

## Chokepoint scoring properties

Scored 1–5 (5 = extreme chokepoint risk). Obscurity × criticality × demand-linkage is the asymmetric-bet signal.

| Property | What it measures |
|---|---|
| concentration | Few suppliers / single source |
| vertical_integration | Owns a step others can't replicate |
| obscurity | Under-covered relative to criticality |
| capacity_constraint | Physical bottleneck vs. easily scaled |
| demand_linkage | How directly seed trend pulls this node's revenue |

## What's deliberately out of scope (v1)

- No trade execution, position sizing, or price targets
- No paid data sources — free/public only (SEC EDGAR, web, IR pages)
- No fine-tuning — orchestration + prompts + tools only
- The brief agent never writes to the graph; it only reads
