#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Dict, List, Sequence

from common_utils import read_csv_rows, repo_root, to_float, write_csv_rows


def parse_args() -> argparse.Namespace:
    root = repo_root()
    parser = argparse.ArgumentParser(
        description="Build an explicit, auditable topology importance score with PCA-composed connectivity."
    )
    parser.add_argument(
        "--input",
        default=str(root / "output" / "structure_scores" / "importance_v31_enhanced.csv"),
        help="Input importance csv with component scores.",
    )
    parser.add_argument(
        "--output",
        default=str(root / "output" / "structure_scores" / "importance_v31_enhanced_explicit.csv"),
        help="Output csv with explicit formula columns.",
    )
    parser.add_argument(
        "--report",
        default=str(root / "output" / "structure_scores" / "importance_v31_explicit_report.json"),
        help="Output json report path.",
    )
    return parser.parse_args()


def zscore_matrix(matrix: List[List[float]]) -> List[List[float]]:
    if not matrix:
        return []
    cols = len(matrix[0])
    means = [0.0] * cols
    stds = [0.0] * cols
    n = float(len(matrix))
    for row in matrix:
        for i, value in enumerate(row):
            means[i] += value
    means = [value / n for value in means]
    for row in matrix:
        for i, value in enumerate(row):
            stds[i] += (value - means[i]) ** 2
    stds = [math.sqrt(value / n) if value > 0 else 1.0 for value in stds]
    return [[(value - means[i]) / stds[i] for i, value in enumerate(row)] for row in matrix]


def covariance_matrix(matrix: List[List[float]]) -> List[List[float]]:
    if not matrix:
        return []
    n = len(matrix)
    cols = len(matrix[0])
    cov = [[0.0 for _ in range(cols)] for _ in range(cols)]
    for row in matrix:
        for i in range(cols):
            for j in range(cols):
                cov[i][j] += row[i] * row[j]
    denom = max(n - 1, 1)
    for i in range(cols):
        for j in range(cols):
            cov[i][j] /= denom
    return cov


def mat_vec_mul(matrix: List[List[float]], vector: List[float]) -> List[float]:
    return [sum(row[j] * vector[j] for j in range(len(vector))) for row in matrix]


def norm(vector: List[float]) -> float:
    return math.sqrt(sum(v * v for v in vector))


def power_iteration(matrix: List[List[float]], iterations: int = 100) -> List[float]:
    size = len(matrix)
    if size == 0:
        return []
    vec = [1.0 / math.sqrt(size)] * size
    for _ in range(iterations):
        next_vec = mat_vec_mul(matrix, vec)
        nrm = norm(next_vec)
        if nrm <= 1e-12:
            break
        vec = [v / nrm for v in next_vec]
    return vec


def compute_pca_first_component(
    rows: Sequence[dict],
    feature_names: Sequence[str],
) -> Dict[str, float]:
    if not rows:
        return {}
    matrix = [[to_float(row.get(name)) for name in feature_names] for row in rows]
    scaled = zscore_matrix(matrix)
    cov = covariance_matrix(scaled)
    direction = power_iteration(cov)
    if not direction:
        direction = [1.0] + [0.0] * (len(feature_names) - 1)
    component = [sum(row[i] * direction[i] for i in range(len(direction))) for row in scaled]
    anchor = [row[0] for row in scaled]
    comp_mean = sum(component) / len(component)
    anchor_mean = sum(anchor) / len(anchor)
    cov_ca = sum((c - comp_mean) * (a - anchor_mean) for c, a in zip(component, anchor))
    var_c = sum((c - comp_mean) ** 2 for c in component)
    var_a = sum((a - anchor_mean) ** 2 for a in anchor)
    corr = cov_ca / math.sqrt(var_c * var_a) if var_c > 1e-12 and var_a > 1e-12 else 1.0
    if corr < 0:
        component = [-v for v in component]
    comp_min = min(component)
    comp_max = max(component)
    if comp_max - comp_min <= 1e-12:
        normalized = [0.5 for _ in component]
    else:
        normalized = [(value - comp_min) / (comp_max - comp_min) for value in component]
    return {
        row["node_id"]: float(value)
        for row, value in zip(rows, normalized)
    }


def main() -> None:
    args = parse_args()
    input_rows = read_csv_rows(Path(args.input))
    substations = [row for row in input_rows if row.get("node_type") == "substation"]

    connectivity_features = [
        "boundary_gateway_score",
        "betweenness_score",
        "participation_coefficient",
        "inter_community_edge_weight",
        "neighbor_community_count",
        "voltage_layer_bridge",
    ]
    connectivity_map = compute_pca_first_component(substations, connectivity_features)

    weights = {
        "topology_core_score": 0.35,
        "connectivity_pca_score": 0.25,
        "voltage_hub_score": 0.20,
        "source_access_score": 0.20,
    }
    weight_sum = sum(weights.values())
    weights = {k: v / weight_sum for k, v in weights.items()}

    output_rows: List[dict] = []
    for row in input_rows:
        if row.get("node_type") != "substation":
            continue
        node_id = row["node_id"]
        topology_core = to_float(row.get("topology_core_score"))
        boundary_gateway = to_float(row.get("boundary_gateway_score"))
        voltage_hub = to_float(row.get("voltage_hub_score"))
        source_access = to_float(row.get("source_access_score"))
        connectivity_score = float(connectivity_map.get(node_id, 0.5))
        explicit_final = (
            weights["topology_core_score"] * topology_core
            + weights["connectivity_pca_score"] * connectivity_score
            + weights["voltage_hub_score"] * voltage_hub
            + weights["source_access_score"] * source_access
        )
        output_row = dict(row)
        output_row["connectivity_pca_score"] = f"{connectivity_score:.6f}"
        output_row["explicit_final_importance_score"] = f"{explicit_final:.6f}"
        output_row["explicit_score_formula"] = (
            "0.35*topology_core_score + 0.25*connectivity_pca_score + "
            "0.20*voltage_hub_score + 0.20*source_access_score"
        )
        output_row["explicit_weights"] = json.dumps(weights, ensure_ascii=False)
        output_row["legacy_final_importance_score"] = row.get("final_importance_score", "")
        output_row["connectivity_input_features"] = "|".join(connectivity_features)
        output_rows.append(output_row)

    if not output_rows:
        raise RuntimeError("No substation rows found in input file.")

    fieldnames = list(output_rows[0].keys())
    write_csv_rows(Path(args.output), fieldnames, output_rows)

    report = {
        "input": str(Path(args.input)),
        "output": str(Path(args.output)),
        "features": connectivity_features,
        "weights": weights,
        "rows": len(output_rows),
        "connectivity_score_range": {
            "min": min(float(r["connectivity_pca_score"]) for r in output_rows),
            "max": max(float(r["connectivity_pca_score"]) for r in output_rows),
        },
        "explicit_final_score_range": {
            "min": min(float(r["explicit_final_importance_score"]) for r in output_rows),
            "max": max(float(r["explicit_final_importance_score"]) for r in output_rows),
        },
        "note": "Connectivity is compressed with PCA from boundary/betweenness/community bridge features. Scores are min-max normalized from PC1.",
    }
    Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote explicit importance csv to: {args.output}")
    print(f"Wrote explicit importance report to: {args.report}")


if __name__ == "__main__":
    main()
