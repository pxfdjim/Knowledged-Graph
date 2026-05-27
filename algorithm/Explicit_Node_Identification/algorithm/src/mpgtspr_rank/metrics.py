from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import sparse

from .graph import SimpleDiGraph


@dataclass(slots=True)
class MatrixPGTSPRConfig:
    pagerank_alpha: float = 0.85
    pagerank_max_iter: int = 200
    pagerank_tol: float = 1.0e-8
    teleport_blend_beta: float = 0.35
    top_k: int = 20
    projection_weight_person: float = 3.0
    projection_weight_event: float = 3.0
    projection_weight_topic: float = 3.0
    projection_weight_core: float = 1.0
    transition_lambda: float = 1.75
    core_blend_gamma: float = 0.50
    same_type_bonus: float = 0.20


TYPE_PRIOR_WEIGHTS = {
    "Person": 1.0,
    "Event": 1.0,
    "Topic": 1.0,
    "Organization": 0.45,
    "Location": 0.35,
    "Task": 0.35,
    "Email": 0.08,
    "Thread": 0.06,
    "Time": 0.05,
    "Unknown": 0.03,
}


def build_graph(nodes: list[dict], edges: list[dict]) -> SimpleDiGraph:
    graph = SimpleDiGraph()
    for row in nodes:
        graph.add_node(str(row["entity_id"]), name=row.get("name", row["entity_id"]), type=row.get("type", "Unknown"))
    for row in edges:
        graph.add_edge(
            str(row["source"]),
            str(row["target"]),
            relation=str(row.get("type", row.get("relation", "related_to"))),
            weight=float(row.get("weight", 1.0) or 1.0),
        )
    return graph


def compute_matrix_pgtspr(
    graph: SimpleDiGraph,
    projection_scores: dict[str, dict[str, float]],
    config: MatrixPGTSPRConfig | None = None,
) -> tuple[list[dict], list[dict]]:
    config = config or MatrixPGTSPRConfig()
    node_ids = list(graph.nodes.keys())
    node_index = {node_id: idx for idx, node_id in enumerate(node_ids)}
    node_types = {node_id: graph.nodes[node_id].get("type", "Unknown") for node_id in node_ids}

    type_prior_dict = _normalize_dict(_type_prior(graph))
    space_priors = _normalize_space_priors(projection_scores)
    projection_prior_dict = _normalize_dict(
        _projection_prior(
            node_ids=node_ids,
            space_priors=space_priors,
            w_person=config.projection_weight_person,
            w_event=config.projection_weight_event,
            w_topic=config.projection_weight_topic,
            w_core=config.projection_weight_core,
        )
    )
    teleport_prior_dict = _normalize_dict(
        {
            node_id: (1.0 - config.teleport_blend_beta) * type_prior_dict.get(node_id, 0.0)
            + config.teleport_blend_beta * projection_prior_dict.get(node_id, 0.0)
            for node_id in node_ids
        }
    )

    type_prior = np.array([type_prior_dict[node_id] for node_id in node_ids], dtype=np.float64)
    projection_prior = np.array([projection_prior_dict[node_id] for node_id in node_ids], dtype=np.float64)
    teleport_prior = np.array([teleport_prior_dict[node_id] for node_id in node_ids], dtype=np.float64)

    transition_matrix, edge_rows, weighted_out_degree = _build_transition_matrix(
        graph=graph,
        node_ids=node_ids,
        node_index=node_index,
        node_types=node_types,
        projection_prior=projection_prior,
        space_priors=space_priors,
        config=config,
    )
    scores = _personalized_pagerank_sparse(transition_matrix, teleport_prior, config)

    rows = []
    for idx, node_id in enumerate(node_ids):
        attrs = graph.nodes[node_id]
        rows.append(
            {
                "entity_id": node_id,
                "name": attrs.get("name", node_id),
                "type": attrs.get("type", "Unknown"),
                "matrix_pgtspr": float(scores[idx]),
                "projection_prior": float(projection_prior[idx]),
                "type_prior": float(type_prior[idx]),
                "teleport_prior": float(teleport_prior[idx]),
                "weighted_out_degree": float(weighted_out_degree[idx]),
                "degree": graph.degree(node_id),
                "in_degree": graph.in_degree(node_id),
                "out_degree": graph.out_degree(node_id),
            }
        )
    rows.sort(key=lambda item: item["matrix_pgtspr"], reverse=True)
    for rank, row in enumerate(rows, start=1):
        row["matrix_rank"] = rank
    return rows, edge_rows


