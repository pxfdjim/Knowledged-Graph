#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List

from common_utils import (
    load_dotenv,
    load_json_config,
    read_csv_rows,
    repo_root,
    to_float,
    write_csv_rows,
)


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def get_base_importance_score(row: dict) -> float:
    return to_float(row.get("explicit_final_importance_score", row.get("final_importance_score")))


def percentile_rank(values: List[float], value: float) -> float:
    if not values:
        return 0.5
    ordered = sorted(values)
    if len(ordered) == 1:
        return 0.5
    last_idx = 0
    for idx, current in enumerate(ordered):
        if value >= current:
            last_idx = idx
        else:
            break
    return last_idx / max(len(ordered) - 1, 1)


def derive_evidence_authority_score(row: dict) -> float:
    tier = str(row.get("evidence_priority", "")).strip()
    status = str(row.get("evidence_status", "")).strip()
    if tier == "official_high":
        return 0.98
    if tier == "official_medium":
        return 0.84
    if tier == "mixed_public":
        return 0.72
    if status in {"auto_retrieved_verified", "auto_retrieved_partial"}:
        return 0.65
    if status in {"kb_inferred", "kb_verified_needs_source_check", "pseudo_imputed", "simulation_data_probable"}:
        return 0.18
    if status == "no_public_evidence":
        return 0.12
    return 0.20


def derive_evidence_scope_score(row: dict) -> float:
    text = " ".join(
        [
            str(row.get("official_role", "")),
            str(row.get("cross_region_role", "")),
            str(row.get("project_significance", "")),
            str(row.get("web_summary", "")),
            str(row.get("name", "")),
        ]
    )
    if any(k in text for k in ["全国", "国家级", "世界级", "疆电东送", "西电东送", "跨大区", "特高压直流工程", "特高压交流工程"]):
        return 0.98
    if any(k in text for k in ["跨区", "跨省", "受端", "送端", "区域主网", "骨干电网", "枢纽"]):
        return 0.88
    if any(k in text for k in ["区域", "主网", "骨干", "电网通道", "汇集"]):
        return 0.74
    status = str(row.get("evidence_status", "")).strip()
    if status in {"kb_inferred", "kb_verified_needs_source_check", "pseudo_imputed", "simulation_data_probable"}:
        return 0.20
    return 0.55


def derive_evidence_role_score(row: dict) -> float:
    text = " ".join(
        [
            str(row.get("equipment_type", "")),
            str(row.get("official_role", "")),
            str(row.get("cross_region_role", "")),
            str(row.get("project_significance", "")),
            str(row.get("name", "")),
        ]
    )
    if any(k in text for k in ["换流站", "±1100", "±800", "1000千伏特高压", "1000kV特高压", "GIL管廊引接站"]):
        return 0.98
    if any(k in text for k in ["特高压", "1000kV", "750kV", "750千伏"]):
        return 0.86
    if any(k in text for k in ["500kV", "500千伏", "枢纽", "受端", "送端"]):
        return 0.76
    status = str(row.get("evidence_status", "")).strip()
    if status in {"kb_inferred", "kb_verified_needs_source_check", "pseudo_imputed", "simulation_data_probable"}:
        return 0.18
    return 0.58


def derive_evidence_specificity_score(row: dict) -> float:
    name = str(row.get("name", "")).strip()
    title_text = str(row.get("source_titles", ""))
    url_text = str(row.get("source_urls", ""))
    summary = str(row.get("web_summary", ""))
    source_count = max(to_float(row.get("source_count")), 0.0)
    score = 0.40
    if name and (name in title_text or name in summary):
        score += 0.20
    if title_text:
        score += 0.15
    if url_text:
        score += 0.10
    if source_count >= 2:
        score += 0.10
    if str(row.get("official_role", "")).strip():
        score += 0.05
    status = str(row.get("evidence_status", "")).strip()
    if status in {"kb_inferred", "kb_verified_needs_source_check", "pseudo_imputed", "simulation_data_probable"}:
        return 0.18
    return clamp(score, 0.18, 0.95)


def derive_evidence_recency_score(row: dict) -> float:
    text = str(row.get("last_verified_date", "")).strip()
    if not text:
        status = str(row.get("evidence_status", "")).strip()
        if status in {"kb_inferred", "kb_verified_needs_source_check", "pseudo_imputed", "simulation_data_probable"}:
            return 0.15
        return 0.45
    try:
        verified_day = datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return 0.45
    delta_days = max((date.today() - verified_day).days, 0)
    if delta_days <= 30:
        return 0.95
    if delta_days <= 90:
        return 0.85
    if delta_days <= 365:
        return 0.72
    return 0.58


def infer_evidence_tier(row: dict) -> str:
    status = str(row.get("evidence_status", "")).strip()
    priority = str(row.get("evidence_priority", "")).strip()
    if status == "auto_retrieved_verified" and priority == "official_high":
        return "A"
    if status in {"auto_retrieved_verified", "auto_retrieved_partial"} and priority in {"official_medium", "mixed_public", "official_high"}:
        return "B"
    if status in {"auto_retrieved_verified", "auto_retrieved_partial"}:
        return "C"
    return "D"


