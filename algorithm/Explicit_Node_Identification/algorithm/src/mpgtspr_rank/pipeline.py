from __future__ import annotations

from pathlib import Path

from .exporters import ensure_dir, write_csv, write_json
from .loaders import load_dataset, load_projection_scores
from .metrics import MatrixPGTSPRConfig, build_graph, compute_matrix_pgtspr


def run_pipeline(
    input_dir: str | Path,
    projection_root: str | Path,
    output_dir: str | Path,
    dataset_name: str,
    config: MatrixPGTSPRConfig | None = None,
) -> dict:
    config = config or MatrixPGTSPRConfig()
    nodes, edges, source_type = load_dataset(input_dir)
    graph = build_graph(nodes, edges)
    projection_scores = load_projection_scores(projection_root, dataset_name)
    rows, edge_rows = compute_matrix_pgtspr(graph, projection_scores, config)

    output_path = ensure_dir(output_dir)
    raw_path = ensure_dir(output_path / "raw")
    frontend_path = ensure_dir(output_path / "frontend")

    write_csv(raw_path / "nodes.csv", rows)
    write_csv(raw_path / "semantic_edges.csv", edge_rows)
    write_json(
        frontend_path / "node_rankings.json",
        {
            "matrix_pgtspr_top": [
                {"entity_id": row["entity_id"], "name": row["name"], "type": row["type"], "score": row["matrix_pgtspr"]}
                for row in rows[: config.top_k]
            ],
            "projection_prior_top": [
                {"entity_id": row["entity_id"], "name": row["name"], "type": row["type"], "score": row["projection_prior"]}
                for row in sorted(rows, key=lambda item: item["projection_prior"], reverse=True)[: config.top_k]
            ],
            "teleport_prior_top": [
                {"entity_id": row["entity_id"], "name": row["name"], "type": row["type"], "score": row["teleport_prior"]}
                for row in sorted(rows, key=lambda item: item["teleport_prior"], reverse=True)[: config.top_k]
            ],
        },
    )
    write_json(
        frontend_path / "summary.json",
        {
            "dataset_name": dataset_name,
            "source_type": source_type,
            "node_count": graph.number_of_nodes(),
            "edge_count": graph.number_of_edges(),
            "top_node": rows[0]["name"] if rows else None,
            "top_node_score": rows[0]["matrix_pgtspr"] if rows else 0.0,
        },
    )
    manifest = {
        "dataset_name": dataset_name,
        "algorithm": "matrix_projection_guided_topic_sensitive_pagerank",
        "input_dir": str(input_dir),
        "projection_root": str(projection_root),
        "output_dir": str(output_path),
        "source_type": source_type,
        "node_count": graph.number_of_nodes(),
        "edge_count": graph.number_of_edges(),
        "projection_weights": {
            "person_person": config.projection_weight_person,
            "event_event": config.projection_weight_event,
            "topic_topic": config.projection_weight_topic,
            "entity_core": config.projection_weight_core,
        },
        "teleport_blend_beta": config.teleport_blend_beta,
        "transition_lambda": config.transition_lambda,
        "core_blend_gamma": config.core_blend_gamma,
        "same_type_bonus": config.same_type_bonus,
    }
    write_json(output_path / "manifest.json", manifest)
    return manifest
