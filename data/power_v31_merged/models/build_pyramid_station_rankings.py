#!/usr/bin/env python3
from __future__ import annotations

import argparse
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

from common_utils import read_csv_rows, repo_root, to_float, write_csv_rows


STATION_TYPES = {"substation", "power_plant", "switching_station"}


def parse_args() -> argparse.Namespace:
    root = repo_root()
    parser = argparse.ArgumentParser(
        description="Build pyramid ranking outputs for all station types, power plants, switching stations, and substations."
    )
    parser.add_argument(
        "--nodes",
        default=str(root / "input" / "nodes.csv"),
        help="Path to nodes.csv",
    )
    parser.add_argument(
        "--edges",
        default=str(root / "input" / "analysis_edges.csv"),
        help="Path to analysis_edges.csv",
    )
    parser.add_argument(
        "--plant-evidence",
        default=str(root / "input" / "plant_line_evidence.csv"),
        help="Path to plant_line_evidence.csv",
    )
    parser.add_argument(
        "--substation-importance",
        default=str(root / "output" / "structure_scores" / "importance_v31_enhanced_explicit.csv"),
        help="Path to explicit substation importance csv.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(root / "output" / "pyramid_rankings_v31"),
        help="Directory for pyramid ranking outputs.",
    )
    return parser.parse_args()


def normalize_map(values: Dict[str, float], default: float = 0.0) -> Dict[str, float]:
    if not values:
        return {}
    current_values = list(values.values())
    low = min(current_values)
    high = max(current_values)
    if high - low <= 1e-12:
        return {key: default for key in values}
    return {key: (value - low) / (high - low) for key, value in values.items()}


def mean(values: Iterable[float]) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def detect_station_subtype(row: dict) -> str:
    node_type = str(row.get("node_type", "")).strip()
    name = str(row.get("name", "")).strip()
    if node_type == "power_plant":
        return "power_plant"
    if node_type == "switching_station":
        return "switching_station"
    if "换流站" in name or "converter station" in name.lower():
        return "converter_station"
    return "ac_substation"


def safe_log1p(value: float) -> float:
    return math.log1p(max(value, 0.0))


def build_summary_markdown(
    output_path: Path,
    all_rows: List[dict],
    scope_to_rows: Dict[str, List[dict]],
) -> None:
    lines = [
        "# Pyramid Ranking Summary",
        "",
        "This directory contains the current structure-only pyramid ranking outputs.",
        "",
        "## Ranking layers",
        "",
        "- `all_station_importance_v31.csv`: all station-like entities in one unified ranking",
        "- `substation_importance_v31.csv`: substation-only ranking, including converter and AC substations",
        "- `power_plant_importance_v31.csv`: power plant ranking",
        "- `switching_station_importance_v31.csv`: switching station ranking",
        "",
        "## Counts",
        "",
        f"- all station-like nodes: {len(all_rows)}",
        f"- substations: {len(scope_to_rows['substation'])}",
        f"- power plants: {len(scope_to_rows['power_plant'])}",
        f"- switching stations: {len(scope_to_rows['switching_station'])}",
        "",
        "## Top 10 all-station nodes",
        "",
        "| Rank | Node ID | Name | Type | Subtype | Score | Community |",
        "|---:|---|---|---|---|---:|---|",
    ]
    for row in all_rows[:10]:
        lines.append(
            f"| {row['global_rank']} | {row['node_id']} | {row['name']} | {row['node_type']} | "
            f"{row['station_subtype']} | {float(row['pyramid_final_importance_score']):.6f} | {row['assigned_community_id']} |"
        )

    lines.extend(
        [
            "",
            "## Top 5 by scope",
            "",
        ]
    )
    for scope in ["substation", "power_plant", "switching_station"]:
        lines.append(f"### {scope}")
        lines.append("")
        lines.append("| Rank | Node ID | Name | Score | Community |")
        lines.append("|---:|---|---|---:|---|")
        for row in scope_to_rows[scope][:5]:
            lines.append(
                f"| {row['type_rank']} | {row['node_id']} | {row['name']} | "
                f"{float(row['pyramid_final_importance_score']):.6f} | {row['assigned_community_id']} |"
            )
        lines.append("")

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_no_evidence_llm_rows(rows: List[dict], scope: str) -> List[dict]:
    output = []
    for idx, row in enumerate(rows, start=1):
        base_score = to_float(row.get("pyramid_final_importance_score"))
        output.append(
            {
                "rank": str(idx),
                "ranking_scope": scope,
                "node_id": row.get("node_id", ""),
                "name": row.get("name", ""),
                "node_type": row.get("node_type", ""),
                "station_subtype": row.get("station_subtype", ""),
                "assigned_community_id": row.get("assigned_community_id", ""),
                "base_final_importance_score": f"{base_score:.6f}",
                "llm_score": f"{base_score:.6f}",
                "blended_score": f"{base_score:.6f}",
                "llm_confidence": "0.000000",
                "decision_basis": "insufficient_external_evidence",
                "web_evidence_score": "0.000000",
                "web_evidence_confidence": "0.000000",
                "structure_support_score": f"{base_score:.6f}",
                "llm_rationale": "no external evidence integrated yet; structure-only score retained as llm-fused baseline",
            }
        )
    return output


