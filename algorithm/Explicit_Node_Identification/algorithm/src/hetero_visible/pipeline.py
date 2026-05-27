from __future__ import annotations

from pathlib import Path

from .exporters import ensure_dir, graph_edges_payload, node_type_summary, write_csv, write_json
from .loaders import load_hetero_graph
from .metrics import MetricConfig, compute_projection_metrics
from .projections import build_projections


def run_pipeline(input_dir: str | Path, output_dir: str | Path, dataset_name: str, config: MetricConfig | None = None) -> dict:
    config = config or MetricConfig()
    hetero = load_hetero_graph(input_dir)
    output_path = ensure_dir(output_dir)
    projections_path = ensure_dir(output_path / "projections")

    projection_summaries = []
    for projection in build_projections(hetero):
        rows = compute_projection_metrics(projection.graph, config)
        projection_dir = ensure_dir(projections_path / projection.name)
        write_csv(projection_dir / "node_metrics.csv", rows)
        write_csv(projection_dir / "top_pagerank.csv", rows[: config.top_k])
        write_csv(projection_dir / "top_betweenness.csv", sorted(rows, key=lambda item: item["betweenness"], reverse=True)[: config.top_k])
        write_csv(projection_dir / "edges.csv", graph_edges_payload(projection.graph))
        projection_summaries.append(
            {
                "name": projection.name,
                "description": projection.description,
                "node_count": projection.graph.number_of_nodes(),
                "edge_count": projection.graph.number_of_edges(),
                "node_type_summary": node_type_summary(projection.graph.nodes(data=True)),
                "metrics": ["PageRank", "Degree", "Betweenness", "k-core"],
                "outputs": {
                    "node_metrics": str(projection_dir / "node_metrics.csv"),
                    "top_pagerank": str(projection_dir / "top_pagerank.csv"),
                    "top_betweenness": str(projection_dir / "top_betweenness.csv"),
                    "edges": str(projection_dir / "edges.csv"),
                },
            }
        )

    manifest = {
        "dataset_name": dataset_name,
        "input_dir": str(input_dir),
        "output_dir": str(output_path),
        "raw_schema": {
            "node_count": len(hetero.nodes),
            "edge_count": len(hetero.edges),
            "node_type_summary": _raw_node_type_summary(hetero),
        },
        "projections": projection_summaries,
        "config": {
            "pagerank_alpha": config.pagerank_alpha,
            "pagerank_max_iter": config.pagerank_max_iter,
            "pagerank_tol": config.pagerank_tol,
            "betweenness_sample_size": config.betweenness_sample_size,
            "top_k": config.top_k,
        },
    }
    write_json(output_path / "manifest.json", manifest)
    return manifest


def _raw_node_type_summary(hetero) -> dict[str, int]:
    summary: dict[str, int] = {}
    for node in hetero.nodes.values():
        summary[node.type] = summary.get(node.type, 0) + 1
    return dict(sorted(summary.items()))

