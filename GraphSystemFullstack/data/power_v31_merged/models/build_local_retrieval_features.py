#!/usr/bin/env python3
from __future__ import annotations

import argparse
from collections import defaultdict, deque
from pathlib import Path
from typing import Dict, List, Set

from common_utils import read_csv_rows, repo_root, to_float, write_csv_rows


def parse_args() -> argparse.Namespace:
    root = repo_root()
    parser = argparse.ArgumentParser(
        description="Build local retrieval features for candidate substations."
    )
    parser.add_argument(
        "--importance",
        default=str(root / "output" / "structure_scores" / "importance_v31_enhanced_explicit.csv"),
        help="Path to node importance csv.",
    )
    parser.add_argument(
        "--edges",
        default=str(root / "input" / "analysis_edges.csv"),
        help="Path to graph edge csv.",
    )
    parser.add_argument(
        "--nodes",
        default=str(root / "input" / "nodes.csv"),
        help="Path to full node csv.",
    )
    parser.add_argument(
        "--output",
        default=str(root / "output" / "structure_scores" / "node_retrieval_features_v31.csv"),
        help="Output retrieval feature csv path.",
    )
    return parser.parse_args()


def build_adjacency(edge_rows: List[dict], node_type_map: Dict[str, str]) -> Dict[str, List[dict]]:
    adjacency: Dict[str, List[dict]] = defaultdict(list)
    for row in edge_rows:
        source = row.get("source", "")
        target = row.get("target", "")
        if not source or not target:
            continue
        confidence = to_float(row.get("confidence"))
        weight_factor = to_float(row.get("weight_factor")) or 1.0
        edge_weight = confidence * weight_factor
        source_type = node_type_map.get(source, "")
        target_type = node_type_map.get(target, row.get("target_node_type", ""))
        adjacency[source].append(
            {
                "neighbor_id": target,
                "neighbor_type": target_type,
                "confidence": confidence,
                "edge_weight": edge_weight,
                "voltage_kv": to_float(row.get("voltage_kv")),
            }
        )
        adjacency[target].append(
            {
                "neighbor_id": source,
                "neighbor_type": source_type,
                "confidence": confidence,
                "edge_weight": edge_weight,
                "voltage_kv": to_float(row.get("voltage_kv")),
            }
        )
    return adjacency


def collect_two_hop_station_ids(
    node_id: str, adjacency: Dict[str, List[dict]], importance_map: Dict[str, dict]
) -> Set[str]:
    visited = {node_id}
    station_ids: Set[str] = set()
    queue = deque([(node_id, 0)])
    while queue:
        current, depth = queue.popleft()
        if depth == 2:
            continue
        for edge in adjacency.get(current, []):
            neighbor_id = edge["neighbor_id"]
            if neighbor_id in visited:
                continue
            visited.add(neighbor_id)
            if neighbor_id in importance_map and importance_map[neighbor_id].get("node_type") == "substation":
                station_ids.add(neighbor_id)
            queue.append((neighbor_id, depth + 1))
    station_ids.discard(node_id)
    return station_ids