def tier_score_range(tier: str) -> tuple[float, float]:
    if tier == "A":
        return (0.86, 0.98)
    if tier == "B":
        return (0.86, 0.98)
    if tier == "C":
        return (0.70, 0.90)
    return (0.12, 0.30)


def prepare_external_evidence_for_llm(external_evidence_row: dict) -> dict:
    prepared = dict(external_evidence_row)
    tier = infer_evidence_tier(prepared)
    low, high = tier_score_range(tier)
    prepared["evidence_criticality_tier"] = tier
    prepared["evidence_score_floor"] = f"{low:.2f}"
    prepared["evidence_score_ceiling"] = f"{high:.2f}"
    prepared["score_band_rule"] = (
        f"Tier {tier} evidence should usually map to the broad band [{low:.2f}, {high:.2f}] "
        "and the exact score should be determined by model judgment against anchors."
    )
    return prepared


def is_external_evidence_for_llm(row: dict) -> bool:
    status = str(row.get("evidence_status", "")).strip()
    priority = str(row.get("evidence_priority", "")).strip()
    tier = infer_evidence_tier(row)
    return (
        status in {"auto_retrieved_verified", "auto_retrieved_partial"}
        and priority in {"official_high", "official_medium", "mixed_public"}
        and tier in {"A", "B", "C"}
    )


def attach_external_evidence_scores(external_rows: List[dict]) -> Dict[str, dict]:
    enriched_rows: List[dict] = []
    tier_buckets: Dict[str, List[float]] = {"A": [], "B": [], "C": [], "D": []}
    for row in external_rows:
        if not row.get("node_id"):
            continue
        scored = dict(row)
        authority = derive_evidence_authority_score(scored)
        scope = derive_evidence_scope_score(scored)
        role = derive_evidence_role_score(scored)
        specificity = derive_evidence_specificity_score(scored)
        recency = derive_evidence_recency_score(scored)
        raw_score = (
            0.25 * authority
            + 0.25 * scope
            + 0.25 * role
            + 0.15 * specificity
            + 0.10 * recency
        )
        tier = infer_evidence_tier(scored)
        scored["evidence_authority_score"] = f"{authority:.6f}"
        scored["evidence_scope_score"] = f"{scope:.6f}"
        scored["evidence_role_score"] = f"{role:.6f}"
        scored["evidence_specificity_score"] = f"{specificity:.6f}"
        scored["evidence_recency_score"] = f"{recency:.6f}"
        scored["evidence_criticality_tier"] = tier
        scored["_raw_external_score"] = raw_score
        tier_buckets[tier].append(raw_score)
        enriched_rows.append(scored)

    output: Dict[str, dict] = {}
    for row in enriched_rows:
        tier = row["evidence_criticality_tier"]
        low, high = tier_score_range(tier)
        pct = percentile_rank(tier_buckets[tier], row["_raw_external_score"])
        normalized = low + pct * (high - low)
        row["external_importance_score"] = f"{normalized:.6f}"
        row["normalized_external_evidence_score"] = f"{normalized:.6f}"
        row["raw_external_evidence_score"] = f"{row['_raw_external_score']:.6f}"
        del row["_raw_external_score"]
        output[row["node_id"]] = row
    return output




