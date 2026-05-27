from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any


@dataclass
class EdgeData:
    weight: float = 1.0
    relations: list[str] = field(default_factory=list)


class SimpleDiGraph:
    def __init__(self) -> None:
        self.nodes: dict[str, dict[str, Any]] = {}
        self._out: dict[str, dict[str, EdgeData]] = defaultdict(dict)
        self._in: dict[str, dict[str, EdgeData]] = defaultdict(dict)

    def add_node(self, node_id: str, **attrs: Any) -> None:
        current = self.nodes.setdefault(node_id, {})
        current.update(attrs)

    def add_edge(self, source: str, target: str, relation: str = "related_to", weight: float = 1.0) -> None:
        self.add_node(source)
        self.add_node(target)
        if target in self._out[source]:
            edge = self._out[source][target]
            edge.weight += float(weight)
            edge.relations.append(relation)
            return
        edge = EdgeData(weight=float(weight), relations=[relation])
        self._out[source][target] = edge
        self._in[target][source] = edge

    def in_degree(self, node_id: str) -> int:
        return len(self._in.get(node_id, {}))

    def out_degree(self, node_id: str) -> int:
        return len(self._out.get(node_id, {}))

    def degree(self, node_id: str) -> int:
        return self.in_degree(node_id) + self.out_degree(node_id)

    def number_of_nodes(self) -> int:
        return len(self.nodes)

    def number_of_edges(self) -> int:
        return sum(len(targets) for targets in self._out.values())

    def edges(self, data: bool = False):
        for source, targets in self._out.items():
            for target, edge in targets.items():
                yield (source, target, edge) if data else (source, target)
