# External Evidence Candidate Selection Rules

This document defines how `labels/evidence_candidate_nodes_top100.csv` is generated.

## Goal

Build a traceable 100-node candidate list for external evidence collection before any web search or LLM evidence extraction.

## Inputs

- `output/importance_v31_enhanced_explicit.csv`
- `output/community_summary_v31.csv`

## Selection Principles

1. Use community stratification first.
2. Give larger communities higher quotas.
3. Prefer nodes with stronger structural evidence, but keep a mix of:
   - community core nodes
   - boundary gateway nodes
   - high-voltage hub nodes
   - source-access nodes
   - uncertain but promising nodes

## Community Quota Rule

- station_count >= 500 -> quota 10
- station_count >= 300 -> quota 8
- station_count >= 150 -> quota 6
- station_count >= 80 -> quota 4
- otherwise -> quota 2

## Node Bucket Rule

Each selected node is tagged with one bucket:

- `converter_station`
- `uhv_station`
- `high_voltage_station`
- `boundary_gateway`
- `source_access`
- `voltage_hub`
- `community_core`
- `regional_bridge`
- `uncertain_core`

## Selection Reason

Each row stores a machine-readable reason, such as:

- `name_contains_converter_station`
- `voltage_ge_1000kv`
- `voltage_ge_750kv`
- `high_boundary_or_intercommunity_edge`
- `strong_source_access_score`
- `community_contains_ge800_or_high_voltage_hub`
- `topology_core_candidate`
- `multi_province_large_community`
- `needs_external_verification`

## Output Fields

The generated CSV must include:

- `candidate_rank`
- `node_id`
- `name`
- `community_id`
- `community_station_count`
- `community_province_count`
- `community_top_provinces`
- `community_top_cities`
- `node_type_bucket`
- `selection_reason`
- `selection_rule`
- `selection_confidence`
- `explicit_final_importance_score`
- `topology_core_score`
- `boundary_gateway_score`
- `voltage_hub_score`
- `source_access_score`
- `degree`
- `voltage_kv`
- `adprovince`
- `adcity`

## Intended Use

This list is only a candidate pool for external evidence collection. It is not the final ranking result.
