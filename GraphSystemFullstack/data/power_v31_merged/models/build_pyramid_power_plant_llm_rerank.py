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

from common_utils import load_dotenv, load_json_config, read_csv_rows, repo_root, to_float, write_csv_rows


ENGINEERING_COMPONENT_WEIGHTS = {
    "capacity_score": 0.30,
    "flexibility_score": 0.20,
    "outbound_channel_score": 0.20,
    "load_security_score": 0.20,
    "strategic_status_score": 0.10,
}

STRUCTURE_WEIGHT_DEFAULT = 0.15
ENGINEERING_WEIGHT_DEFAULT = 0.85


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def safe_log_scale(value: float, denom: float) -> float:
    if denom <= 0:
        return 0.0
    return clamp(__import__("math").log1p(max(value, 0.0)) / __import__("math").log1p(denom), 0.0, 1.0)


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


def infer_evidence_tier(row: dict) -> str:
    status = str(row.get("evidence_status", "")).strip()
    priority = str(row.get("evidence_priority", "")).strip()
    if status in {"auto_retrieved_verified", "manual_verified"} and priority == "official_high":
        return "A"
    if status in {"auto_retrieved_verified", "auto_retrieved_partial", "manual_verified"} and priority in {"official_medium", "mixed_public", "official_high"}:
        return "B"
    if status in {"auto_retrieved_verified", "auto_retrieved_partial"}:
        return "C"
    return "D"


def derive_evidence_authority_score(row: dict) -> float:
    tier = str(row.get("evidence_priority", "")).strip()
    status = str(row.get("evidence_status", "")).strip()
    if tier == "official_high":
        return 0.98
    if tier == "official_medium":
        return 0.86
    if tier == "mixed_public":
        return 0.72
    if status in {"auto_retrieved_verified", "manual_verified"}:
        return 0.70
    if status == "auto_retrieved_partial":
        return 0.58
    return 0.18


def derive_evidence_specificity_score(row: dict) -> float:
    name = str(row.get("name", "")).strip()
    summary = str(row.get("web_summary", ""))
    titles = str(row.get("source_titles", ""))
    urls = str(row.get("source_urls", ""))
    source_count = max(to_float(row.get("source_count")), 0.0)
    score = 0.35
    if name and (name in summary or name in titles):
        score += 0.25
    if titles:
        score += 0.15
    if urls:
        score += 0.10
    if source_count >= 2:
        score += 0.10
    if str(row.get("official_role", "")).strip():
        score += 0.05
    return clamp(score, 0.18, 0.95)


def derive_evidence_recency_score(row: dict) -> float:
    text = str(row.get("last_verified_date", "")).strip()
    if not text:
        return 0.45
    parsed = None
    for fmt in ("%Y-%m-%d", "%Y-%m"):
        try:
            parsed = datetime.strptime(text, fmt).date()
            break
        except ValueError:
            continue
    if parsed is None:
        return 0.45
    delta_days = max((date.today() - parsed).days, 0)
    if delta_days <= 30:
        return 0.95
    if delta_days <= 90:
        return 0.85
    if delta_days <= 365:
        return 0.72
    return 0.58


def tier_score_range(tier: str) -> tuple[float, float]:
    if tier == "A":
        return (0.88, 0.98)
    if tier == "B":
        return (0.78, 0.94)
    if tier == "C":
        return (0.62, 0.84)
    return (0.12, 0.30)


def contains_any(text: str, keywords: List[str]) -> bool:
    return any(keyword in text for keyword in keywords)


def build_evidence_text(row: dict) -> str:
    return " ".join(
        [
            str(row.get("name", "")),
            str(row.get("official_role", "")),
            str(row.get("equipment_type", "")),
            str(row.get("cross_region_role", "")),
            str(row.get("project_significance", "")),
            str(row.get("generation_evacuator_role", "")),
            str(row.get("web_summary", "")),
        ]
    )


def derive_capacity_score(row: dict) -> float:
    text = build_evidence_text(row)
    capacity = to_float(row.get("capacity_mw"))
    score = safe_log_scale(capacity, 25000.0)
    if contains_any(text, ["核电"]):
        score += 0.08
    if contains_any(text, ["三峡", "白鹤滩", "溪洛渡", "乌东德", "龙滩", "向家坝"]):
        score += 0.08
    return clamp(score, 0.0, 1.0)


