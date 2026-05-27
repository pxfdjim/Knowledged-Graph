#!/usr/bin/env python3
from __future__ import annotations

import argparse
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

from common_utils import read_csv_rows, repo_root, to_float, write_csv_rows


SCOPE_CONFIG = {
    "all_stations": {
        "ranking_scope_values": {"substation", "power_plant", "switching_station"},
        "topology_target": 100,
        "knowledge_target": 50,
    },
    "power_plants": {
        "ranking_scope_values": {"power_plant"},
        "topology_target": 100,
        "knowledge_target": 50,
    },
    "switching_stations": {
        "ranking_scope_values": {"switching_station"},
        "topology_target": 100,
        "knowledge_target": 50,
    },
}

POWER_PLANT_FORCE_INCLUDE_KEYWORDS = [
    "三峡大坝电站",
    "乌东德大坝",
    "白鹤滩水电站",
    "溪洛渡水电站",
    "向家坝水电站",
    "糯扎渡水电站",
    "锦屏二级水电站",
    "拉西瓦水电站",
    "龙滩水力发电厂",
    "内蒙古大唐国际托克托发电有限责任公司",
    "国能浙江北仑第三发电有限公司",
    "国能粤电台山发电有限公司",
    "华能(浙江)能源开发有限公司玉环分公司",
    "丰宁抽水蓄能",
    "天荒坪抽水蓄能",
    "福清核电站",
    "田湾核电站",
    "阳江核电站",
    "红沿河核电站",
    "福建大唐国际宁德发电有限责任公司",
    "三门核电站",
    "海阳核电站",
    "大亚湾核电站",
    "岭澳核电站",
    "石岛湾核电站",
]

POWER_PLANT_EXCLUDE_HINTS = [
    "环保",
    "垃圾",
    "固废",
    "余热",
    "污泥",
    "餐厨",
    "再生资源",
]

POWER_PLANT_SEMANTIC_ALIASES = {
    "向家坝": "向家坝",
    "拉西瓦": "拉西瓦",
    "白鹤滩": "白鹤滩",
    "溪洛渡": "溪洛渡",
    "乌东德": "乌东德",
    "三峡": "三峡",
    "龙滩": "龙滩",
    "锦屏": "锦屏",
    "托克托": "托克托",
    "北仑": "北仑",
    "玉环": "玉环",
    "台山发电": "台山发电",
}


def parse_args() -> argparse.Namespace:
    root = repo_root()
    parser = argparse.ArgumentParser(
        description="Build candidate lists for pyramid ranking layers."
    )
    parser.add_argument(
        "--pyramid-dir",
        default=str(root / "output" / "pyramid_rankings_v31"),
        help="Base pyramid output directory.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(root / "output" / "pyramid_rankings_v31" / "candidate_lists"),
        help="Directory for generated candidate lists.",
    )
    return parser.parse_args()


def normalize_map(values: Dict[str, float]) -> Dict[str, float]:
    if not values:
        return {}
    low = min(values.values())
    high = max(values.values())
    if high - low <= 1e-12:
        return {key: 0.0 for key in values}
    return {key: (value - low) / (high - low) for key, value in values.items()}


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def safe_log_scale(value: float, denom: float) -> float:
    if denom <= 0:
        return 0.0
    return clamp01(math.log1p(max(value, 0.0)) / math.log1p(denom))


def looks_like_major_hydropower(name: str) -> bool:
    major_keywords = [
        "水电站",
        "水力发电厂",
        "大坝",
        "白鹤滩",
        "溪洛渡",
        "向家坝",
        "糯扎渡",
        "乌东德",
        "三峡",
        "拉西瓦",
        "龙滩",
        "锦屏",
        "二滩",
        "构皮滩",
    ]
    return any(token in name for token in major_keywords)


def looks_like_major_thermal(name: str) -> bool:
    positive = [
        "火电",
        "煤电",
        "热电",
        "燃机",
        "发电厂",
        "发电有限责任公司",
        "发电有限",
        "发电分公司",
        "玉环",
        "托克托",
        "北仑",
        "台山发电",
        "哈密煤电",
    ]
    return any(token in name for token in positive)


def effective_capacity_mw(name: str, capacity_mw: float, scope: str) -> float:
    if capacity_mw <= 0:
        return 0.0
    if scope == "power_plants":
        if any(token in name for token in POWER_PLANT_EXCLUDE_HINTS) and capacity_mw > 3000:
            return min(capacity_mw, 500.0)
        if looks_like_major_thermal(name):
            return min(capacity_mw, 7000.0)
        return min(capacity_mw, 25000.0)
    return capacity_mw