def main() -> None:
    args = parse_args()
    importance_rows = read_csv_rows(Path(args.importance))
    edge_rows = read_csv_rows(Path(args.edges))
    node_rows = read_csv_rows(Path(args.nodes))

    node_type_map = {row["node_id"]: row.get("node_type", "") for row in node_rows}
    importance_map = {row["node_id"]: row for row in importance_rows}
    adjacency = build_adjacency(edge_rows, node_type_map)

    output_rows: List[dict] = []
    fieldnames = [
        "node_id",
        "name",
        "community_id",
        "base_final_importance_score",
        "one_hop_neighbor_count",
        "one_hop_substation_neighbor_count",
        "one_hop_power_plant_neighbor_count",
        "one_hop_external_community_count",
        "one_hop_external_edge_weight_sum",
        "one_hop_ge500_neighbor_count",
        "one_hop_avg_neighbor_importance",
        "one_hop_max_neighbor_importance",
        "two_hop_unique_station_count",
        "two_hop_external_community_count",
        "two_hop_ge500_station_count",
        "two_hop_avg_station_importance",
        "local_bridge_signal",
        "local_voltage_signal",
    ]

    for row in importance_rows:
        if row.get("node_type") != "substation":
            continue
        node_id = row["node_id"]
        community_id = row["community_id"]
        neighbors = adjacency.get(node_id, [])
        substation_neighbors = []
        power_plant_neighbors = []
        external_communities = set()
        ge500_neighbors = 0
        external_edge_weight_sum = 0.0
        neighbor_importances = []

        for edge in neighbors:
            neighbor_id = edge["neighbor_id"]
            neighbor_type = edge["neighbor_type"]
            if neighbor_type == "substation" and neighbor_id in importance_map:
                substation_neighbors.append(neighbor_id)
                neighbor_row = importance_map[neighbor_id]
                neighbor_importances.append(to_float(neighbor_row.get("final_importance_score")))
                if to_float(neighbor_row.get("voltage_kv")) >= 500.0:
                    ge500_neighbors += 1
                neighbor_community_id = neighbor_row.get("community_id", "")
                if neighbor_community_id and neighbor_community_id != community_id:
                    external_communities.add(neighbor_community_id)
                    external_edge_weight_sum += edge["edge_weight"]
            elif neighbor_type == "power_plant":
                power_plant_neighbors.append(neighbor_id)

        two_hop_station_ids = collect_two_hop_station_ids(node_id, adjacency, importance_map)
        two_hop_external_communities = {
            importance_map[station_id]["community_id"]
            for station_id in two_hop_station_ids
            if importance_map[station_id].get("community_id") != community_id
        }
        two_hop_ge500_station_count = sum(
            1 for station_id in two_hop_station_ids if to_float(importance_map[station_id].get("voltage_kv")) >= 500.0
        )
        two_hop_importances = [
            to_float(importance_map[station_id].get("final_importance_score"))
            for station_id in two_hop_station_ids
        ]

        local_bridge_signal = (
            len(external_communities) * 0.45
            + len(two_hop_external_communities) * 0.30
            + min(ge500_neighbors, 6) * 0.15
            + min(two_hop_ge500_station_count, 10) * 0.10
        )
        local_voltage_signal = ge500_neighbors + 0.5 * two_hop_ge500_station_count

        output_rows.append(
            {
                "node_id": node_id,
                "name": row.get("name", ""),
                "community_id": community_id,
                "base_final_importance_score": f"{to_float(row.get('final_importance_score')):.6f}",
                "one_hop_neighbor_count": len(neighbors),
                "one_hop_substation_neighbor_count": len(substation_neighbors),
                "one_hop_power_plant_neighbor_count": len(power_plant_neighbors),
                "one_hop_external_community_count": len(external_communities),
                "one_hop_external_edge_weight_sum": f"{external_edge_weight_sum:.6f}",
                "one_hop_ge500_neighbor_count": ge500_neighbors,
                "one_hop_avg_neighbor_importance": f"{(sum(neighbor_importances) / len(neighbor_importances)) if neighbor_importances else 0.0:.6f}",
                "one_hop_max_neighbor_importance": f"{max(neighbor_importances) if neighbor_importances else 0.0:.6f}",
                "two_hop_unique_station_count": len(two_hop_station_ids),
                "two_hop_external_community_count": len(two_hop_external_communities),
                "two_hop_ge500_station_count": two_hop_ge500_station_count,
                "two_hop_avg_station_importance": f"{(sum(two_hop_importances) / len(two_hop_importances)) if two_hop_importances else 0.0:.6f}",
                "local_bridge_signal": f"{local_bridge_signal:.6f}",
                "local_voltage_signal": f"{local_voltage_signal:.6f}",
            }
        )

    write_csv_rows(Path(args.output), fieldnames, output_rows)
    print(f"Wrote retrieval features to: {args.output}")


if __name__ == "__main__":
    main()
