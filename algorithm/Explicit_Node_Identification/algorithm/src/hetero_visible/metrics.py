from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import networkx as nx


@dataclass(slots=True)
class MetricConfig:
    pagerank_alpha: float = 0.85
    pagerank_max_iter: int = 200
    pagerank_tol: float = 1.0e-8
    betweenness_sample_size: int = 256
    top_k: int = 50


def compute_projection_metrics(graph: nx.Graph | nx.DiGraph, config: MetricConfig) -> list[dict[str, Any]]:
    if graph.number_of_nodes() == 0:
        return []

    _attach_distance_from_weight(graph)
    pagerank = nx.pagerank(
        graph,
        alpha=config.pagerank_alpha,
        max_iter=config.pagerank_max_iter,
        tol=config.pagerank_tol,
        weight="weight",
    )
    degree = dict(graph.degree(weight="weight"))
    betweenness = _betweenness(graph, config.betweenness_sample_size)
    k_core = _core_number(graph)

    rows: list[dict[str, Any]] = []
    for node_id, attrs in graph.nodes(data=True):
        rows.append(
            {
                "entity_id": node_id,
                "name": attrs.get("name", node_id),
                "type": attrs.get("type", "Unknown"),
                "pagerank": pagerank.get(node_id, 0.0),
                "degree": degree.get(node_id, 0.0),
                "betweenness": betweenness.get(node_id, 0.0),
                "k_core": k_core.get(node_id, 0),
            }
        )
    rows.sort(key=lambda item: (item["pagerank"], item["degree"], item["betweenness"]), reverse=True)
    for rank, row in enumerate(rows, start=1):
        row["pagerank_rank"] = rank
    return rows


def _betweenness(graph: nx.Graph | nx.DiGraph, sample_size: int) -> dict[str, float]:
    if graph.number_of_nodes() <= sample_size:
        return nx.betweenness_centrality(graph, weight="distance", normalized=True)
    return nx.betweenness_centrality(
        graph,
        k=sample_size,
        weight="distance",
        normalized=True,
        seed=42,
    )


def _core_number(graph: nx.Graph | nx.DiGraph) -> dict[str, int]:
    simple = nx.Graph(graph)
    simple.remove_edges_from(nx.selfloop_edges(simple))
    if simple.number_of_nodes() == 0 or simple.number_of_edges() == 0:
        return {node: 0 for node in graph.nodes()}
    return nx.core_number(simple)


def _attach_distance_from_weight(graph: nx.Graph | nx.DiGraph) -> None:
    for _, _, data in graph.edges(data=True):
        weight = float(data.get("weight", 1.0) or 1.0)
        data["distance"] = 1.0 / max(weight, 1.0e-12)