def structure_priority(row: dict, scope: str) -> float:
    score = to_float(row.get("pyramid_final_importance_score"))
    degree = to_float(row.get("degree"))
    incident_edges = to_float(row.get("incident_edge_count"))
    incident_weight = to_float(row.get("incident_weight_sum"))
    neighbor_communities = to_float(row.get("neighbor_community_count"))
    intercommunity = to_float(row.get("intercommunity_tie_strength"))
    topology = to_float(row.get("topology_core_score"))
    connectivity = to_float(row.get("connectivity_pca_score"))
    voltage_hub = to_float(row.get("voltage_hub_score"))
    source_access = to_float(row.get("source_access_score"))
    voltage_kv = to_float(row.get("voltage_kv"))
    capacity_mw = to_float(row.get("capacity_mw"))

    voltage_signal = clamp01(voltage_kv / 1000.0)
    capacity_signal = safe_log_scale(capacity_mw, 3000.0)
    degree_signal = safe_log_scale(degree, 40.0)
    edge_signal = safe_log_scale(incident_edges, 50.0)
    edge_weight_signal = safe_log_scale(incident_weight, 60.0)
    neighbor_comm_signal = clamp01(neighbor_communities / 8.0)
    intercommunity_signal = safe_log_scale(intercommunity, 20.0)

    if scope == "power_plants":
        return (
            0.30 * score
            + 0.18 * source_access
            + 0.15 * connectivity
            + 0.12 * capacity_signal
            + 0.10 * degree_signal
            + 0.08 * edge_weight_signal
            + 0.07 * neighbor_comm_signal
        )

    if scope == "switching_stations":
        return (
            0.28 * score
            + 0.20 * connectivity
            + 0.18 * intercommunity_signal
            + 0.14 * degree_signal
            + 0.10 * edge_signal
            + 0.10 * edge_weight_signal
        )

    return (
        0.28 * score
        + 0.16 * topology
        + 0.14 * connectivity
        + 0.12 * voltage_hub
        + 0.10 * source_access
        + 0.08 * voltage_signal
        + 0.05 * capacity_signal
        + 0.04 * degree_signal
        + 0.03 * neighbor_comm_signal
    )


