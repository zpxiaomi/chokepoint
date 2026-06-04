from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from claude_agent_sdk import tool

from ..store import GraphStore
from ..store.models import Edge, Node


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_graph_tools(store: GraphStore) -> list:
    """Return tool definitions bound to a GraphStore instance."""

    @tool(
        "graph_add_node",
        "Add a company, component, material, or process node to the supply chain graph. "
        "REQUIRES a source_url — calls without one will be rejected.",
        {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "Unique identifier (e.g. ticker or slug)"},
                "node_type": {"type": "string", "enum": ["company", "component", "material", "process"]},
                "name": {"type": "string"},
                "description": {"type": "string"},
                "source_url": {"type": "string", "description": "URL of the primary source proving this node exists"},
                "source_date": {"type": "string", "description": "Publication/filing date of the source (YYYY-MM-DD)"},
            },
            "required": ["id", "node_type", "name", "description", "source_url", "source_date"],
        },
    )
    async def graph_add_node(args: dict[str, Any]) -> dict[str, Any]:
        try:
            node = Node(
                id=args["id"],
                type=args["node_type"],
                name=args["name"],
                description=args["description"],
                source_url=args["source_url"],
                source_date=args["source_date"],
            )
            store.add_node(node)
            return {"content": [{"type": "text", "text": f"Node '{node.id}' added. Source: {node.source_url}"}]}
        except Exception as e:
            return {"content": [{"type": "text", "text": str(e)}], "is_error": True}

    @tool(
        "graph_add_edge",
        "Record a supply relationship between two nodes. REQUIRES a source_url backing the claim.",
        {
            "type": "object",
            "properties": {
                "from_id": {"type": "string", "description": "Supplier node id"},
                "to_id": {"type": "string", "description": "Dependent node id"},
                "relationship": {"type": "string", "enum": ["supplies", "depends-on"]},
                "source_url": {"type": "string", "description": "URL proving this supply relationship"},
                "source_date": {"type": "string", "description": "Date of source (YYYY-MM-DD)"},
            },
            "required": ["from_id", "to_id", "relationship", "source_url", "source_date"],
        },
    )
    async def graph_add_edge(args: dict[str, Any]) -> dict[str, Any]:
        try:
            edge = Edge(
                from_id=args["from_id"],
                to_id=args["to_id"],
                relationship=args["relationship"],
                source_url=args["source_url"],
                source_date=args["source_date"],
            )
            store.add_edge(edge)
            return {"content": [{"type": "text", "text": f"Edge {edge.from_id} → {edge.to_id} added. Source: {edge.source_url}"}]}
        except Exception as e:
            return {"content": [{"type": "text", "text": str(e)}], "is_error": True}

    @tool(
        "graph_get_nodes",
        "Return all nodes currently in the supply chain graph as JSON.",
        {"type": "object", "properties": {}},
    )
    async def graph_get_nodes(args: dict[str, Any]) -> dict[str, Any]:
        nodes = store.get_nodes()
        data = [n.model_dump() for n in nodes]
        return {"content": [{"type": "text", "text": json.dumps(data, indent=2)}]}

    @tool(
        "graph_get_edges",
        "Return all supply relationships currently in the graph as JSON.",
        {"type": "object", "properties": {}},
    )
    async def graph_get_edges(args: dict[str, Any]) -> dict[str, Any]:
        edges = store.get_edges()
        data = [e.model_dump() for e in edges]
        return {"content": [{"type": "text", "text": json.dumps(data, indent=2)}]}

    @tool(
        "graph_get_scores",
        "Return all chokepoint scores for nodes in the graph, sorted by composite score descending.",
        {"type": "object", "properties": {}},
    )
    async def graph_get_scores(args: dict[str, Any]) -> dict[str, Any]:
        scores = store.get_scores()
        ranked = sorted(scores, key=lambda s: s.composite_score, reverse=True)
        data = [s.model_dump() for s in ranked]
        return {"content": [{"type": "text", "text": json.dumps(data, indent=2)}]}

    return [graph_add_node, graph_add_edge, graph_get_nodes, graph_get_edges, graph_get_scores]