def parse_args() -> argparse.Namespace:
    root = repo_root()
    default_config = root / "config" / "llm_config.json"
    if not default_config.exists():
        default_config = root / "config" / "llm_config.example.json"
    parser = argparse.ArgumentParser(
        description="Run LLM-assisted key node reranking with OpenAI-compatible APIs."
    )
    parser.add_argument(
        "--config",
        default=str(default_config),
        help="Path to LLM config JSON.",
    )
    parser.add_argument(
        "--dotenv",
        default=str(root / ".env"),
        help="Optional dotenv file path.",
    )
    parser.add_argument(
        "--importance",
        default=str(root / "output" / "structure_scores" / "importance_v31_enhanced_explicit.csv"),
        help="Path to importance csv.",
    )
    parser.add_argument(
        "--community-summary",
        default=str(root / "output" / "community" / "community_summary_v31.csv"),
        help="Path to community summary csv.",
    )
    parser.add_argument(
        "--retrieval-features",
        default=str(root / "output" / "structure_scores" / "node_retrieval_features_v31.csv"),
        help="Path to local retrieval feature csv.",
    )
    parser.add_argument(
        "--external-evidence",
        default=str(root / "input" / "external_node_evidence.csv"),
        help="Path to optional external node evidence csv.",
    )
    parser.add_argument(
        "--output-csv",
        default=str(root / "output" / "llm_rerank" / "keynode_rerank_llm_v31.csv"),
        help="Path to final rerank csv.",
    )
    parser.add_argument(
        "--output-community-reports",
        default=str(root / "output" / "llm_rerank" / "community_reports_llm_v31.jsonl"),
        help="Path to community report jsonl.",
    )
    parser.add_argument(
        "--output-national-csv",
        default=str(root / "output" / "llm_rerank" / "keynode_rerank_llm_v31_national.csv"),
        help="Path to national-core annotated rerank csv.",
    )
    parser.add_argument(
        "--output-regional-csv",
        default=str(root / "output" / "llm_rerank" / "regional_core_stations_by_community_v31.csv"),
        help="Path to regional core stations csv.",
    )
    parser.add_argument(
        "--output-regional-md",
        default=str(root / "output" / "llm_rerank" / "regional_core_stations_by_community_v31.md"),
        help="Path to regional core stations markdown.",
    )
    parser.add_argument(
        "--output-v11-comparison-csv",
        default=str(root / "output" / "comparisons" / "comparison_v1_1_vs_current_top50_v31.csv"),
        help="Path to v1.1 comparison csv.",
    )
    parser.add_argument(
        "--output-v11-comparison-md",
        default=str(root / "output" / "comparisons" / "comparison_v1_1_vs_current_top50_v31.md"),
        help="Path to v1.1 comparison markdown.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Build prompts and candidate selection without calling the LLM API.",
    )
    parser.add_argument(
        "--candidate-top-n",
        type=int,
        default=None,
        help="Optional override for how many top candidates receive real LLM rerank.",
    )
    parser.add_argument(
        "--community-report-top-n",
        type=int,
        default=None,
        help="Optional override for how many hot communities receive real LLM reports.",
    )
    return parser.parse_args()


def extract_json_object(text: str) -> Dict[str, object]:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", text, flags=re.S)
    if not match:
        raise ValueError(f"Could not parse JSON from response: {text[:300]}")
    return json.loads(match.group(0))


def request_json_object(
    base_url: str,
    api_key: str,
    model: str,
    temperature: float,
    timeout_sec: int,
    messages: List[Dict[str, str]],
    retry_messages: List[Dict[str, str]] | None = None,
) -> Dict[str, object]:
    first_text = call_openai_compatible_chat(
        base_url=base_url,
        api_key=api_key,
        model=model,
        temperature=temperature,
        timeout_sec=timeout_sec,
        messages=messages,
    )
    try:
        return extract_json_object(first_text)
    except Exception:
        if not retry_messages:
            raise
    second_text = call_openai_compatible_chat(
        base_url=base_url,
        api_key=api_key,
        model=model,
        temperature=0,
        timeout_sec=timeout_sec,
        messages=retry_messages,
    )
    return extract_json_object(second_text)


def call_openai_compatible_chat(
    base_url: str,
    api_key: str,
    model: str,
    temperature: float,
    timeout_sec: int,
    messages: List[Dict[str, str]],
) -> str:
    is_anthropic_compatible = base_url.rstrip("/").endswith("/anthropic")
    if is_anthropic_compatible:
        system_parts = [m["content"] for m in messages if m.get("role") == "system" and m.get("content")]
        user_parts = [m["content"] for m in messages if m.get("role") != "system" and m.get("content")]
        payload = {
            "model": model,
            "max_tokens": 1200,
            "system": "\n".join(system_parts).strip(),
            "messages": [
                {
                    "role": "user",
                    "content": "\n\n".join(user_parts).strip(),
                }
            ],
        }
        request = urllib.request.Request(
            url=base_url.rstrip("/") + "/messages",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout_sec) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"LLM HTTP error {exc.code}: {body}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"LLM URL error: {exc}") from exc

        data = json.loads(raw)
        contents = data.get("content", [])
        text_parts = [item.get("text", "") for item in contents if item.get("type") == "text"]
        return "\n".join(part for part in text_parts if part).strip()

    payload = {
        "model": model,
        "temperature": temperature,
        "messages": messages,
    }
    request = urllib.request.Request(
        url=base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_sec) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"LLM HTTP error {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"LLM URL error: {exc}") from exc

    data = json.loads(raw)
    return data["choices"][0]["message"]["content"]