def knowledge_bucket(row: dict, scope: str) -> Tuple[str, float, str]:
    name = str(row.get("name", "")).strip()
    scope_name = str(row.get("ranking_scope", "")).strip()
    subtype = str(row.get("station_subtype", "")).strip()
    voltage_kv = to_float(row.get("voltage_kv"))
    capacity_mw = effective_capacity_mw(name, to_float(row.get("capacity_mw")), scope)
    degree = to_float(row.get("degree"))
    score = to_float(row.get("pyramid_final_importance_score"))
    source_access = to_float(row.get("source_access_score"))
    connectivity = to_float(row.get("connectivity_pca_score"))
    intercommunity = to_float(row.get("intercommunity_tie_strength"))

    def base(extra: float = 0.0) -> float:
        return extra + 0.10 * score + 0.06 * clamp01(connectivity) + 0.04 * clamp01(source_access)

    if scope == "all_stations":
        if "特高压" in name or voltage_kv >= 1000:
            return "national_uhv_backbone", base(0.92 + 0.04 * clamp01(voltage_kv / 1000.0)), "name_or_voltage_matches_uhv_backbone"
        if "换流站" in name or subtype == "converter_station":
            return "converter_backbone", base(0.88 + 0.03 * clamp01(intercommunity / 8.0)), "name_matches_converter_station"
        if scope_name == "power_plant" and ("核电" in name or "核能" in name):
            return "nuclear_power_hub", base(0.86 + 0.05 * safe_log_scale(capacity_mw, 5000.0)), "name_matches_nuclear_power"
        if scope_name == "power_plant" and "抽水蓄能" in name:
            return "pumped_storage_hub", base(0.84 + 0.05 * safe_log_scale(capacity_mw, 4000.0)), "name_matches_pumped_storage"
        if voltage_kv >= 750:
            return "regional_high_voltage_backbone", base(0.82 + 0.03 * clamp01(voltage_kv / 1000.0)), "high_voltage_backbone"
        if scope_name == "power_plant" and any(token in name for token in ["火电", "热电", "燃机", "水电"]):
            return "large_conventional_generation", base(0.78 + 0.06 * safe_log_scale(capacity_mw, 3000.0)), "generation_type_matches_conventional_backbone"
        if scope_name == "power_plant" and any(token in name for token in ["风电", "光伏", "储能"]):
            return "renewable_generation_cluster", base(0.72 + 0.08 * safe_log_scale(capacity_mw, 3000.0)), "generation_type_matches_renewable_cluster"
        if scope_name == "switching_station" and "开关站" in name:
            return "switching_control_node", base(0.68 + 0.08 * clamp01(degree / 20.0)), "name_matches_switching_station"
        return "general_structural_candidate", base(0.56 + 0.08 * clamp01(degree / 20.0)), "fallback_structural_prior"

    if scope == "power_plants":
        if "核电" in name or "核能" in name:
            return "nuclear_generation", 0.94 + 0.04 * safe_log_scale(capacity_mw, 5000.0), "name_matches_nuclear_power"
        if "抽水蓄能" in name:
            return "pumped_storage_generation", 0.90 + 0.05 * safe_log_scale(capacity_mw, 4000.0), "name_matches_pumped_storage"
        if looks_like_major_hydropower(name):
            if any(token in name for token in ["三峡", "乌东德", "白鹤滩", "溪洛渡", "龙滩", "向家坝"]):
                return "hydropower_national_heavyweight", 0.95 + 0.03 * safe_log_scale(capacity_mw, 25000.0), "major_hydropower_national_backbone"
            return "hydropower_backbone", 0.88 + 0.08 * safe_log_scale(capacity_mw, 10000.0), "name_matches_hydropower_backbone"
        if looks_like_major_thermal(name):
            if any(token in name for token in POWER_PLANT_EXCLUDE_HINTS):
                return "general_power_candidate", 0.45 + 0.06 * score, "thermal_name_but_environmental_or_local_facility"
            return "thermal_generation_backbone", 0.84 + 0.08 * safe_log_scale(capacity_mw, 7000.0), "name_matches_thermal_generation"
        if any(token in name for token in ["风电", "光伏"]):
            if any(token in name for token in ["酒泉", "哈密", "库布齐", "乌兰布和", "共和"]):
                return "renewable_generation_base", 0.76 + 0.10 * safe_log_scale(capacity_mw, 3000.0), "name_matches_renewable_base_or_cluster"
            return "renewable_generation", 0.64 + 0.08 * safe_log_scale(capacity_mw, 3000.0), "name_matches_renewable_generation"
        if "储能" in name:
            return "storage_generation", 0.70 + 0.10 * safe_log_scale(capacity_mw, 3000.0), "name_matches_storage_generation"
        if "电厂" in name:
            return "named_power_plant", 0.54 + 0.10 * safe_log_scale(capacity_mw, 3000.0), "generic_power_plant_name"
        return "general_power_candidate", 0.50 + 0.10 * score + 0.08 * clamp01(connectivity), "fallback_power_prior"

    if "开关站" in name:
        return "switching_station", 0.86 + 0.06 * clamp01(intercommunity / 8.0) + 0.04 * clamp01(degree / 20.0), "name_matches_switching_station"
    if "环网柜" in name:
        return "ring_network_cabinet", 0.52 + 0.08 * clamp01(degree / 20.0) + 0.06 * clamp01(connectivity), "name_matches_ring_network_cabinet"
    return "general_switching_candidate", 0.46 + 0.10 * score + 0.08 * clamp01(connectivity), "fallback_switching_prior"


def structure_reason(row: dict, scope: str) -> str:
    score = to_float(row.get("pyramid_final_importance_score"))
    topology = to_float(row.get("topology_core_score"))
    connectivity = to_float(row.get("connectivity_pca_score"))
    source_access = to_float(row.get("source_access_score"))
    voltage = to_float(row.get("voltage_kv"))
    capacity = to_float(row.get("capacity_mw"))
    intercommunity = to_float(row.get("intercommunity_tie_strength"))

    reasons = []
    if score >= 0.55:
        reasons.append("high_structure_score")
    if topology >= 0.60:
        reasons.append("high_topology_core")
    if connectivity >= 0.60:
        reasons.append("high_connectivity")
    if source_access >= 0.60:
        reasons.append("strong_source_access")
    if voltage >= 750:
        reasons.append("high_voltage")
    if capacity >= 1000:
        reasons.append("large_capacity")
    if intercommunity >= 3:
        reasons.append("cross_community_bridge")
    if not reasons:
        reasons.append(f"{scope}_coverage_fill")
    return "|".join(reasons[:3])