def derive_flexibility_score(row: dict) -> float:
    text = build_evidence_text(row)
    equipment = str(row.get("equipment_type", ""))
    score = 0.20
    if contains_any(text, ["抽水蓄能", "调峰", "调频", "灵活性", "储能"]):
        score = 0.95
    elif contains_any(text, ["燃机", "热电联产", "支撑电源", "保供电源"]):
        score = 0.72
    elif contains_any(text, ["核电", "大型煤电", "超超临界", "坑口电厂"]):
        score = 0.58
    elif contains_any(equipment, ["水力发电站", "水电站"]):
        score = 0.68
    return clamp(score, 0.0, 1.0)


def derive_outbound_channel_score(row: dict) -> float:
    text = build_evidence_text(row)
    score = 0.10
    if contains_any(text, ["西电东送", "疆电东送", "特高压", "外送", "送端", "跨区", "跨省", "跨大区"]):
        score = 0.96
    elif contains_any(text, ["区域骨干电源", "骨干电源", "主网支撑", "基地电源"]):
        score = 0.74
    elif contains_any(text, ["区域电源", "支撑区域供电"]):
        score = 0.56
    return clamp(score, 0.0, 1.0)


def derive_load_security_score(row: dict) -> float:
    text = build_evidence_text(row)
    province = str(row.get("adprovince", ""))
    city = str(row.get("adcity", ""))
    score = 0.10
    if contains_any(text, ["负荷中心", "保供", "核心支撑", "受端", "基荷供电", "主力电源"]) or contains_any(city, ["上海市", "深圳市", "广州市", "北京市", "杭州市", "苏州市"]):
        score = 0.90
    elif contains_any(text, ["沿海核电电源点", "区域保供", "调节电源", "迎峰度夏", "迎峰度冬"]):
        score = 0.72
    elif province in {"上海市", "北京市", "广东省", "江苏", "浙江省"}:
        score = 0.60
    return clamp(score, 0.0, 1.0)


def derive_strategic_status_score(row: dict) -> float:
    text = build_evidence_text(row)
    score = 0.10
    if contains_any(text, ["国家级", "世界级", "国家能源战略", "示范工程", "国家重点工程"]):
        score = 0.96
    elif contains_any(text, ["大型核电基地", "巨型水电站", "骨干电源点", "能源基地"]):
        score = 0.84
    elif contains_any(text, ["区域级", "区域骨干", "省级支撑"]):
        score = 0.62
    return clamp(score, 0.0, 1.0)


def derive_evidence_quality_score(row: dict) -> float:
    authority = derive_evidence_authority_score(row)
    specificity = derive_evidence_specificity_score(row)
    recency = derive_evidence_recency_score(row)
    return 0.45 * authority + 0.35 * specificity + 0.20 * recency


def derive_engineering_score(row: dict) -> dict:
    capacity_score = derive_capacity_score(row)
    flexibility_score = derive_flexibility_score(row)
    outbound_channel_score = derive_outbound_channel_score(row)
    load_security_score = derive_load_security_score(row)
    strategic_status_score = derive_strategic_status_score(row)
    engineering_raw = (
        ENGINEERING_COMPONENT_WEIGHTS["capacity_score"] * capacity_score
        + ENGINEERING_COMPONENT_WEIGHTS["flexibility_score"] * flexibility_score
        + ENGINEERING_COMPONENT_WEIGHTS["outbound_channel_score"] * outbound_channel_score
        + ENGINEERING_COMPONENT_WEIGHTS["load_security_score"] * load_security_score
        + ENGINEERING_COMPONENT_WEIGHTS["strategic_status_score"] * strategic_status_score
    )
    evidence_quality = derive_evidence_quality_score(row)
    final_engineering_score = clamp(0.80 * engineering_raw + 0.20 * evidence_quality, 0.0, 0.995)
    return {
        "capacity_score": capacity_score,
        "flexibility_score": flexibility_score,
        "outbound_channel_score": outbound_channel_score,
        "load_security_score": load_security_score,
        "strategic_status_score": strategic_status_score,
        "evidence_quality_score": evidence_quality,
        "engineering_external_score": final_engineering_score,
    }


def attach_external_evidence_scores(external_rows: List[dict]) -> Dict[str, dict]:
    enriched_rows: List[dict] = []
    tier_buckets: Dict[str, List[float]] = {"A": [], "B": [], "C": [], "D": []}
    for row in external_rows:
        if not row.get("node_id"):
            continue
        scored = dict(row)
        engineering = derive_engineering_score(scored)
        raw_score = engineering["engineering_external_score"]
        tier = infer_evidence_tier(scored)
        scored.update({k: f"{v:.6f}" for k, v in engineering.items()})
        scored["evidence_authority_score"] = f"{derive_evidence_authority_score(scored):.6f}"
        scored["evidence_specificity_score"] = f"{derive_evidence_specificity_score(scored):.6f}"
        scored["evidence_recency_score"] = f"{derive_evidence_recency_score(scored):.6f}"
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


