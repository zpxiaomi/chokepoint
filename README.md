# Chokepoint Discovery Agent

A research tool that scans the AI/semiconductor supply chain, surfaces under-watched **chokepoint candidates**, and produces grounded, sourced investment briefs. You decide and trade — this is the research assistant.

> Built on the [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview) (Python).

---

## What it does

You give it a demand-side trend (e.g. *"inference clusters scaling → interconnect bandwidth strained"*). It:

1. **Expands** the supply chain downward, one layer at a time, recording every supplier relationship with a primary source citation
2. **Scores** each node on five chokepoint properties (concentration, vertical integration, obscurity, capacity constraint, demand linkage)
3. **Verifies** the top candidates independently — treating all claims as hypotheses to falsify
4. **Produces briefs** with a mandatory bear case for each surviving candidate

The key constraint: **no claim without a source.** Citation is enforced in code, not just in prompts.

---

## Quickstart

**Requirements:** Python 3.13+, [uv](https://docs.astral.sh/uv/), an Anthropic API key.

```bash
# 1. Install dependencies
uv sync

# 2. Set your API key
cp .env.example .env
# edit .env and add: ANTHROPIC_API_KEY=sk-ant-...

# 3. Run the pipeline
uv run python -m chokepoint --seed "inference clusters scaling → interconnect bandwidth strained"
```

Briefs are written to `data/briefs/YYYY-MM-DD_HHMMSS.md` — one Markdown file per run, ready to open in any editor. The supply chain graph is persisted to `data/graph.db` and compounds across runs on the same seed.

---

## Pipeline

```
seed trend
    │
    ▼
Expander ──────► graph.db (nodes + edges, each with a source URL)
    │
    ▼
Scorer ─────────► graph.db (chokepoint scores per node)
    │
    ▼
Verifier ───────► flags unsupported / stale claims
    │
    ▼
Brief generator ► stdout (ticker, rationale, bear case, sources)
```

Each stage is an independent Claude agent with its own system prompt and restricted tool access. Data flows through SQLite — stages don't share context windows.

---

## Seed trends

Seeds live in `seeds.json`. Add your own:

```json
{
  "seeds": [
    {
      "id": "my-seed",
      "description": "Inference clusters scaling → interconnect bandwidth strained",
      "notes": "Look for transceiver, laser, and substrate suppliers"
    }
  ]
}
```

Pass any free-text string to `--seed`. The JSON file is just for tracking the ones you've seeded.

---

## CLI options

```
uv run python -m chokepoint --seed "..." [--db data/graph.db]

  --seed   Demand-side trend to start from (required)
  --db     Path to graph store SQLite file (default: data/graph.db)
```

---

## Chokepoint scoring

Each node is rated 1–5 on five properties. Every score requires a one-line rationale and a source citation.

| Property | What it measures | Why it matters |
|---|---|---|
| **concentration** | Few suppliers / single source | Supply disruption risk |
| **vertical_integration** | Owns a step others can't replicate | Structural moat |
| **obscurity** | Under-covered relative to criticality | Where the alpha lives |
| **capacity_constraint** | Physical bottleneck vs. easily scaled | Pricing power |
| **demand_linkage** | How directly the seed trend pulls revenue | Exposure quality |

Composite score weights obscurity heavily — the value is the under-watched node, by definition.

---

## Project structure

```
src/chokepoint/
├── store/
│   ├── models.py       Pydantic models with citation enforcement
│   └── graph.py        SQLite graph store
├── tools/
│   ├── sec.py          SEC EDGAR tools (CIK lookup, filings, text extraction)
│   ├── graph_ops.py    Graph read/write tools (citation-enforced writes)
│   └── server.py       MCP server bundler
├── agents/
│   ├── expander.py     Supply chain traversal
│   ├── scorer.py       Chokepoint scoring
│   ├── verifier.py     Independent claim verification
│   └── brief.py        Brief generation
├── orchestrator.py     4-phase pipeline runner
└── main.py             CLI entry point
```

---

## Data sources (v1 — free/public only)

| Source | Used for |
|---|---|
| SEC EDGAR API (`data.sec.gov`) | 10-K/10-Q filings — supplier concentration, risk factors, segment revenue |
| Web search + fetch | Earnings transcripts, company IR pages, news |

SEC filings are the richest signal — supplier concentration and single-source risks are often stated outright in the Risk Factors section.

---

## Development

```bash
uv sync --group dev        # install pytest
uv run pytest tests/ -v    # 22 unit tests, no network required
```

Tests cover: citation enforcement, graph store operations, MCP server construction, agent tool-list invariants, and async tool handlers.

### Adding a new data source

1. Add `@tool`-decorated async functions to `src/chokepoint/tools/sec.py` (or a new file)
2. Register them in `build_mcp_server()` in `tools/server.py`
3. Add the tool names to the relevant agent's `tools` list in `agents/`

### Adding a new pipeline stage

1. Create `src/chokepoint/agents/<name>.py` with an `AgentDefinition`
2. Export it from `agents/__init__.py`
3. Call `_run_subagent(name, AGENT, prompt, server)` in `orchestrator.py`

---

## Roadmap

| Phase | What | Status |
|---|---|---|
| **0** | Source tools + graph store + citation enforcement | ✅ skeleton complete |
| **1** | Expander loop + chokepoint scorer + ranking | prompts need tuning |
| **2** | Independent verifier + briefs with bear case | prompts need tuning |

Phase 0 exit test: *"who supplies X's optical transceivers?"* → every link in `graph.db` has a clickable, correct source URL.

---

## Design decisions

**Why Python-level orchestration instead of one big agent?**
Hard module boundaries make each stage independently testable and swappable. The verifier needs a clean context so it can genuinely falsify the expander's output — shared context would contaminate it.

**Why SQLite instead of in-memory state?**
The graph compounds over time. Re-running a seed builds on previous runs rather than starting from scratch. You can also inspect `data/graph.db` directly between runs.

**Why no paid data in v1?**
Free sources (SEC EDGAR, web) are sufficient to validate the approach. Add paid feeds only when a specific, identified gap makes them necessary.

---

## Caveats

- The genuinely valuable insight often needs cross-domain judgment (knowing both the AI stack *and* who physically makes the parts) that the agent approximates, not matches. Your own domain knowledge is the real edge; this is a force multiplier.
- Candidates riding a broad AI infrastructure rally is not proof the agent found a chokepoint. Judge the *reasoning*, not the price move.
- Treat every output as a lead to investigate, not a conclusion.
