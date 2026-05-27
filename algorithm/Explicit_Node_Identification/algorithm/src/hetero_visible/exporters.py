from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Iterable

import networkx as nx


def ensure_dir(path: str | Path) -> Path:
    output = Path(path)
    output.mkdir(parents=True, exist_ok=True)
    return output


def write_csv(path: str | Path, rows: list[dict[str, Any]]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: str | Path, payload: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def graph_edges_payload(graph: nx.Graph | nx.DiGraph, limit: int = 5000) -> list[dict[str, Any]]:
    rows = []
    for source, target, data in graph.edges(data=True):
        rows.append(
            {
                "source": source,
                "target": target,
                "weight": data.get("weight", 1.0),
                "evidence_count": data.get("evidence_count", 1),
                "relations": "|".join(sorted(data.get("relations", []))),
            }
        )
    rows.sort(key=lambda item: (item["weight"], item["evidence_count"]), reverse=True)
    return rows[:limit]


def node_type_summary(nodes: Iterable[tuple[str, dict[str, Any]]]) -> dict[str, int]:
    summary: dict[str, int] = {}
    for _, attrs in nodes:
        node_type = attrs.get("type", "Unknown")
        summary[node_type] = summary.get(node_type, 0) + 1
    return dict(sorted(summary.items()))