def is_external_evidence_for_llm(row: dict) -> bool:
    status = str(row.get("evidence_status", "")).strip()
    priority = str(row.get("evidence_priority", "")).strip()
    tier = infer_evidence_tier(row)
    return (
        status in {"auto_retrieved_verified", "auto_retrieved_partial", "manual_verified"}
        and priority in {"official_high", "official_medium", "mixed_public"}
        and tier in {"A", "B", "C"}
    )


def classify_power_plant_type(name: str, evidence_row: dict) -> str:
    text = build_evidence_text(evidence_row)
    engineering = derive_engineering_score(evidence_row)
    outbound = engineering["outbound_channel_score"]
    load_security = engineering["load_security_score"]
    strategic = engineering["strategic_status_score"]
    if contains_any(text, ["核电", "巨型水电站", "国家级", "世界级"]) and strategic >= 0.80:
        return "national_baseload_generation"
    if contains_any(text, ["西电东送", "疆电东送", "特高压", "外送", "送端"]) and outbound >= 0.85:
        return "uhv_sending_generation"
    if contains_any(text, ["负荷中心", "保供", "受端", "基荷供电"]) and load_security >= 0.80:
        return "load_center_security_supply"
    if contains_any(text, ["抽水蓄能", "调峰", "调频", "灵活性", "储能"]):
        return "peaking_or_flexibility_support"
    if contains_any(text, ["区域骨干", "区域电源", "支撑电源", "骨干电源"]):
        return "regional_backbone_generation"
    return "general_generation"


def build_decision_basis(base_score: float, engineering_score: float, has_real_evidence: bool) -> str:
    if not has_real_evidence:
        return "insufficient_external_evidence"
    if abs(engineering_score - base_score) <= 0.03:
        return "structure_dominant"
    return "engineering_attribute_dominant"


def build_engineering_summary(evidence_row: dict, key_node_type: str) -> str:
    text = build_evidence_text(evidence_row)
    capacity = int(round(to_float(evidence_row.get("capacity_mw"))))
    if key_node_type == "uhv_sending_generation":
        return f"外送通道属性突出，装机约{capacity}MW，按特高压外送电源上调。"
    if key_node_type == "load_center_security_supply":
        return f"负荷中心保供属性突出，装机约{capacity}MW，按核心保供电源处理。"
    if key_node_type == "national_baseload_generation":
        return f"国家级基荷/战略电源属性突出，装机约{capacity}MW。"
    if key_node_type == "peaking_or_flexibility_support":
        return f"调峰调节属性突出，装机约{capacity}MW。"
    if "区域" in text or key_node_type == "regional_backbone_generation":
        return f"区域骨干电源属性明确，装机约{capacity}MW。"
    return f"按工程属性综合评分，装机约{capacity}MW。"


def build_low_evidence_summary() -> str:
    return "no valid external evidence; assigned low candidate score outside rerank set"


def proxy_reviewer_adjustment(node_row: dict, evidence_row: dict, engineering_score: float, key_node_type: str) -> tuple[float, str]:
    text = build_evidence_text(evidence_row)
    capacity = to_float(evidence_row.get("capacity_mw"))
    adjusted = engineering_score
    reasons = []

    if key_node_type == "national_baseload_generation":
        adjusted += 0.015
        reasons.append("national_baseload_bonus")
    if key_node_type == "uhv_sending_generation":
        adjusted += 0.012
        reasons.append("uhv_outbound_bonus")
    if key_node_type == "load_center_security_supply":
        adjusted += 0.010
        reasons.append("load_security_bonus")
    if contains_any(text, ["自备电厂", "自备"]) and not contains_any(text, ["国家级", "跨区", "特高压", "西电东送"]):
        adjusted -= 0.040
        reasons.append("captive_plant_penalty")
    if contains_any(text, ["垃圾焚烧", "污泥", "余热", "固废"]) and capacity < 1000:
        adjusted -= 0.050
        reasons.append("small_local_plant_penalty")
    if key_node_type == "peaking_or_flexibility_support" and capacity >= 1500:
        adjusted += 0.008
        reasons.append("flexibility_support_bonus")

    adjusted = clamp(adjusted, engineering_score - 0.06, engineering_score + 0.06)
    adjusted = clamp(adjusted, 0.0, 0.995)
    if not reasons:
        reasons.append("engineering_score_retained")
    return adjusted, ",".join(reasons)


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
            "max_tokens": 400,
            "system": "\n".join(system_parts).strip(),
            "messages": [{"role": "user", "content": "\n\n".join(user_parts).strip()}],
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
    else:
        payload = {"model": model, "temperature": temperature, "messages": messages}
        request = urllib.request.Request(
            url=base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
            method="POST",
        )
    with urllib.request.urlopen(request, timeout=timeout_sec) as response:
        raw = response.read().decode("utf-8")
    data = json.loads(raw)
    if is_anthropic_compatible:
        return "\n".join(item.get("text", "") for item in data.get("content", []) if item.get("type") == "text").strip()
    return data["choices"][0]["message"]["content"]