def build_node_prompt(
    node_row: dict,
    feature_row: dict,
    community_row: dict,
    external_evidence_row: dict,
) -> List[Dict[str, str]]:
    system = (
        "You are ranking critical substations in a national power grid. "
        "Use a local graph-retrieval view: node structure, neighborhood graph features, compact community context, and external public web evidence. "
        "Judge only the current node. Do not do nationwide ranking or compare against unseen nodes. "
        "If the external web evidence is specific and credible, let it strongly adjust the score. "
        "If the external evidence is weak, generic, or contradictory, stay closer to the structural baseline. "
        "Return strict JSON only."
    )
    payload = {
        "node": {
            "node_id": node_row["node_id"],
            "name": node_row["name"],
            "community_id": node_row["community_id"],
            "voltage_kv": node_row["voltage_kv"],
            "degree": node_row["degree"],
            "final_importance_score": get_base_importance_score(node_row),
            "boundary_gateway_score": node_row["boundary_gateway_score"],
            "voltage_hub_score": node_row["voltage_hub_score"],
            "source_access_score": node_row["source_access_score"],
            "linked_plant_count": node_row["linked_plant_count"],
            "linked_plant_capacity_sum": node_row["linked_plant_capacity_sum"],
        },
        "local_graph_context": {
            "one_hop_external_community_count": feature_row.get("one_hop_external_community_count", "0"),
            "two_hop_ge500_station_count": feature_row.get("two_hop_ge500_station_count", "0"),
            "local_bridge_signal": feature_row.get("local_bridge_signal", "0"),
            "neighbor_community_count": feature_row.get("neighbor_community_count", node_row.get("neighbor_community_count", "0")),
            "inter_community_edge_weight": feature_row.get("inter_community_edge_weight", node_row.get("inter_community_edge_weight", "0")),
        },
        "community_summary": {
            "community_id": community_row["community_id"],
            "station_count": community_row["station_count"],
            "top_provinces": community_row["top_provinces"],
            "max_voltage_kv": community_row["max_voltage_kv"],
            "ge500_station_count": community_row["ge500_station_count"],
        },
        "external_web_evidence": external_evidence_row,
    }
    instruction = (
        "Return JSON with keys: criticality_score, key_node_type, decision_basis, decision_summary. "
        "criticality_score must be a number between 0 and 1. "
        "key_node_type should be one of community_core, boundary_gateway, voltage_hub, source_access, corridor_bridge, mixed. "
        "decision_basis must be one of web_dominant, mixed_evidence, structure_dominant, insufficient_external_evidence. "
        "decision_summary should be one concise sentence under 28 words. "
        "Use the structural baseline as the default anchor. "
        "If the web evidence tier is A, B, or C and the evidence is specific to the station, you may raise or lower the score materially. "
        "Do not invent global comparisons. Focus on the local graph context and the provided external evidence only."
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": instruction + "\n" + json.dumps(payload, ensure_ascii=False)},
    ]


def build_node_retry_prompt(
    node_row: dict,
    feature_row: dict,
    community_row: dict,
    external_evidence_row: dict,
) -> List[Dict[str, str]]:
    system = "Return one-line valid JSON only. No markdown. No explanation."
    payload = {
        "node_id": node_row["node_id"],
        "name": node_row["name"],
        "community_id": node_row["community_id"],
        "voltage_kv": node_row["voltage_kv"],
        "final_importance_score": get_base_importance_score(node_row),
        "boundary_gateway_score": node_row["boundary_gateway_score"],
        "voltage_hub_score": node_row["voltage_hub_score"],
        "source_access_score": node_row["source_access_score"],
        "one_hop_external_community_count": feature_row.get("one_hop_external_community_count", "0"),
        "two_hop_ge500_station_count": feature_row.get("two_hop_ge500_station_count", "0"),
        "local_bridge_signal": feature_row.get("local_bridge_signal", "0"),
        "community_station_count": community_row["station_count"],
        "community_max_voltage_kv": community_row["max_voltage_kv"],
        "community_top_provinces": community_row["top_provinces"],
        "external_importance_score": external_evidence_row.get("external_importance_score", ""),
        "external_confidence": external_evidence_row.get("external_confidence", ""),
        "evidence_criticality_tier": external_evidence_row.get("evidence_criticality_tier", ""),
        "official_role": external_evidence_row.get("official_role", ""),
        "equipment_type": external_evidence_row.get("equipment_type", ""),
        "cross_region_role": external_evidence_row.get("cross_region_role", ""),
        "project_significance": external_evidence_row.get("project_significance", ""),
        "generation_evacuator_role": external_evidence_row.get("generation_evacuator_role", ""),
        "web_summary": external_evidence_row.get("web_summary", ""),
    }
    instruction = (
        "Output exactly one JSON object with keys criticality_score, key_node_type, decision_basis, decision_summary. "
        "criticality_score must be numeric between 0 and 1. "
        "key_node_type must be one of community_core, boundary_gateway, voltage_hub, source_access, corridor_bridge, mixed. "
        "decision_basis must be one of web_dominant, mixed_evidence, structure_dominant, insufficient_external_evidence. "
        "decision_summary must be under 18 words. "
        "Judge only the current node using its local graph context and external evidence. "
        "If web evidence is weak, stay close to the structural baseline."
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": instruction + "\n" + json.dumps(payload, ensure_ascii=False)},
    ]


def external_evidence_tier(row: dict) -> str:
    return str(row.get("evidence_priority", "")).strip()


def is_high_priority_real_evidence(row: dict) -> bool:
    status = str(row.get("evidence_status", "")).strip()
    tier = external_evidence_tier(row)
    return (
        status in {"auto_retrieved_verified", "auto_retrieved_partial"}
        and tier in {"official_high", "official_medium", "mixed_public"}
        and to_float(row.get("external_importance_score")) > 0
        and to_float(row.get("external_confidence")) > 0
    )