def write_scope_outputs(base_dir: Path, scope: str, rows: List[dict], fieldnames: List[str]) -> None:
    scope_dir = base_dir / scope
    scope_dir.mkdir(parents=True, exist_ok=True)
    structure_path = scope_dir / f"{scope}_structure_ranking_v31.csv"
    llm_path = scope_dir / f"{scope}_llm_rerank_no_external_v31.csv"
    write_csv_rows(structure_path, fieldnames, rows)
    llm_rows = build_no_evidence_llm_rows(rows, scope)
    write_csv_rows(
        llm_path,
        [
            "rank",
            "ranking_scope",
            "node_id",
            "name",
            "node_type",
            "station_subtype",
            "assigned_community_id",
            "base_final_importance_score",
            "llm_score",
            "blended_score",
            "llm_confidence",
            "decision_basis",
            "web_evidence_score",
            "web_evidence_confidence",
            "structure_support_score",
            "llm_rationale",
        ],
        llm_rows,
    )


def main() -> None:
    args = parse_args()

    nodes = read_csv_rows(Path(args.nodes))
    edges = read_csv_rows(Path(args.edges))
    plant_evidence_rows = read_csv_rows(Path(args.plant_evidence))
    substation_rows = read_csv_rows(Path(args.substation_importance))

    substation_map = {row["node_id"]: row for row in substation_rows if row.get("node_id")}
    station_nodes = [row for row in nodes if row.get("node_type") in STATION_TYPES]
    station_map = {row["node_id"]: dict(row) for row in station_nodes}

    incident_edge_count: Dict[str, int] = defaultdict(int)
    incident_weight_sum: Dict[str, float] = defaultdict(float)
    neighbor_station_ids: Dict[str, set] = defaultdict(set)
    neighbor_station_types: Dict[str, Counter] = defaultdict(Counter)
    neighbor_substation_communities: Dict[str, Counter] = defaultdict(Counter)
    incident_voltage_max: Dict[str, float] = defaultdict(float)
    intercommunity_tie_strength: Dict[str, float] = defaultdict(float)

    for edge in edges:
        source = edge.get("source", "")
        target = edge.get("target", "")
        confidence = to_float(edge.get("confidence"))
        weight_factor = to_float(edge.get("weight_factor")) or 1.0
        edge_weight = confidence * weight_factor if confidence > 0 else weight_factor
        voltage = to_float(edge.get("voltage_kv"))
        for node_id, other_id in ((source, target), (target, source)):
            if node_id not in station_map:
                continue
            incident_edge_count[node_id] += 1
            incident_weight_sum[node_id] += edge_weight
            incident_voltage_max[node_id] = max(incident_voltage_max[node_id], voltage)
            if other_id in station_map:
                neighbor_station_ids[node_id].add(other_id)
                other_type = station_map[other_id].get("node_type", "")
                neighbor_station_types[node_id][other_type] += 1
                other_sub = substation_map.get(other_id)
                if other_sub:
                    community_id = str(other_sub.get("community_id", "")).strip()
                    if community_id:
                        neighbor_substation_communities[node_id][community_id] += 1

    plant_station_count: Dict[str, int] = defaultdict(int)
    plant_station_voltage_max: Dict[str, float] = defaultdict(float)
    plant_confidence_values: Dict[str, List[float]] = defaultdict(list)
    for row in plant_evidence_rows:
        plant_id = row.get("plant_id", "")
        if plant_id not in station_map:
            continue
        plant_station_count[plant_id] += 1
        plant_station_voltage_max[plant_id] = max(
            plant_station_voltage_max[plant_id], to_float(row.get("station_voltage_kv"))
        )
        plant_confidence_values[plant_id].append(to_float(row.get("confidence")))

    for node_id, community_counter in neighbor_substation_communities.items():
        if len(community_counter) > 1:
            total_votes = sum(community_counter.values())
            dominant = community_counter.most_common(1)[0][1]
            intercommunity_tie_strength[node_id] = total_votes - dominant
        else:
            intercommunity_tie_strength[node_id] = 0.0

    degree_raw: Dict[str, float] = {}
    weighted_raw: Dict[str, float] = {}
    neighbor_diversity_raw: Dict[str, float] = {}
    community_diversity_raw: Dict[str, float] = {}
    intercommunity_raw: Dict[str, float] = {}
    voltage_raw: Dict[str, float] = {}
    source_raw: Dict[str, float] = {}
    capacity_raw: Dict[str, float] = {}

    for node_id, row in station_map.items():
        node_type = row.get("node_type", "")
        degree_value = to_float(row.get("degree"))
        weighted_value = incident_weight_sum[node_id]
        neighbor_type_count = len(neighbor_station_types[node_id])
        community_count = len(neighbor_substation_communities[node_id])
        assigned_voltage = to_float(row.get("voltage_kv"))
        incident_voltage = incident_voltage_max[node_id]
        linked_voltage = plant_station_voltage_max[node_id]
        capacity = to_float(row.get("capacity_mw"))

        degree_raw[node_id] = degree_value
        weighted_raw[node_id] = weighted_value
        neighbor_diversity_raw[node_id] = float(neighbor_type_count)
        community_diversity_raw[node_id] = float(community_count)
        intercommunity_raw[node_id] = intercommunity_tie_strength[node_id]
        capacity_raw[node_id] = safe_log1p(capacity)

        if node_type == "power_plant":
            voltage_raw[node_id] = max(linked_voltage, incident_voltage)
            source_raw[node_id] = (
                0.60 * safe_log1p(capacity)
                + 0.25 * plant_station_count[node_id]
                + 0.15 * mean(plant_confidence_values[node_id])
            )
        elif node_type == "switching_station":
            voltage_raw[node_id] = max(assigned_voltage, incident_voltage)
            source_raw[node_id] = (
                0.50 * float(len(neighbor_station_ids[node_id]))
                + 0.50 * max(assigned_voltage, incident_voltage)
            )
        else:
            voltage_raw[node_id] = max(assigned_voltage, incident_voltage)
            source_raw[node_id] = 0.0

    degree_norm = normalize_map(degree_raw, default=0.5)
    weighted_norm = normalize_map(weighted_raw, default=0.5)
    neighbor_diversity_norm = normalize_map(neighbor_diversity_raw, default=0.0)
    community_diversity_norm = normalize_map(community_diversity_raw, default=0.0)
    intercommunity_norm = normalize_map(intercommunity_raw, default=0.0)
    voltage_norm = normalize_map(voltage_raw, default=0.0)
    source_norm = normalize_map(source_raw, default=0.0)
    capacity_norm = normalize_map(capacity_raw, default=0.0)

    all_rows: List[dict] = []
    for node_id, node_row in station_map.items():
        node_type = node_row.get("node_type", "")
        subtype = detect_station_subtype(node_row)
        substation_row = substation_map.get(node_id)

        if substation_row is not None:
            topology_core_score = to_float(substation_row.get("topology_core_score"))
            connectivity_score = to_float(substation_row.get("connectivity_pca_score"))
            voltage_hub_score = to_float(substation_row.get("voltage_hub_score"))
            source_access_score = to_float(substation_row.get("source_access_score"))
            final_score = to_float(substation_row.get("explicit_final_importance_score"))
            assigned_community_id = substation_row.get("community_id", "")
        else:
            topology_core_score = (
                0.55 * degree_norm[node_id]
                + 0.35 * weighted_norm[node_id]
                + 0.10 * neighbor_diversity_norm[node_id]
            )
            connectivity_score = (
                0.45 * community_diversity_norm[node_id]
                + 0.35 * intercommunity_norm[node_id]
                + 0.20 * neighbor_diversity_norm[node_id]
            )
            voltage_hub_score = voltage_norm[node_id]
            if node_type == "power_plant":
                source_access_score = (
                    0.65 * source_norm[node_id]
                    + 0.35 * capacity_norm[node_id]
                )
            else:
                source_access_score = source_norm[node_id]
            final_score = (
                0.35 * topology_core_score
                + 0.25 * connectivity_score
                + 0.20 * voltage_hub_score
                + 0.20 * source_access_score
            )
            community_counter = neighbor_substation_communities[node_id]
            assigned_community_id = community_counter.most_common(1)[0][0] if community_counter else ""

        community_counter = neighbor_substation_communities[node_id]
        community_vote_strength = (
            community_counter.most_common(1)[0][1] / max(sum(community_counter.values()), 1)
            if community_counter
            else 0.0
        )
        all_rows.append(
            {
                "node_id": node_id,
                "name": node_row.get("name", ""),
                "node_type": node_type,
                "station_subtype": subtype,
                "assigned_community_id": assigned_community_id,
                "community_vote_strength": f"{community_vote_strength:.6f}",
                "adprovince": node_row.get("adprovince", ""),
                "adcity": node_row.get("adcity", ""),
                "voltage_kv": node_row.get("voltage_kv", ""),
                "capacity_mw": node_row.get("capacity_mw", ""),
                "degree": node_row.get("degree", ""),
                "incident_edge_count": str(incident_edge_count[node_id]),
                "incident_weight_sum": f"{incident_weight_sum[node_id]:.6f}",
                "neighbor_station_count": str(len(neighbor_station_ids[node_id])),
                "neighbor_station_type_count": str(len(neighbor_station_types[node_id])),
                "neighbor_community_count": str(len(community_counter)),
                "intercommunity_tie_strength": f"{intercommunity_tie_strength[node_id]:.6f}",
                "topology_core_score": f"{topology_core_score:.6f}",
                "connectivity_pca_score": f"{connectivity_score:.6f}",
                "voltage_hub_score": f"{voltage_hub_score:.6f}",
                "source_access_score": f"{source_access_score:.6f}",
                "pyramid_final_importance_score": f"{final_score:.6f}",
                "score_formula": (
                    "0.35*topology_core_score + 0.25*connectivity_pca_score + "
                    "0.20*voltage_hub_score + 0.20*source_access_score"
                ),
            }
        )

    all_rows.sort(key=lambda row: to_float(row["pyramid_final_importance_score"]), reverse=True)
    for idx, row in enumerate(all_rows, start=1):
        row["global_rank"] = str(idx)

    scope_to_rows: Dict[str, List[dict]] = {}
    for scope in ["substation", "power_plant", "switching_station"]:
        scoped = [row for row in all_rows if row["node_type"] == scope]
        for idx, row in enumerate(scoped, start=1):
            row["type_rank"] = str(idx)
            row["ranking_scope"] = scope
        scope_to_rows[scope] = scoped

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "global_rank",
        "type_rank",
        "ranking_scope",
        "node_id",
        "name",
        "node_type",
        "station_subtype",
        "assigned_community_id",
        "community_vote_strength",
        "adprovince",
        "adcity",
        "voltage_kv",
        "capacity_mw",
        "degree",
        "incident_edge_count",
        "incident_weight_sum",
        "neighbor_station_count",
        "neighbor_station_type_count",
        "neighbor_community_count",
        "intercommunity_tie_strength",
        "topology_core_score",
        "connectivity_pca_score",
        "voltage_hub_score",
        "source_access_score",
        "pyramid_final_importance_score",
        "score_formula",
    ]

    scope_aliases = {
        "all_stations": all_rows,
        "substations": scope_to_rows["substation"],
        "power_plants": scope_to_rows["power_plant"],
        "switching_stations": scope_to_rows["switching_station"],
    }
    for scope, rows in scope_aliases.items():
        write_scope_outputs(output_dir, scope, rows, fieldnames)

    build_summary_markdown(output_dir / "ranking_pyramid_summary_v31.md", all_rows, scope_to_rows)

    print(f"Wrote all-station ranking to: {output_dir / 'all_stations'}")
    print(f"Wrote substation ranking to: {output_dir / 'substations'}")
    print(f"Wrote power plant ranking to: {output_dir / 'power_plants'}")
    print(f"Wrote switching station ranking to: {output_dir / 'switching_stations'}")
    print(f"Wrote pyramid summary to: {output_dir / 'ranking_pyramid_summary_v31.md'}")


if __name__ == "__main__":
    main()
