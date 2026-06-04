# Chokepoint Discovery Agent

A research tool that scans the AI/semiconductor supply chain, surfaces under-watched **chokepoint candidates**, and produces grounded, sourced investment briefs. You decide and trade — this is the research assistant.

> Built on the [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview) (Python).

---

## Background & Inspiration

This project is a direct attempt to systematize a methodology pioneered by an anonymous trader known as **Serenity**.

Serenity started on Reddit's WallStreetBets posting high-conviction supply chain research, got banned after a detailed thesis on AXT Inc. ($AXTI), and moved to X — arriving just as the new AI cycle was taking off with NVIDIA as the poster child. His following grew from ~50K to 470K+. He describes himself as a former WSB trader, AI/semiconductor supply chain analyst, and former AI research scientist, with research cited by Reuters.

His methodology is the **Chokepoint theory**: reverse-engineer entire AI supply chains, find the critical bottlenecks that nobody is watching, then construct asymmetric trades around them before institutional money rotates in.

The core insight: **GPUs are the obvious first bottleneck — but once everybody knows about it, the edge is gone.** As GPU proliferation accelerates and data centers densify, real strain shifts to the next-order constraints: moving bits between servers, racks, and chips. That's where Serenity hunts — optical networking, advanced packaging, HBM memory, compound semiconductor materials, photonics. Names like $AXTI, $AAOI, $SIVE, Micron — suppliers that are highly vertically integrated, physically constrained, and almost invisible to the generalist investor.

The asymmetric bet signal is **obscurity × criticality × demand linkage**: find something critical to the AI stack that almost nobody is covering yet, and you have pricing power before the crowd arrives.

This tool attempts to automate that discovery process: given a demand-side seed trend, it traverses the supply chain downward, scores each supplier node on those same properties, verifies claims against primary sources, and produces a research brief. The agent approximates what a Serenity-style analyst does manually — your domain judgment remains the real edge.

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
uv run python -m chokepoint --resume [RUN_ID]
uv run python -m chokepoint --list-runs

  --seed        Demand-side trend to start from
  --resume      Resume an interrupted run. Omit RUN_ID to resume the latest incomplete run.
  --list-runs   Show all runs with their phase completion status
  --db          Path to graph store SQLite file (default: data/graph.db)
```

---

## Resuming interrupted runs

Long pipeline runs (30–60 min, depending on seed complexity) can be interrupted mid-way. The pipeline persists its state to `data/graph.db` after each completed phase, so you can resume exactly where it stopped.

```bash
# Resume the most recent incomplete run
uv run python -m chokepoint --resume

# Resume a specific run by ID
uv run python -m chokepoint --resume 2026-06-04_134857_440438

# See which runs are in progress and how far they got
uv run python -m chokepoint --list-runs
```

How it works: each phase (Expander, Scorer, Verifier, Brief) is marked complete in the database once it finishes. On resume, completed phases are skipped and the pipeline picks up from the first incomplete phase. Stale SDK session IDs from a previous process are cleared on restart to prevent hangs — the phase reruns from its beginning, but already-written graph data is preserved.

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

## Example output

Seed: *"inference clusters scaling → interconnect bandwidth strained"*

The pipeline surfaces 18 supply chain nodes, scores all of them, verifies the top candidates against SEC filings, and produces a brief ordered by chokepoint strength. Below is the opening of a real run (`data/briefs/2026-06-04_134857_440438.md`):

---

> **Coherent Corp. (COHR)** — Tier-2/3 vertically integrated supplier: InP substrate → EML/DFB laser die → finished 800G/1.6T datacom transceiver. **Confidence: high.**
>
> Coherent spans the full optical stack from indium-phosphide substrate to laser die to transceiver, a depth rivals cannot easily replicate (vertical integration 5). Indium phosphide is a strategic compound-semiconductor substrate drawn from limited sources of supply and is a physical upstream bottleneck (concentration 5, capacity 5). EML/DFB laser dies are supplied by very few qualified InP vendors and are explicitly capacity-constrained.
>
> **Bear case:** Linear-drive pluggable optics (LPO) and co-packaged optics (CPO) could reduce DSP/laser content per port, and silicon-photonics designs modulate externally with fewer EML dies per module. Lumentum and several Asian vendors also make qualified InP lasers, so Coherent is not sole-source. InP wafer capacity is being expanded by multiple substrate makers, which could ease the bottleneck the thesis depends on.
>
> *Source: Coherent 10-K (SEC EDGAR)*

---

Subsequent entries cover LITE, TSM, MRVL, AVGO, NVDA, FN, APH — each with chain position, chokepoint rationale, demand linkage, mandatory disconfirming evidence, and primary source citations. Nodes that score too low as system integrators (Arista: composite 1.90) are explicitly screened out with a reason.

**Cost:** one full pipeline run on the above seed cost approximately **€3.19** in Anthropic API usage (Claude Sonnet 4.6).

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