def infer_key_node_type_from_evidence(node_row: dict, external_evidence_row: dict) -> str:
    name = str(node_row.get("name", ""))
    role_text = " ".join(
        [
            name,
            str(external_evidence_row.get("official_role", "")),
            str(external_evidence_row.get("cross_region_role", "")),
            str(external_evidence_row.get("project_significance", "")),
        ]
    )
    if "换流站" in name:
        return "corridor_bridge"
    if any(keyword in role_text for keyword in ["跨区", "跨省", "西电东送", "外送", "受端"]):
        return "corridor_bridge"
    if any(keyword in role_text for keyword in ["特高压", "1000", "1100", "枢纽"]):
        return "voltage_hub"
    if any(keyword in role_text for keyword in ["电源", "送出", "汇集", "接入"]):
        return "source_access"
    if any(keyword in role_text for keyword in ["边界", "联络", "桥", "通道"]):
        return "boundary_gateway"
    return "mixed"


def national_core_bonus_from_evidence(node_row: dict, external_evidence_row: dict) -> float:
    name = str(node_row.get("name", ""))
    text = " ".join(
        [
            name,
            str(external_evidence_row.get("official_role", "")),
            str(external_evidence_row.get("cross_region_role", "")),
            str(external_evidence_row.get("project_significance", "")),
            str(external_evidence_row.get("generation_evacuator_role", "")),
            str(external_evidence_row.get("equipment_type", "")),
            str(external_evidence_row.get("web_summary", "")),
        ]
    )
    base_score = get_base_importance_score(node_row)
    evidence_score = to_float(external_evidence_row.get("external_importance_score"))

    is_converter = "换流站" in name or "换流站" in text
    is_ultra_hv_dc = any(keyword in text for keyword in ["±800", "±1100", "特高压直流"])
    is_ultra_hv_ac = any(keyword in text for keyword in ["1000kV", "1000千伏", "特高压交流"])
    is_750kv_hub = any(keyword in text for keyword in ["750kV", "750千伏"])
    is_cross_region = any(keyword in text for keyword in ["跨区", "跨省", "跨大区", "西电东送", "疆电东送"])
    is_national = any(keyword in text for keyword in ["全国", "国家级", "全国联网", "国家电网"])
    is_sender_receiver = any(keyword in text for keyword in ["受端", "送端", "落点", "外送"])
    is_backbone = any(keyword in text for keyword in ["枢纽", "主网骨干", "骨干电网"])

    bonus = 0.0
    if is_converter and is_cross_region:
        bonus = 0.040
        if is_ultra_hv_dc:
            bonus += 0.006
        if is_national or is_sender_receiver:
            bonus += 0.006
    elif is_ultra_hv_ac and (is_cross_region or is_backbone):
        bonus = 0.024
        if is_national:
            bonus += 0.006
    elif is_750kv_hub and (is_cross_region or is_backbone):
        bonus = 0.014
        if is_sender_receiver:
            bonus += 0.004
    elif is_national or is_cross_region:
        bonus = 0.010

    if evidence_score >= 0.95:
        bonus += 0.004
    elif evidence_score < 0.90:
        bonus -= 0.002

    if base_score >= 0.55:
        bonus += 0.003
    elif base_score < 0.30:
        bonus -= 0.003

    return clamp(bonus, 0.0, 0.055)


def is_regional_community(community_row: dict) -> bool:
    economic_region = str(community_row.get("economic_region", "")).strip()
    station_count = to_float(community_row.get("station_count"))
    province_count = to_float(community_row.get("province_count"))
    ge500_station_count = to_float(community_row.get("ge500_station_count"))
    return (
        economic_region not in {"", "其他"}
        and station_count >= 80
        and province_count <= 4
        and ge500_station_count >= 3
    )