def load_scope_rows(pyramid_dir: Path, scope: str) -> List[dict]:
    path = pyramid_dir / scope / f"{scope}_structure_ranking_v31.csv"
    return read_csv_rows(path)


def diversify_topology_candidates(rows: List[dict], scope: str, target: int) -> List[dict]:
    if len(rows) <= target:
        return list(rows)

    province_counts: Counter[str] = Counter()
    community_counts: Counter[str] = Counter()
    type_counts: Counter[str] = Counter()
    selected: List[dict] = []
    seen = set()

    ordered = sorted(
        rows,
        key=lambda row: (
            structure_priority(row, scope),
            -to_float(row.get("type_rank")),
        ),
        reverse=True,
    )

    if scope == "all_stations":
        type_caps = {"substation": 55, "power_plant": 35, "switching_station": 10}
        community_cap = 4
        province_cap = 8
    elif scope == "power_plants":
        type_caps = {"power_plant": target}
        community_cap = 5
        province_cap = 8
    else:
        type_caps = {"switching_station": target}
        community_cap = 8
        province_cap = 10

    for row in ordered:
        node_id = row.get("node_id", "")
        if node_id in seen:
            continue
        node_type = str(row.get("node_type", "")).strip()
        province = str(row.get("adprovince", "")).strip() or "UNKNOWN"
        community = str(row.get("assigned_community_id", "")).strip() or "UNASSIGNED"
        if type_counts[node_type] >= type_caps.get(node_type, target):
            continue
        if province_counts[province] >= province_cap:
            continue
        if community_counts[community] >= community_cap:
            continue
        selected.append(row)
        seen.add(node_id)
        type_counts[node_type] += 1
        province_counts[province] += 1
        community_counts[community] += 1
        if len(selected) >= target:
            break

    if len(selected) < target:
        for row in ordered:
            node_id = row.get("node_id", "")
            if node_id in seen:
                continue
            selected.append(row)
            seen.add(node_id)
            if len(selected) >= target:
                break

    return selected


def diversify_knowledge_candidates(rows: List[dict], scope: str, target: int) -> List[dict]:
    scored_rows = []
    for row in rows:
        bucket, prior_score, prior_reason = knowledge_bucket(row, scope)
        row_copy = dict(row)
        row_copy["_knowledge_bucket"] = bucket
        row_copy["_knowledge_prior_score"] = prior_score
        row_copy["_knowledge_reason"] = prior_reason
        scored_rows.append(row_copy)

    bucket_minimums = defaultdict(int)
    if scope == "all_stations":
        bucket_minimums.update(
            {
                "national_uhv_backbone": 8,
                "converter_backbone": 8,
                "nuclear_power_hub": 4,
                "pumped_storage_hub": 4,
                "regional_high_voltage_backbone": 8,
                "large_conventional_generation": 6,
                "renewable_generation_cluster": 6,
                "switching_control_node": 2,
            }
        )
    elif scope == "power_plants":
        bucket_minimums.update(
            {
                "nuclear_generation": 6,
                "pumped_storage_generation": 6,
                "hydropower_national_heavyweight": 6,
                "hydropower_backbone": 8,
                "thermal_generation_backbone": 10,
                "renewable_generation_base": 6,
                "renewable_generation": 4,
                "storage_generation": 2,
            }
        )
    else:
        bucket_minimums.update(
            {
                "switching_station": 12,
                "ring_network_cabinet": 8,
            }
        )

    by_bucket: Dict[str, List[dict]] = defaultdict(list)
    for row in sorted(
        scored_rows,
        key=lambda item: (
            item["_knowledge_prior_score"],
            structure_priority(item, scope),
        ),
        reverse=True,
    ):
        by_bucket[str(row["_knowledge_bucket"])].append(row)

    selected: List[dict] = []
    seen = set()
    province_counts: Counter[str] = Counter()

    for bucket, min_count in bucket_minimums.items():
        added = 0
        for row in by_bucket.get(bucket, []):
            node_id = row.get("node_id", "")
            if node_id in seen:
                continue
            province = str(row.get("adprovince", "")).strip() or "UNKNOWN"
            if province_counts[province] >= 6:
                continue
            selected.append(row)
            seen.add(node_id)
            province_counts[province] += 1
            added += 1
            if added >= min_count or len(selected) >= min(target, len(rows)):
                break

    if len(selected) < min(target, len(rows)):
        for row in sorted(
            scored_rows,
            key=lambda item: (
                item["_knowledge_prior_score"],
                structure_priority(item, scope),
            ),
            reverse=True,
        ):
            node_id = row.get("node_id", "")
            if node_id in seen:
                continue
            selected.append(row)
            seen.add(node_id)
            if len(selected) >= min(target, len(rows)):
                break

    if scope == "power_plants":
        selected = enforce_power_plant_force_include(rows, selected, target)

    return selected


