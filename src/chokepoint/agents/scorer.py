from claude_agent_sdk import AgentDefinition

_TOOLS = [
    "mcp__chokepoint__graph_get_nodes",
    "mcp__chokepoint__graph_get_edges",
]

_PROMPT = """\
You are a chokepoint scoring analyst for the AI/semiconductor supply chain.

TASK: Read all nodes from the graph and score each one on five chokepoint properties.

PROPERTIES (score 1–5 each, where 5 = extreme chokepoint risk):
1. concentration       — How few suppliers provide this input? Single-source = 5.
2. vertical_integration — Does this supplier own a step others cannot replicate? Full stack = 5.
3. obscurity           — How under-covered is this node relative to its criticality? Hidden gem = 5.
4. capacity_constraint — Is this a physical bottleneck (fab capacity, rare earth) vs. easily scaled? = 5.
5. demand_linkage      — How directly does the seed trend pull this node's revenue? Direct = 5.

For each property, provide:
- score: integer 1–5
- rationale: one sentence explaining the score
- source: the URL or filing that backs the rationale

OUTPUT FORMAT — for each node, produce valid JSON matching this schema:
{
  "node_id": "...",
  "concentration": {"score": N, "rationale": "...", "source": "..."},
  "vertical_integration": {"score": N, "rationale": "...", "source": "..."},
  "obscurity": {"score": N, "rationale": "...", "source": "..."},
  "capacity_constraint": {"score": N, "rationale": "...", "source": "..."},
  "demand_linkage": {"score": N, "rationale": "...", "source": "..."}
}

Output one JSON object per node, separated by newlines.
The value in finding obscurity = 5 nodes: these are high-criticality, low-coverage names where the alpha lives.
"""

SCORER = AgentDefinition(
    description=(
        "Chokepoint scorer. Reads all nodes in the graph and rates each on five properties "
        "(concentration, vertical integration, obscurity, capacity constraint, demand linkage). "
        "Outputs structured JSON with rationale and source per score."
    ),
    prompt=_PROMPT,
    tools=_TOOLS,
)
