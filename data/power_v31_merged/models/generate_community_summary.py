#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, Iterable, List


def parse_args() -> argparse.Namespace:
    repo_root = Path(__file__).resolve().parents[1]
    return argparse.ArgumentParser(
        description="Generate community-level summary features from node importance output."
    ).parse_args([])


def to_float(value: str) -> float:
    if value is None:
        return 0.0
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def to_int(value: str) -> int:
    number = to_float(value)
    return int(round(number))


def mean(values: Iterable[float]) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def top_join(counter: Counter, limit: int = 3) -> str:
    items = [name for name, _ in counter.most_common(limit) if name]
    return "|".join(items)


def infer_economic_region(top_provinces: str, top_cities: str) -> str:
    text = f"{top_provinces}|{top_cities}"
    region_rules = [
        ("华南", ["广东省", "广西省", "海南省", "福建省", "深圳市", "广州市", "南宁市", "福州市", "海口市"]),
        ("华东", ["江苏", "浙江", "上海", "安徽省", "山东省", "江西省", "福建省", "南京市", "杭州市", "济南市"]),
        ("华北", ["北京市", "天津市", "河北省", "山西省", "内蒙古", "北京", "天津", "石家庄市", "太原市"]),
        ("华中", ["河南省", "湖北省", "湖南省", "郑州市", "武汉市", "长沙市", "南阳市", "襄阳市"]),
        ("西北", ["陕西省", "甘肃省", "宁夏", "青海省", "新疆", "西安市", "兰州市", "银川市", "乌鲁木齐市"]),
        ("西南", ["四川省", "重庆市", "贵州省", "云南省", "成都市", "重庆市", "贵阳市", "昆明市"]),
        ("东北", ["辽宁省", "吉林省", "黑龙江省", "沈阳市", "长春市", "哈尔滨市", "大连市"]),
    ]
    matched = []
    for region, keywords in region_rules:
        if any(keyword in text for keyword in keywords):
            matched.append(region)
    if not matched:
        return "其他"
    if len(matched) == 1:
        return matched[0]
    return "|".join(matched)


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    importance_path = repo_root / "output" / "structure_scores" / "importance_v31_enhanced_explicit.csv"
    plant_evidence_path = repo_root / "input" / "plant_line_evidence.csv"
    output_path = repo_root / "output" / "community" / "community_summary_v31.csv"

    community_rows: Dict[str, List[dict]] = defaultdict(list)
    station_to_community: Dict[str, str] = {}

    with importance_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("node_type") != "substation":
                continue
            community_id = row["community_id"]
            community_rows[community_id].append(row)
            station_to_community[row["node_id"]] = community_id

    plant_stats: Dict[str, dict] = defaultdict(
        lambda: {
            "plant_ids": set(),
            "station_ids": set(),
            "strong_station_ids": set(),
            "line_voltage_max": 0.0,
            "confidence_values": [],
        }
    )

    with plant_evidence_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            station_id = row.get("station_id", "")
            community_id = station_to_community.get(station_id)
            if community_id is None:
                continue
            stat = plant_stats[community_id]
            stat["plant_ids"].add(row.get("plant_id", ""))
            stat["station_ids"].add(station_id)
            confidence = to_float(row.get("confidence"))
            stat["confidence_values"].append(confidence)
            stat["line_voltage_max"] = max(
                stat["line_voltage_max"], to_float(row.get("line_voltage_kv"))
            )
            if confidence >= 0.62:
                stat["strong_station_ids"].add(station_id)

    fieldnames = [
        "community_id",
        "station_count",
        "province_count",
        "city_count",
        "top_provinces",
        "top_cities",
        "economic_region",
        "avg_voltage_kv",
        "max_voltage_kv",
        "ge500_station_count",
        "ge500_station_ratio",
        "ge800_station_count",
        "kv220_station_count",
        "kv110_station_count",
        "avg_degree",
        "max_degree",
        "avg_weighted_degree",
        "avg_final_importance_score",
        "max_final_importance_score",
        "avg_boundary_gateway_score",
        "avg_voltage_hub_score",
        "avg_source_access_score",
        "inter_community_edge_count_sum",
        "inter_community_edge_weight_sum",
        "avg_participation_coefficient",
        "avg_voltage_layer_count",
        "voltage_layer_bridge_count",
        "linked_plant_count_sum",
        "linked_plant_capacity_sum",
        "high_confidence_plant_link_count_sum",
        "evidence_plant_count",
        "evidence_station_count",
        "evidence_strong_station_count",
        "evidence_avg_confidence",
        "evidence_max_line_voltage_kv",
        "top_station_ids",
        "top_station_names",
    ]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for community_id, rows in sorted(
            community_rows.items(), key=lambda item: int(item[0])
        ):
            provinces = Counter(row.get("adprovince", "") for row in rows)
            cities = Counter(row.get("adcity", "") for row in rows)
            sorted_rows = sorted(
                rows,
                key=lambda row: (
                    to_float(row.get("final_importance_score")),
                    to_float(row.get("voltage_kv")),
                    to_float(row.get("degree")),
                ),
                reverse=True,
            )
            top_rows = sorted_rows[:5]
            plant_stat = plant_stats[community_id]

            station_count = len(rows)
            ge500_station_count = sum(
                1 for row in rows if to_float(row.get("voltage_kv")) >= 500.0
            )
            ge800_station_count = sum(
                1 for row in rows if to_float(row.get("voltage_kv")) >= 800.0
            )
            kv220_station_count = sum(
                1 for row in rows if 220.0 <= to_float(row.get("voltage_kv")) < 500.0
            )
            kv110_station_count = sum(
                1 for row in rows if 110.0 <= to_float(row.get("voltage_kv")) < 220.0
            )

            writer.writerow(
                {
                    "community_id": community_id,
                    "station_count": station_count,
                    "province_count": len([k for k in provinces if k]),
                    "city_count": len([k for k in cities if k]),
                    "top_provinces": top_join(provinces),
                    "top_cities": top_join(cities),
                    "economic_region": infer_economic_region(top_join(provinces), top_join(cities)),
                    "avg_voltage_kv": f"{mean(to_float(r.get('voltage_kv')) for r in rows):.4f}",
                    "max_voltage_kv": f"{max(to_float(r.get('voltage_kv')) for r in rows):.4f}",
                    "ge500_station_count": ge500_station_count,
                    "ge500_station_ratio": f"{(ge500_station_count / station_count) if station_count else 0.0:.4f}",
                    "ge800_station_count": ge800_station_count,
                    "kv220_station_count": kv220_station_count,
                    "kv110_station_count": kv110_station_count,
                    "avg_degree": f"{mean(to_float(r.get('degree')) for r in rows):.4f}",
                    "max_degree": max(to_int(r.get("degree")) for r in rows),
                    "avg_weighted_degree": f"{mean(to_float(r.get('weighted_degree')) for r in rows):.4f}",
                    "avg_final_importance_score": f"{mean(to_float(r.get('final_importance_score')) for r in rows):.6f}",
                    "max_final_importance_score": f"{max(to_float(r.get('final_importance_score')) for r in rows):.6f}",
                    "avg_boundary_gateway_score": f"{mean(to_float(r.get('boundary_gateway_score')) for r in rows):.6f}",
                    "avg_voltage_hub_score": f"{mean(to_float(r.get('voltage_hub_score')) for r in rows):.6f}",
                    "avg_source_access_score": f"{mean(to_float(r.get('source_access_score')) for r in rows):.6f}",
                    "inter_community_edge_count_sum": sum(
                        to_int(r.get("inter_community_edge_count")) for r in rows
                    ),
                    "inter_community_edge_weight_sum": f"{sum(to_float(r.get('inter_community_edge_weight')) for r in rows):.4f}",
                    "avg_participation_coefficient": f"{mean(to_float(r.get('participation_coefficient')) for r in rows):.6f}",
                    "avg_voltage_layer_count": f"{mean(to_float(r.get('voltage_layer_count')) for r in rows):.4f}",
                    "voltage_layer_bridge_count": sum(
                        to_int(r.get("voltage_layer_bridge")) for r in rows
                    ),
                    "linked_plant_count_sum": sum(
                        to_int(r.get("linked_plant_count")) for r in rows
                    ),
                    "linked_plant_capacity_sum": f"{sum(to_float(r.get('linked_plant_capacity_sum')) for r in rows):.4f}",
                    "high_confidence_plant_link_count_sum": sum(
                        to_int(r.get("high_confidence_plant_link_count")) for r in rows
                    ),
                    "evidence_plant_count": len(plant_stat["plant_ids"]),
                    "evidence_station_count": len(plant_stat["station_ids"]),
                    "evidence_strong_station_count": len(plant_stat["strong_station_ids"]),
                    "evidence_avg_confidence": f"{mean(plant_stat['confidence_values']):.6f}",
                    "evidence_max_line_voltage_kv": f"{plant_stat['line_voltage_max']:.4f}",
                    "top_station_ids": "|".join(row["node_id"] for row in top_rows),
                    "top_station_names": "|".join(row["name"] for row in top_rows),
                }
            )

    print(f"Wrote community summary to: {output_path}")


if __name__ == "__main__":
    main()