def request_json_object(
    base_url: str,
    api_key: str,
    model: str,
    temperature: float,
    timeout_sec: int,
    messages: List[Dict[str, str]],
) -> Dict[str, object]:
    return extract_json_object(
        call_openai_compatible_chat(
            base_url=base_url,
            api_key=api_key,
            model=model,
            temperature=temperature,
            timeout_sec=timeout_sec,
            messages=messages,
        )
    )


def build_node_prompt(node_row: dict, evidence_row: dict, engineering_score: float, key_node_type: str) -> List[Dict[str, str]]:
    system = (
        "You are reranking a power-plant candidate set for top-50 selection. "
        "Do not invent engineering facts. "
        "Only make a small adjustment around the given engineering score and return concise JSON. "
        "Return strict JSON only."
    )
    payload = {
        "node_id": node_row.get("node_id", ""),
        "name": node_row.get("name", ""),
        "base_structure_score": to_float(node_row.get("pyramid_final_importance_score")),
        "engineering_external_score": engineering_score,
        "suggested_role": key_node_type,
        "official_role": evidence_row.get("official_role", ""),
        "cross_region_role": evidence_row.get("cross_region_role", ""),
        "project_significance": evidence_row.get("project_significance", ""),
        "generation_evacuator_role": evidence_row.get("generation_evacuator_role", ""),
        "capacity_mw": evidence_row.get("capacity_mw", ""),
    }
    instruction = (
        "Return JSON with keys calibrated_score and decision_summary. "
        "calibrated_score must stay within plus/minus 0.05 of engineering_external_score. "
        "decision_summary must be under 18 words."
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": instruction + "\n" + json.dumps(payload, ensure_ascii=False)},
    ]