def _build_transition_matrix(
    graph: SimpleDiGraph,
    node_ids: list[str],
    node_index: dict[str, int],
    node_types: dict[str, str],
    projection_prior: np.ndarray,
    space_priors: dict[str, dict[str, float]],
    config: MatrixPGTSPRConfig,
) -> tuple[sparse.csr_matrix, list[dict], np.ndarray]:
    rows: list[int] = []
    cols: list[int] = []
    data: list[float] = []
    edge_rows: list[dict] = []
    weighted_out_degree = np.zeros(len(node_ids), dtype=np.float64)

    person_space = space_priors.get("person_person", {})
    event_space = space_priors.get("event_event", {})
    topic_space = space_priors.get("topic_topic", {})
    core_space = space_priors.get("entity_core", {})

    outgoing: dict[str, list[tuple[str, float, float, float, float, float]]] = {}
    for source, target, edge in graph.edges(data=True):
        src_idx = node_index[source]
        dst_idx = node_index[target]
        src_type = node_types.get(source, "Unknown")
        dst_type = node_types.get(target, "Unknown")

        endpoint_support = 0.35 * projection_prior[src_idx] + 0.65 * projection_prior[dst_idx]
        typed_support = 0.0
        if src_type == "Person" and dst_type == "Person":
            typed_support += 0.5 * (person_space.get(source, 0.0) + person_space.get(target, 0.0))
        if src_type == "Event" and dst_type == "Event":
            typed_support += 0.5 * (event_space.get(source, 0.0) + event_space.get(target, 0.0))
        if src_type == "Topic" and dst_type == "Topic":
            typed_support += 0.5 * (topic_space.get(source, 0.0) + topic_space.get(target, 0.0))

        core_support = 0.5 * (core_space.get(source, 0.0) + core_space.get(target, 0.0))
        type_bonus = config.same_type_bonus if src_type == dst_type and src_type in {"Person", "Event", "Topic"} else 0.0

        semantic_support = endpoint_support + typed_support + config.core_blend_gamma * core_support + type_bonus
        boosted_weight = float(edge.weight) * max(1.0e-9, 1.0 + config.transition_lambda * semantic_support)

        outgoing.setdefault(source, []).append(
            (target, float(edge.weight), semantic_support, boosted_weight, endpoint_support, typed_support + config.core_blend_gamma * core_support)
        )

    for source, targets in outgoing.items():
        src_idx = node_index[source]
        row_sum = sum(item[3] for item in targets)
        weighted_out_degree[src_idx] = row_sum
        if row_sum <= 0.0:
            continue
        for target, base_weight, semantic_support, boosted_weight, endpoint_support, structure_support in targets:
            dst_idx = node_index[target]
            prob = boosted_weight / row_sum
            rows.append(src_idx)
            cols.append(dst_idx)
            data.append(prob)
            edge_rows.append(
                {
                    "source": source,
                    "target": target,
                    "source_type": node_types.get(source, "Unknown"),
                    "target_type": node_types.get(target, "Unknown"),
                    "base_weight": base_weight,
                    "semantic_support": semantic_support,
                    "endpoint_support": endpoint_support,
                    "structure_support": structure_support,
                    "boosted_weight": boosted_weight,
                    "transition_prob": prob,
                }
            )

    matrix = sparse.csr_matrix((data, (rows, cols)), shape=(len(node_ids), len(node_ids)), dtype=np.float64)
    return matrix, edge_rows, weighted_out_degree


def _personalized_pagerank_sparse(
    transition_matrix: sparse.csr_matrix,
    teleport_prior: np.ndarray,
    config: MatrixPGTSPRConfig,
) -> np.ndarray:
    n = transition_matrix.shape[0]
    rank = np.full(n, 1.0 / max(n, 1), dtype=np.float64)
    out_degree = np.asarray(transition_matrix.sum(axis=1)).reshape(-1)
    dangling_mask = out_degree == 0.0
    transition_t = transition_matrix.transpose().tocsr()

    for _ in range(config.pagerank_max_iter):
        dangling_mass = rank[dangling_mask].sum() if dangling_mask.any() else 0.0
        updated = (
            config.pagerank_alpha * (transition_t @ rank + dangling_mass * teleport_prior)
            + (1.0 - config.pagerank_alpha) * teleport_prior
        )
        delta = np.abs(updated - rank).sum()
        rank = updated
        if delta <= config.pagerank_tol:
            break

    total = rank.sum()
    if total > 0.0:
        rank /= total
    return rank


def _type_prior(graph: SimpleDiGraph) -> dict[str, float]:
    return {node_id: TYPE_PRIOR_WEIGHTS.get(attrs.get("type", "Unknown"), 0.03) for node_id, attrs in graph.nodes.items()}


def _normalize_space_priors(projection_scores: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    return {name: _normalize_dict(scores) for name, scores in projection_scores.items()}


def _projection_prior(
    node_ids: list[str],
    space_priors: dict[str, dict[str, float]],
    w_person: float,
    w_event: float,
    w_topic: float,
    w_core: float,
) -> dict[str, float]:
    weights = {
        "person_person": w_person,
        "event_event": w_event,
        "topic_topic": w_topic,
        "entity_core": w_core,
    }
    total_weight = sum(weights.values()) or 1.0
    prior = {node_id: 0.0 for node_id in node_ids}
    for name, scores in space_priors.items():
        blend = weights.get(name, 0.0) / total_weight
        for node_id, score in scores.items():
            if node_id in prior:
                prior[node_id] += blend * score
    return prior


def _normalize_dict(values: dict[str, float]) -> dict[str, float]:
    total = sum(max(float(v), 0.0) for v in values.values())
    if total <= 0.0:
        size = len(values) or 1
        return {k: 1.0 / size for k in values}
    return {k: max(float(v), 0.0) / total for k, v in values.items()}
