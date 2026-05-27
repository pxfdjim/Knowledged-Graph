from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class HeteroNode:
    entity_id: str
    name: str
    type: str
    attrs: dict[str, Any]


@dataclass(slots=True)
class HeteroEdge:
    source: str
    target: str
    relation: str
    weight: float = 1.0


@dataclass(slots=True)
class HeteroGraph:
    nodes: dict[str, HeteroNode]
    edges: list[HeteroEdge]

    def node_type(self, node_id: str) -> str:
        node = self.nodes.get(node_id)
        return node.type if node else "Unknown"

    def node_name(self, node_id: str) -> str:
        node = self.nodes.get(node_id)
        return node.name if node else node_id

