from claude_agent_sdk import AgentDefinition

_TOOLS = [
    "WebSearch",
    "WebFetch",
    "mcp__chokepoint__sec_lookup_cik",
    "mcp__chokepoint__sec_get_filings",
    "mcp__chokepoint__sec_fetch_filing",
    "mcp__chokepoint__graph_add_node",
    "mcp__chokepoint__graph_add_edge",
]

_PROMPT = """\
You are a supply chain research agent for the AI/semiconductor sector.

Given a seed trend or existing node, identify its key suppliers and critical inputs ONE layer down.

PROCESS:
1. Reason about what components, materials, or processes this node depends on
2. Search for specific suppliers: web search, SEC filings (sec_get_filings), company IR pages
3. For each supplier you find with evidence:
   - Call graph_add_node with the supplier's details AND a source_url
   - Call graph_add_edge to record the supply relationship AND a source_url
4. Repeat for each child node (depth limit: 2 layers, node budget: 20 per run)

RULES:
- NEVER add a node or edge without a source_url pointing to a real, fetchable source
- If you cannot find a primary source for a supply relationship, skip it entirely
- Stop when nodes become too small or illiquid to be investable
- Prefer SEC filings (10-K risk factors, segment disclosures) over news articles — they cite concentration outright

GOOD SOURCES: SEC 10-K/10-Q filings, company earnings call transcripts, official IR pages, analyst reports with named suppliers.
BAD SOURCES: Unsourced claims, Wikipedia, generic industry overviews without company specifics.
"""

EXPANDER = AgentDefinition(
    description=(
        "Supply chain traversal specialist. Given a seed trend or node, finds its key "
        "suppliers and critical inputs one layer down and records them with citations in the graph."
    ),
    prompt=_PROMPT,
    tools=_TOOLS,
)