def enforce_power_plant_force_include(rows: List[dict], selected: List[dict], target: int) -> List[dict]:
    selected_map = {row.get("node_id", ""): row for row in selected}
    selected_names = {str(row.get("name", "")) for row in selected}
    ordered_rows = sorted(
        rows,
        key=lambda row: (
            to_float(row.get("pyramid_final_importance_score")),
            to_float(row.get("capacity_mw")),
            -to_float(row.get("type_rank")),
        ),
        reverse=True,
    )

    force_rows: List[dict] = []
    for keyword in POWER_PLANT_FORCE_INCLUDE_KEYWORDS:
        matched = None
        for row in ordered_rows:
            node_id = row.get("node_id", "")
            name = str(row.get("name", ""))
            if keyword in name and node_id not in selected_map:
                matched = dict(row)
                bucket, prior_score, prior_reason = knowledge_bucket(matched, "power_plants")
                matched["_knowledge_bucket"] = bucket
                matched["_knowledge_prior_score"] = max(prior_score, 0.965)
                matched["_knowledge_reason"] = f"force_include_national_or_regional_backbone:{keyword}"
                break
        if matched is not None:
            force_rows.append(matched)

    result = list(selected)
    seen = {row.get("node_id", "") for row in result}
    for row in force_rows:
        node_id = row.get("node_id", "")
        if node_id in seen:
            continue
        result.append(row)
        seen.add(node_id)

    result = sorted(
        result,
        key=lambda item: (
            float(item.get("_knowledge_prior_score", 0.0)),
            structure_priority(item, "power_plants"),
        ),
        reverse=True,
    )

    deduped: List[dict] = []
    semantic_seen = set()
    for row in result:
        node_id = row.get("node_id", "")
        name = str(row.get("name", ""))
        signature = name
        if any(token in name for token in ["北仑", "托克托", "共和", "酒泉", "哈密", "台山核电站", "三门核电站"]):
            signature = next(token for token in ["北仑", "托克托", "共和", "酒泉", "哈密", "台山核电站", "三门核电站"] if token in name)
        for alias, canonical in POWER_PLANT_SEMANTIC_ALIASES.items():
            if alias in name:
                signature = canonical
                break
        if signature in semantic_seen and not any(force_kw in name for force_kw in POWER_PLANT_FORCE_INCLUDE_KEYWORDS):
            continue
        if node_id in {item.get("node_id", "") for item in deduped}:
            continue
        if any(token in name for token in POWER_PLANT_EXCLUDE_HINTS) and name not in POWER_PLANT_FORCE_INCLUDE_KEYWORDS:
            continue
        deduped.append(row)
        semantic_seen.add(signature)
        if len(deduped) >= min(target, len(rows)):
            break

    return deduped


def build_output_rows(rows: List[dict], scope: str, list_type: str) -> List[dict]:
    output = []
    for idx, row in enumerate(rows, start=1):
        if list_type == "topology_attribute_top100":
            primary_bucket = "topology_attribute"
            selection_reason = structure_reason(row, scope)
            selection_score = structure_priority(row, scope)
            selection_rule = "structure_score_plus_voltage_capacity_connectivity_with_diversity_caps"
        else:
            primary_bucket = str(row.get("_knowledge_bucket", "knowledge_prior"))
            selection_reason = str(row.get("_knowledge_reason", "knowledge_prior"))
            selection_score = float(row.get("_knowledge_prior_score", 0.0))
            selection_rule = "domain_prior_by_station_role_and_name_semantics_then_structure_tiebreak"
        output.append(
            {
                "candidate_rank": str(idx),
                "candidate_list_type": list_type,
                "scope": scope,
                "node_id": row.get("node_id", ""),
                "name": row.get("name", ""),
                "node_type": row.get("node_type", ""),
                "station_subtype": row.get("station_subtype", ""),
                "ranking_scope": row.get("ranking_scope", ""),
                "global_rank": row.get("global_rank", ""),
                "type_rank": row.get("type_rank", ""),
                "adprovince": row.get("adprovince", ""),
                "adcity": row.get("adcity", ""),
                "assigned_community_id": row.get("assigned_community_id", ""),
                "community_vote_strength": row.get("community_vote_strength", ""),
                "voltage_kv": row.get("voltage_kv", ""),
                "capacity_mw": row.get("capacity_mw", ""),
                "degree": row.get("degree", ""),
                "incident_edge_count": row.get("incident_edge_count", ""),
                "neighbor_community_count": row.get("neighbor_community_count", ""),
                "intercommunity_tie_strength": row.get("intercommunity_tie_strength", ""),
                "topology_core_score": row.get("topology_core_score", ""),
                "connectivity_pca_score": row.get("connectivity_pca_score", ""),
                "voltage_hub_score": row.get("voltage_hub_score", ""),
                "source_access_score": row.get("source_access_score", ""),
                "pyramid_final_importance_score": row.get("pyramid_final_importance_score", ""),
                "selection_bucket": primary_bucket,
                "selection_reason": selection_reason,
                "selection_rule": selection_rule,
                "selection_score": f"{selection_score:.6f}",
            }
        )
    return output


