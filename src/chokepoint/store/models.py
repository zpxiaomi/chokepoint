from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, field_validator


class Node(BaseModel):
    id: str
    type: Literal["company", "component", "material", "process"]
    name: str
    description: str
    source_url: str
    source_date: str
    fetched_at: str = ""

    @field_validator("source_url")
    @classmethod
    def source_url_nonempty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("source_url is required — no claim without a source")
        return v


class Edge(BaseModel):
    from_id: str
    to_id: str
    relationship: Literal["supplies", "depends-on"]
    source_url: str
    source_date: str
    fetched_at: str = ""

    @field_validator("source_url")
    @classmethod
    def source_url_nonempty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("source_url is required — no claim without a source")
        return v


class PropertyScore(BaseModel):
    score: int
    rationale: str
    source: str


class ChokepointScore(BaseModel):
    node_id: str
    concentration: PropertyScore
    vertical_integration: PropertyScore
    obscurity: PropertyScore
    capacity_constraint: PropertyScore
    demand_linkage: PropertyScore
    composite_score: float = 0.0

    def compute_composite(self) -> float:
        weights = {
            "concentration": 0.25,
            "vertical_integration": 0.20,
            "obscurity": 0.30,
            "capacity_constraint": 0.15,
            "demand_linkage": 0.10,
        }
        total = (
            self.concentration.score * weights["concentration"]
            + self.vertical_integration.score * weights["vertical_integration"]
            + self.obscurity.score * weights["obscurity"]
            + self.capacity_constraint.score * weights["capacity_constraint"]
            + self.demand_linkage.score * weights["demand_linkage"]
        )
        return round(total, 3)


class Brief(BaseModel):
    node_id: str
    ticker: str | None = None
    chain_position: str
    chokepoint_rationale: str
    demand_linkage: str
    disconfirming_evidence: str
    source_links: list[str]
    confidence: Literal["high", "medium", "low"]

    @field_validator("disconfirming_evidence")
    @classmethod
    def bear_case_required(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("disconfirming_evidence is mandatory — every brief needs a bear case")
        return v