def build_regional_outputs(
    output_rows: List[dict],
    community_map: Dict[str, dict],
    output_csv: Path,
    output_md: Path,
) -> None:
    ranked_by_community: Dict[str, List[dict]] = {}
    for row in sorted(output_rows, key=lambda r: to_float(r["blended_score"]), reverse=True):
        community_id = str(row.get("community_id", ""))
        community_row = community_map.get(community_id, {})
        if not is_regional_community(community_row):
            continue
        ranked_by_community.setdefault(community_id, []).append(row)

    csv_rows: List[dict] = []
    md_lines = [
        "# Regional core stations by community",
        "",
        "| Community | Economic Region | Provinces | Rank In Community | Node ID | Name | Score | Type | Basis |",
        "|---|---|---|---:|---|---|---:|---|---|",
    ]
    for community_id, rows in sorted(
        ranked_by_community.items(),
        key=lambda item: (
            str(community_map.get(item[0], {}).get("economic_region", "")),
            int(item[0]) if str(item[0]).isdigit() else 10**9,
        ),
    ):
        community_row = community_map.get(community_id, {})
        top_rows = rows[:5]
        for idx, row in enumerate(top_rows, start=1):
            csv_rows.append(
                {
                    "community_id": community_id,
                    "economic_region": community_row.get("economic_region", ""),
                    "community_top_provinces": community_row.get("top_provinces", ""),
                    "community_top_cities": community_row.get("top_cities", ""),
                    "community_station_count": community_row.get("station_count", ""),
                    "community_max_voltage_kv": community_row.get("max_voltage_kv", ""),
                    "community_ge500_station_count": community_row.get("ge500_station_count", ""),
                    "community_rank": idx,
                    "node_id": row.get("node_id", ""),
                    "name": row.get("name", ""),
                    "blended_score": row.get("blended_score", ""),
                    "key_node_type": row.get("key_node_type", ""),
                    "decision_basis": row.get("decision_basis", ""),
                    "web_evidence_score": row.get("web_evidence_score", ""),
                }
            )
            md_lines.append(
                f"| {community_id} | {community_row.get('economic_region', '')} | {community_row.get('top_provinces', '')} | {idx} | "
                f"{row.get('node_id', '')} | {row.get('name', '')} | {to_float(row.get('blended_score')):.6f} | "
                f"{row.get('key_node_type', '')} | {row.get('decision_basis', '')} |"
            )

    write_csv_rows(
        output_csv,
        [
            "community_id",
            "economic_region",
            "community_top_provinces",
            "community_top_cities",
            "community_station_count",
            "community_max_voltage_kv",
            "community_ge500_station_count",
            "community_rank",
            "node_id",
            "name",
            "blended_score",
            "key_node_type",
            "decision_basis",
            "web_evidence_score",
        ],
        csv_rows,
    )
    output_md.parent.mkdir(parents=True, exist_ok=True)
    output_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")