def write_scope_files(output_dir: Path, scope: str, topology_rows: List[dict], knowledge_rows: List[dict]) -> None:
    scope_dir = output_dir / scope
    scope_dir.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "candidate_rank",
        "candidate_list_type",
        "scope",
        "node_id",
        "name",
        "node_type",
        "station_subtype",
        "ranking_scope",
        "global_rank",
        "type_rank",
        "adprovince",
        "adcity",
        "assigned_community_id",
        "community_vote_strength",
        "voltage_kv",
        "capacity_mw",
        "degree",
        "incident_edge_count",
        "neighbor_community_count",
        "intercommunity_tie_strength",
        "topology_core_score",
        "connectivity_pca_score",
        "voltage_hub_score",
        "source_access_score",
        "pyramid_final_importance_score",
        "selection_bucket",
        "selection_reason",
        "selection_rule",
        "selection_score",
    ]

    topology_path = scope_dir / f"{scope}_candidate_topology_attribute_top100_v31.csv"
    knowledge_path = scope_dir / f"{scope}_candidate_knowledge_prior_top50_v31.csv"
    merged_path = scope_dir / f"{scope}_candidate_combined_v31.csv"
    summary_path = scope_dir / f"{scope}_candidate_summary_v31.md"

    topology_output_rows = build_output_rows(topology_rows, scope, "topology_attribute_top100")
    knowledge_output_rows = build_output_rows(knowledge_rows, scope, "knowledge_prior_top50")
    write_csv_rows(topology_path, fieldnames, topology_output_rows)
    write_csv_rows(knowledge_path, fieldnames, knowledge_output_rows)
    write_csv_rows(merged_path, fieldnames, topology_output_rows + knowledge_output_rows)

    lines = [
        f"# {scope} Candidate Summary",
        "",
        f"- topology/attribute candidates: {len(topology_output_rows)}",
        f"- knowledge-prior candidates: {len(knowledge_output_rows)}",
        "",
        "## Topology/Attribute Top 10",
        "",
        "| Rank | Node ID | Name | Province | Type | Score | Reason |",
        "|---:|---|---|---|---|---:|---|",
    ]
    for row in topology_output_rows[:10]:
        lines.append(
            f"| {row['candidate_rank']} | {row['node_id']} | {row['name']} | {row['adprovince']} | "
            f"{row['node_type']} | {row['selection_score']} | {row['selection_reason']} |"
        )
    lines.extend(
        [
            "",
            "## Knowledge-Prior Top 10",
            "",
            "| Rank | Node ID | Name | Province | Bucket | Score | Reason |",
            "|---:|---|---|---|---|---:|---|",
        ]
    )
    for row in knowledge_output_rows[:10]:
        lines.append(
            f"| {row['candidate_rank']} | {row['node_id']} | {row['name']} | {row['adprovince']} | "
            f"{row['selection_bucket']} | {row['selection_score']} | {row['selection_reason']} |"
        )
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    pyramid_dir = Path(args.pyramid_dir)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    for scope, config in SCOPE_CONFIG.items():
        rows = load_scope_rows(pyramid_dir, scope)
        topology_rows = diversify_topology_candidates(
            rows,
            scope,
            config["topology_target"],
        )
        knowledge_rows = diversify_knowledge_candidates(
            rows,
            scope,
            config["knowledge_target"],
        )
        write_scope_files(output_dir, scope, topology_rows, knowledge_rows)


if __name__ == "__main__":
    main()
