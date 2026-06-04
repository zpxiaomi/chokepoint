# Chokepoint Discovery Agent — Implementation Plan (v1)

A research tool that scans the AI/semiconductor supply chain, surfaces under-watched
**chokepoint candidates**, and hands you grounded, sourced briefs. **You** decide and trade.

## Guiding decisions

- **Output:** ranked chokepoint *candidates* with evidence — not trades, not theses you didn't ask for.
- **Consumer:** you. It's a decision-support tool; a human reads every output before any capital moves.
- **Data:** free/public only — SEC/EDGAR filings, company IR pages, earnings-call transcripts, news, web. No paid feeds in v1.
- **Build:** orchestrate an off-the-shelf API model with tools. No fine-tuning, no RL.

### The core reframe (read this first)

Do **not** build "LLM, go find chokepoints." Unbounded search → confident hallucination, ungrounded.

Instead: **propagate structure from a seed.** You supply a demand signal (a known trend, e.g.
"inference clusters are scaling → interconnect bandwidth strained"). The agent traces the supply
chain *downward* one dependency layer at a time, and at each node scores **chokepoint properties**:

- **Concentration** — few suppliers / single source for this input?
- **Vertical integration** — does this supplier own a step others can't replicate?
- **Obscurity** — is it under-covered relative to its criticality? (the alpha lives here)
- **Capacity constraint** — is it a physical bottleneck (fab, substrate, materials) vs. easily scaled?
- **Demand linkage** — how directly does the seed trend pull this node's revenue?

This turns "discovery" into a checkable graph traversal. Tractable for an LLM; verifiable by you.

---

## Architecture

```
  Seed trends ─> Expander ─> Supply-chain graph ─> Scorer ─> Verifier ─> Ranked briefs
  (you/agent)   (traverse    (nodes = companies/   (chokepoint  (ground every   (human reads)
                 1 layer)      inputs/processes)     properties)  claim in source)
```

- **Seed registry** — a small, maintained list of demand-side AI trends (you seed these; the agent can propose new ones but you approve). This is the entry point that keeps search bounded.
- **Expander** — given a node, uses tools (search, fetch filings, read transcripts) to find its key suppliers/inputs *one layer down*. Outputs candidate child nodes with source citations.
- **Graph store** — nodes (company, component, material, process) and edges (supplies / depends-on), each edge backed by a source. Persists across runs so the map compounds over time.
- **Scorer** — rates each node on the five chokepoint properties, with a one-line justification + source per score. Never a bare number.
- **Verifier** — the load-bearing component. Independently re-checks the top candidates' key claims against primary sources before anything reaches you. Flags unsupported claims rather than passing them through.
- **Brief generator** — for surviving candidates: ticker, where it sits in the chain, why it's a chokepoint (scored), the demand linkage, **disconfirming evidence**, and source links.

Keep these as hard module boundaries so you can swap the model, add paid data, or automate ranking later without a rewrite.

---

## Phase 0 — Tooling + grounding spine

Goal: the agent can fetch and cite primary sources reliably. Nothing intelligent yet.

1. **Source tools** (each returns content **plus** a citable URL/identifier — no claim without a source):
   - Web search + fetch (you have these).
   - SEC/EDGAR: pull 10-K/10-Q/8-K; extract risk factors, customer/supplier concentration, segment revenue. Filings are the richest free chokepoint signal — concentration risk is often stated outright.
   - Earnings-call transcripts (free tiers exist) — management often names bottlenecks directly.
   - Company IR / product pages for who-makes-what.
2. **Graph store** — simple persistent store (SQLite/JSON to start) for nodes, edges, and the source behind each edge.
3. **Citation discipline** — enforce in code: any node, edge, or score the agent produces must carry a source reference, or it's rejected. This is the single most important rule in the system.

**Exit test:** you can ask the agent "who supplies X's optical transceivers?" and get an answer where every link is backed by a fetchable source you can click and confirm.

---

## Phase 1 — Expansion + scoring (the discovery loop)

Goal: from a seed trend, produce a scored supply-chain map.