def parse_args() -> argparse.Namespace:
    root = repo_root()
    default_config = root / "config" / "llm_config.flash.runtime.json"
    parser = argparse.ArgumentParser(description="Build engineering-oriented rerank outputs for pyramid power plant rankings.")
    parser.add_argument("--config", default=str(default_config), help="Path to LLM config JSON.")
    parser.add_argument("--dotenv", default=str(root / ".env"), help="Optional dotenv file path.")
    parser.add_argument(
        "--structure-csv",
        default=str(root / "output" / "pyramid_rankings_v31" / "power_plants" / "power_plants_structure_ranking_v31.csv"),
        help="Path to the structure ranking CSV.",
    )
    parser.add_argument(
        "--external-evidence",
        default=str(root / "input" / "power_plant_external_node_evidence_v31.csv"),
        help="Path to the power plant external evidence CSV.",
    )
    parser.add_argument(
        "--output-csv",
        default=str(root / "output" / "pyramid_rankings_v31" / "power_plants" / "power_plants_llm_rerank_v31.csv"),
        help="Path to the formal rerank CSV.",
    )
    parser.add_argument(
        "--candidate-csv",
        default=str(root / "output" / "pyramid_rankings_v31" / "candidate_lists" / "power_plants" / "power_plants_external_evidence_candidate_unique_v31.csv"),
        help="Previously selected candidate batch to rerank.",
    )
    parser.add_argument(
        "--enable-llm-calibration",
        action="store_true",
        help="Enable DeepSeek calibration around the explicit engineering score. Disabled by default for stability.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Generate outputs without calling the LLM API.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    load_dotenv(Path(args.dotenv))
    config = load_json_config(Path(args.config))
    base_url = str(config["base_url"])
    api_key = os.getenv("DSV4PRO_API_KEY") or str(config["api_key"])
    model = str(config["model"])
    temperature = float(config.get("temperature", 0.2))
    timeout_sec = int(config.get("timeout_sec", 120))

    structure_rows = read_csv_rows(Path(args.structure_csv), encoding="utf-8-sig")
    evidence_rows = read_csv_rows(Path(args.external_evidence), encoding="utf-8-sig")
    evidence_map = attach_external_evidence_scores(evidence_rows)
    candidate_path = Path(args.candidate_csv)
    evidence_candidate_ids = set()
    if candidate_path.exists():
        candidate_rows = read_csv_rows(candidate_path, encoding="utf-8-sig")
        evidence_candidate_ids = {row.get("node_id", "") for row in candidate_rows if row.get("node_id")}
    else:
        evidence_candidate_ids = {node_id for node_id in evidence_map}

    output_rows = []
    for idx, node_row in enumerate(structure_rows, start=1):
        base_score = to_float(node_row.get("pyramid_final_importance_score"))
        evidence_row = evidence_map.get(node_row.get("node_id", ""), {})
        has_real_evidence = is_external_evidence_for_llm(evidence_row)
        engineering_score = to_float(evidence_row.get("external_importance_score")) if has_real_evidence else 0.0
        evidence_confidence = to_float(evidence_row.get("external_confidence")) if has_real_evidence else 0.25
        key_node_type = classify_power_plant_type(str(node_row.get("name", "")), evidence_row) if has_real_evidence else "general_generation"
        in_llm_candidate_set = node_row.get("node_id", "") in evidence_candidate_ids

        if has_real_evidence:
            calibrated_score = engineering_score
            rationale = build_engineering_summary(evidence_row, key_node_type)
            if in_llm_candidate_set:
                calibrated_score, proxy_reason = proxy_reviewer_adjustment(
                    node_row=node_row,
                    evidence_row=evidence_row,
                    engineering_score=engineering_score,
                    key_node_type=key_node_type,
                )
                rationale = f"{build_engineering_summary(evidence_row, key_node_type)} [{proxy_reason}]"
            if in_llm_candidate_set and args.enable_llm_calibration and not args.dry_run:
                try:
                    llm_result = request_json_object(
                        base_url=base_url,
                        api_key=api_key,
                        model=model,
                        temperature=temperature,
                        timeout_sec=timeout_sec,
                        messages=build_node_prompt(node_row, evidence_row, engineering_score, key_node_type),
                    )
                    llm_value = clamp(to_float(llm_result.get("calibrated_score")), engineering_score - 0.05, engineering_score + 0.05)
                    calibrated_score = clamp(llm_value, 0.0, 0.995)
                    rationale = str(llm_result.get("decision_summary", "")).strip() or rationale
                except Exception:
                    pass
        else:
            calibrated_score = 0.15
            rationale = build_low_evidence_summary()

        blended_score = clamp(
            STRUCTURE_WEIGHT_DEFAULT * base_score + ENGINEERING_WEIGHT_DEFAULT * calibrated_score,
            0.0,
            0.995,
        )
        decision_basis = build_decision_basis(base_score, calibrated_score, has_real_evidence)
        if has_real_evidence and in_llm_candidate_set:
            decision_basis = "proxy_candidate_rerank"
        if has_real_evidence and in_llm_candidate_set and args.enable_llm_calibration and not args.dry_run:
            decision_basis = "llm_candidate_rerank"

        output_rows.append(
            {
                "rank": str(idx),
                "ranking_scope": "power_plants",
                "node_id": node_row.get("node_id", ""),
                "name": node_row.get("name", ""),
                "node_type": node_row.get("node_type", ""),
                "station_subtype": node_row.get("station_subtype", ""),
                "assigned_community_id": node_row.get("assigned_community_id", ""),
                "base_final_importance_score": f"{base_score:.6f}",
                "llm_score": f"{calibrated_score:.6f}",
                "blended_score": f"{blended_score:.6f}",
                "llm_confidence": f"{evidence_confidence:.6f}" if has_real_evidence else "0.150000",
                "decision_basis": decision_basis,
                "web_evidence_score": f"{engineering_score:.6f}" if has_real_evidence else "0.150000",
                "web_evidence_confidence": f"{evidence_confidence:.6f}" if has_real_evidence else "0.150000",
                "structure_support_score": f"{base_score:.6f}",
                "key_node_type": key_node_type,
                "llm_rationale": rationale,
            }
        )

    output_rows.sort(key=lambda row: to_float(row["blended_score"]), reverse=True)
    for idx, row in enumerate(output_rows, start=1):
        row["rank"] = str(idx)

    fieldnames = [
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
        "key_node_type",
        "llm_rationale",
    ]
    write_csv_rows(Path(args.output_csv), fieldnames, output_rows)
    print(f"Wrote power plant LLM rerank results to: {args.output_csv}")


if __name__ == "__main__":
    main()
