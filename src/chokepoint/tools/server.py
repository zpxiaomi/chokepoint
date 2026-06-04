from __future__ import annotations

from claude_agent_sdk import create_sdk_mcp_server

from ..store import GraphStore
from .graph_ops import make_graph_tools
from .sec import sec_fetch_filing, sec_get_filings, sec_lookup_cik


def build_mcp_server(store: GraphStore):
    graph_tools = make_graph_tools(store)
    return create_sdk_mcp_server(
        name="chokepoint",
        version="0.1.0",
        tools=[sec_lookup_cik, sec_get_filings, sec_fetch_filing, *graph_tools],
    )