def build_v11_comparison(
    current_rows: List[dict],
    output_csv: Path,
    output_md: Path,
) -> None:
    baseline_path = output_csv.parent / "archive" / "v1_1_snapshot" / "keynode_rerank_llm_v31.csv"
    if not baseline_path.exists():
        return
    historical_rows = read_csv_rows(baseline_path, encoding="utf-8-sig")
    historical_rows = sorted(historical_rows, key=lambda row: to_float(row.get("blended_score")), reverse=True)
    historical_map = {row["node_id"]: row for row in historical_rows if row.get("node_id")}
    historical_rank_map = {row["node_id"]: idx for idx, row in enumerate(historical_rows, start=1)}

    current_top50 = sorted(current_rows, key=lambda row: to_float(row["blended_score"]), reverse=True)[:50]
    current_rank_map = {row["node_id"]: idx for idx, row in enumerate(current_top50, start=1)}

    md_lines = [
        "# v1.1 vs current Top 50 comparison",
        "",
        "| Current Rank | v1.1 Rank | National Core | Node ID | Name | Current Score | v1.1 Score | Delta | Basis |",
        "|---:|---:|---:|---|---|---:|---:|---:|---|",
    ]
    rewritten_rows: List[dict] = []
    for rank, row in enumerate(current_top50, start=1):
        old = historical_map.get(row["node_id"], {})
        v11_rank = historical_rank_map.get(row["node_id"], "")
        v11_score = to_float(old.get("blended_score"))
        current_score = to_float(row["blended_score"])
        national_core = "1" if to_float(row.get("national_core_bonus")) > 0 else "0"
        delta = current_score - v11_score
        rewritten_rows.append(
            {
                "current_rank": str(rank),
                "v1_1_rank": str(v11_rank),
                "rank_change_vs_v1_1": (
                    str(int(v11_rank) - rank)
                    if str(v11_rank).strip().isdigit()
                    else ""
                ),
                "node_id": row["node_id"],
                "name": row["name"],
                "current_blended_score": f"{current_score:.6f}",
                "v1_1_blended_score": f"{v11_score:.6f}" if v11_score else "",
                "current_web_evidence_score": row.get("web_evidence_score", ""),
                "v1_1_web_evidence_score": old.get("web_evidence_score", ""),
                "current_decision_basis": row.get("decision_basis", ""),
                "v1_1_decision_basis": old.get("decision_basis", ""),
                "top50_membership": (
                    "current_top50|v1.1_top50"
                    if row["node_id"] in historical_rank_map and historical_rank_map[row["node_id"]] <= 50
                    else "current_top50"
                ),
            }
        )
        md_lines.append(
            f"| {rank} | {v11_rank or ''} | {national_core} | {row['node_id']} | {row['name']} | "
            f"{current_score:.6f} | {v11_score:.6f} | {delta:+.6f} | {row.get('decision_basis', '')} |"
        )

    write_csv_rows(
        output_csv,
        [
            "current_rank",
            "v1_1_rank",
            "rank_change_vs_v1_1",
            "node_id",
            "name",
            "current_blended_score",
            "v1_1_blended_score",
            "current_web_evidence_score",
            "v1_1_web_evidence_score",
            "current_decision_basis",
            "v1_1_decision_basis",
            "top50_membership",
        ],
        rewritten_rows,
    )
    output_md.parent.mkdir(parents=True, exist_ok=True)
    output_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    load_dotenv(Path(args.dotenv))
    config_path = Path(args.config)
    if not config_path.exists():
        raise FileNotFoundError(
            f"Missing config file: {config_path}. Copy config/llm_config.example.json to this path and fill it first."
        )
    config = load_json_config(config_path)
    base_url = str(config["base_url"])
    api_key = os.getenv("DSV4PRO_API_KEY") or str(config["api_key"])
    if not args.dry_run and (not api_key or api_key == "YOUR_DSV4PRO_KEY"):
        raise ValueError(
            "Please fill api_key in config/llm_config.json or set DSV4PRO_API_KEY before running the LLM layer."
        )
    model = str(config["model"])
    temperature = float(config.get("temperature", 0.2))
    timeout_sec = int(config.get("timeout_sec", 120))
    final_weight = float(config.get("graph_structure_weight", config.get("final_score_weight", 0.15)))
    llm_weight = float(config.get("external_evidence_weight", config.get("llm_score_weight", 0.85)))
    if final_weight + llm_weight > 0:
        total_weight = final_weight + llm_weight
        final_weight = final_weight / total_weight
        llm_weight = llm_weight / total_weight

    importance_rows = read_csv_rows(Path(args.importance))
    community_rows = read_csv_rows(Path(args.community_summary), encoding="utf-8")
    feature_rows = read_csv_rows(Path(args.retrieval_features), encoding="utf-8")
    external_evidence_path = Path(args.external_evidence)
    external_evidence_rows = (
        read_csv_rows(external_evidence_path, encoding="utf-8-sig")
        if external_evidence_path.exists()
        else []
    )

    community_map = {row["community_id"]: row for row in community_rows}
    feature_map = {row["node_id"]: row for row in feature_rows}
    external_evidence_map = attach_external_evidence_scores(external_evidence_rows)
    external_evidence_rows = list(external_evidence_map.values())

    all_substation_rows = sorted(
        [row for row in importance_rows if row.get("node_type") == "substation"],
        key=get_base_importance_score,
        reverse=True,
    )
    candidate_rows = [
        node_row
        for node_row in all_substation_rows
        if is_external_evidence_for_llm(external_evidence_map.get(node_row["node_id"], {}))
    ]

    community_report_path = Path(args.output_community_reports)
    community_report_path.parent.mkdir(parents=True, exist_ok=True)
    community_report_path.write_text("", encoding="utf-8")

    output_rows = []
    fieldnames = [
        "node_id",
        "name",
        "community_id",
        "base_final_importance_score",
        "llm_score",
        "blended_score",
        "national_core_flag",
        "national_core_bonus",
        "key_node_type",
        "llm_confidence",
        "decision_basis",
        "web_evidence_score",
        "web_evidence_confidence",
        "structure_support_score",
        "critical_role_tags",
        "llm_rationale",
    ]

    for node_row in candidate_rows:
        community_id = node_row["community_id"]
        feature_row = feature_map.get(node_row["node_id"], {})
        community_row = community_map.get(
            community_id,
            {
                "community_id": community_id,
                "station_count": "0",
                "top_provinces": "Unknown",
                "max_voltage_kv": "0",
                "ge500_station_count": "0",
            },
        )
        raw_external_evidence_row = external_evidence_map.get(
            node_row["node_id"],
            {
                "evidence_status": "missing",
                "external_importance_score": "",
                "external_confidence": "",
                "evidence_priority": "",
                "official_role": "",
                "equipment_type": "",
                "cross_region_role": "",
                "project_significance": "",
                "generation_evacuator_role": "",
                "web_summary": "",
                "source_titles": "",
                "source_urls": "",
                "source_notes": "",
                "source_count": "",
                "last_verified_date": "",
            },
        )
        external_evidence_row = prepare_external_evidence_for_llm(raw_external_evidence_row)

        if args.dry_run:
            llm_result = {
                "criticality_score": get_base_importance_score(node_row),
                "key_node_type": "mixed",
                "decision_basis": "structure_dominant",
                "decision_summary": "dry run",
            }
        elif str(raw_external_evidence_row.get("evidence_status", "")).strip() in {
            "",
            "missing",
            "not_found",
            "pending_manual_fill",
            "weak_match",
            "search_failed:RuntimeError",
            "pseudo_imputed",
        }:
            llm_result = {
                "criticality_score": get_base_importance_score(node_row),
                "web_evidence_score": 0.0,
                "web_evidence_confidence": 0.0,
                "structure_support_score": get_base_importance_score(node_row),
                "key_node_type": "fallback_baseline",
                "critical_role_tags": [],
                "decision_basis": "insufficient_external_evidence",
                "decision_summary": "no usable external evidence; baseline retained",
            }
        else:
            try:
                llm_result = request_json_object(
                    base_url=base_url,
                    api_key=api_key,
                    model=model,
                    temperature=temperature,
                    timeout_sec=timeout_sec,
                    messages=build_node_prompt(
                        node_row,
                        feature_row,
                        community_row,
                        external_evidence_row,
                    ),
                    retry_messages=build_node_retry_prompt(
                        node_row,
                        feature_row,
                        community_row,
                        external_evidence_row,
                    ),
                )
            except Exception as exc:
                llm_result = {
                    "criticality_score": get_base_importance_score(node_row),
                    "key_node_type": "fallback_baseline",
                    "decision_basis": "insufficient_external_evidence",
                    "decision_summary": f"llm_request_failed:{type(exc).__name__}",
                }

        base_score = get_base_importance_score(node_row)
        llm_score = to_float(llm_result.get("criticality_score"))
        web_evidence_score = to_float(external_evidence_row.get("external_importance_score"))
        web_evidence_confidence = to_float(external_evidence_row.get("external_confidence"))
        structure_support_score = base_score
        blended_score = base_score * final_weight + llm_score * llm_weight
        national_bonus = national_core_bonus_from_evidence(node_row, raw_external_evidence_row)
        blended_score = clamp(blended_score + national_bonus, 0.0, 0.995)

        output_rows.append(
            {
                "node_id": node_row["node_id"],
                "name": node_row["name"],
                "community_id": community_id,
                "base_final_importance_score": f"{base_score:.6f}",
                "llm_score": f"{llm_score:.6f}",
                "blended_score": f"{blended_score:.6f}",
                "national_core_flag": "1" if national_bonus > 0 else "0",
                "national_core_bonus": f"{national_bonus:.6f}",
                "key_node_type": str(llm_result.get("key_node_type", "")),
                "llm_confidence": f"{web_evidence_confidence:.6f}",
                "decision_basis": str(llm_result.get("decision_basis", "")),
                "web_evidence_score": f"{web_evidence_score:.6f}",
                "web_evidence_confidence": f"{web_evidence_confidence:.6f}",
                "structure_support_score": f"{structure_support_score:.6f}",
                "critical_role_tags": "",
                "llm_rationale": str(llm_result.get("decision_summary", "")).replace("\n", " ").strip(),
            }
        )

    reranked_ids = {row["node_id"] for row in output_rows}
    for node_row in all_substation_rows:
        if node_row["node_id"] in reranked_ids:
            continue
        base_score = get_base_importance_score(node_row)
        low_evidence_score = 0.25
        low_confidence_score = 0.25
        raw_external_evidence_row = external_evidence_map.get(node_row["node_id"], {})
        national_bonus = national_core_bonus_from_evidence(node_row, raw_external_evidence_row)
        blended_score = clamp(base_score + national_bonus, 0.0, 0.995)
        output_rows.append(
            {
                "node_id": node_row["node_id"],
                "name": node_row["name"],
                "community_id": node_row["community_id"],
                "base_final_importance_score": f"{base_score:.6f}",
                "llm_score": f"{base_score:.6f}",
                "blended_score": f"{blended_score:.6f}",
                "national_core_flag": "1" if national_bonus > 0 else "0",
                "national_core_bonus": f"{national_bonus:.6f}",
                "key_node_type": "baseline_only_d_tier",
                "llm_confidence": f"{low_confidence_score:.6f}",
                "decision_basis": "insufficient_external_evidence",
                "web_evidence_score": f"{low_evidence_score:.6f}",
                "web_evidence_confidence": f"{low_confidence_score:.6f}",
                "structure_support_score": f"{base_score:.6f}",
                "critical_role_tags": "",
                "llm_rationale": "no valid external evidence; assigned D-tier low evidence placeholder and retained baseline score",
            }
        )

    output_rows.sort(key=lambda row: to_float(row["blended_score"]), reverse=True)
    for idx, row in enumerate(output_rows, start=1):
        row["national_rank"] = str(idx)

    national_fieldnames = ["national_rank"] + fieldnames
    write_csv_rows(Path(args.output_csv), fieldnames, output_rows)
    write_csv_rows(Path(args.output_national_csv), national_fieldnames, output_rows)
    build_regional_outputs(
        output_rows=output_rows,
        community_map=community_map,
        output_csv=Path(args.output_regional_csv),
        output_md=Path(args.output_regional_md),
    )
    build_v11_comparison(
        current_rows=output_rows,
        output_csv=Path(args.output_v11_comparison_csv),
        output_md=Path(args.output_v11_comparison_md),
    )
    print(f"Wrote LLM rerank results to: {args.output_csv}")
    print(f"Wrote national rerank results to: {args.output_national_csv}")
    print(f"Wrote regional core station outputs to: {args.output_regional_csv}")
    print(f"Wrote v1.1 comparison outputs to: {args.output_v11_comparison_md}")
    print(f"Wrote community reports to: {args.output_community_reports}")


if __name__ == "__main__":
    main()