1. **Expander loop** — ReAct-style: reason about what's one layer down → call tools → record child nodes + sources → repeat to a bounded depth (start shallow, e.g. 2–3 layers). Bound it: depth limit, node budget, stop when nodes get too small/illiquid to trade.
2. **Scorer** — for each node, the five chokepoint properties, each with justification + source. Structured JSON output, strictly parsed.
3. **Ranking** — combine scores into a candidate ranking. Obscurity × criticality × demand-linkage is the asymmetric-bet sweet spot; surface those, not the obvious mega-caps.
4. **Human checkpoint** — you review the map and ranking. Your corrections are logged (they become training data if you ever go the fine-tune route).

**Exit test:** seed a trend you understand well, and check whether the agent's top candidates include the names you'd expect — *and* whether it surfaced any you hadn't considered that survive your scrutiny. That second part is the actual product.

---

## Phase 2 — Verification + briefs (the trust layer)

Goal: outputs you can act on without re-doing all the work yourself.

1. **Independent verifier** — a separate agent pass (different prompt, ideally re-fetching sources) that re-checks the top N candidates' load-bearing claims. Treats the Expander's output as a *hypothesis to falsify*, not fact. Anything it can't ground gets flagged or dropped.
2. **Disconfirming evidence, mandatory** — every brief must include the bear case: who else could supply this, is the "single source" actually dual-sourced, is capacity already being expanded, is the obscurity because it's *bad* not *hidden*. An agent that only argues the bull case is a liability.
3. **Brief format** — ticker, chain position, scored chokepoint rationale, demand linkage, disconfirming evidence, source links, confidence. Short and skimmable; you're the analyst, it's the research assistant.

**Exit test:** for a candidate, the brief gives you everything to make a call in a few minutes, the sources check out, and the bear case is real (not a strawman). You trust it enough to act — or to confidently reject.

---

## Failure modes to design against (specific to this system)

- **Confident hallucination of supply relationships** → the #1 risk. Mitigation: code-enforced citations + independent verifier + your review. Never trust an uncited edge.
- **Stale data presented as current** → supply chains shift (a single-source supplier gets a second source and the thesis dies). Timestamp every source; flag anything old.
- **Bull-only reasoning** → mandatory disconfirming-evidence section.
- **Surfacing the obvious** → if it keeps returning NVIDIA/TSMC, the obscurity score isn't doing its job. The value is the under-watched node, by definition.
- **Over-trusting one run** → it's a hypothesis generator. Treat its output as leads to investigate, not conclusions. (You said you decide and trade — keep it that way.)

---

## What's deliberately NOT in v1

- No trade execution, no position sizing, no capital. Pure research output.
- No fine-tuning/RL. Orchestration + good prompting + tools first. If you later want to train, your logged review corrections from Phase 1–2 are the dataset.
- No paid data. Add it only if free sources prove insufficient for a specific, identified gap.

---

## Sequencing summary

| Phase | Build | Exit test |
|---|---|---|
| 0 | Source tools + graph store + enforced citations | Every supply link is backed by a clickable, correct source |
| 1 | Expander loop + chokepoint scorer + ranking | Top candidates match your priors *and* surface defensible new ones |
| 2 | Independent verifier + briefs with bear case | Briefs are trustworthy enough to act or reject in minutes |

**The one rule:** no claim without a source, and the verifier assumes the discovery is wrong until grounded. The agent's job is to find leads and prove them — not to be believed.

---

## Honest caveat

This mirrors a real, human-run approach (the "chokepoint" supply-chain method visible on X), and
that's the point — it's the synthesis edge an LLM is actually shaped for. But two things to hold:
(1) the genuinely valuable insight often needs *cross-domain* judgment (knowing both the AI stack
**and** who physically makes the parts) that the agent will approximate, not match — your own
background at that intersection is the real edge, with the agent as a force multiplier. (2) These
candidates ride a broad AI-infrastructure rally; an under-watched name going up is not proof the
agent found a chokepoint vs. proof the whole sector rose. Judge the *reasoning*, not the price move.
