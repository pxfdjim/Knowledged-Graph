from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

from .schema import HeteroEdge, HeteroGraph, HeteroNode


ENTITY_SPECS = (
    ("Person", "Name", ("entities_person.csv", "node_person_properties_high.csv")),
    ("Organization", "Name", ("entities_organization.csv", "node_organization_properties_high.csv")),
    ("Event", "Name", ("entities_event.csv", "node_event_properties_high.csv")),
    ("Location", "Name", ("entities_location.csv", "node_location_properties_high.csv")),
    ("Task", "Name", ("entities_task.csv", "node_task_properties_high.csv")),
    ("Thread", "Thread_ID", ("entities_thread.csv", "node_thread_properties_high.csv")),
    ("Topic", "Name", ("entities_topic.csv", "node_topic_properties_high.csv")),
    ("Email", "Email_ID", ("entities_email.csv", "entities_emai.csv", "node_email_properties_high.csv")),
    ("Time", "Name", ("entities_time.csv", "node_time_properties_high.csv")),
)

RELATION_FILES = ("relations.csv", "hillary_high.csv", "hillary_high_1-50.csv")


def load_hetero_graph(input_dir: str | Path) -> HeteroGraph:
    input_path = Path(input_dir)
    graph_json_path = input_path / "graph.json"
    if graph_json_path.exists():
        return _load_from_graph_json(graph_json_path)

    nodes: dict[str, HeteroNode] = {}

    for entity_type, id_column, filenames in ENTITY_SPECS:
        path = _first_existing(input_path / name for name in filenames)
        if path is None:
            continue
        for row in _read_csv(path):
            entity_id = _clean(row.get(_preferred_id_value(row, id_column, entity_type)))
            if not entity_id:
                continue
            name = _clean(row.get("Name") or row.get("clean_name") or row.get(id_column) or entity_id)
            nodes.setdefault(
                entity_id,
                HeteroNode(entity_id=entity_id, name=name or entity_id, type=entity_type, attrs=dict(row)),
            )

    relation_path = _first_existing(input_path / name for name in RELATION_FILES)
    if relation_path is None:
        raise FileNotFoundError(f"No relation file found in {input_path}")

    edges: list[HeteroEdge] = []
    for row in _read_csv(relation_path):
        source = _clean(_first_non_empty(row, ("clean_head_final", "clean_head_v4", "clean_head_v3", "clean_head", "Head", "source")))
        target = _clean(_first_non_empty(row, ("clean_tail_final", "clean_tail_v4", "clean_tail_v3", "clean_tail", "Tail", "target")))
        relation = _clean(_first_non_empty(row, ("clean_relation_final", "clean_relation_v4", "clean_relation_v3", "clean_relation", "Relation", "type", "relation")))
        if not source or not target or not relation:
            continue
        weight = _safe_float(row.get("weight"), default=1.0)
        edges.append(HeteroEdge(source=source, target=target, relation=relation, weight=weight))
        if source not in nodes:
            nodes[source] = HeteroNode(source, source, _infer_missing_type(source), {})
        if target not in nodes:
            nodes[target] = HeteroNode(target, target, _infer_missing_type(target), {})

    return HeteroGraph(nodes=nodes, edges=edges)


def _load_from_graph_json(path: str | Path) -> HeteroGraph:
    with Path(path).open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    nodes: dict[str, HeteroNode] = {}
    for row in payload.get("nodes", []):
        entity_id = _clean(row.get("entity_id") or row.get("id"))
        if not entity_id:
            continue
        name = _clean(row.get("name") or row.get("label") or entity_id)
        node_type = _clean(row.get("type") or "Unknown")
        nodes[entity_id] = HeteroNode(entity_id=entity_id, name=name, type=node_type, attrs=dict(row))

    edges: list[HeteroEdge] = []
    for row in payload.get("edges", []):
        source = _clean(row.get("source"))
        target = _clean(row.get("target"))
        relation = _clean(row.get("type") or row.get("relation") or "related_to")
        if not source or not target or not relation:
            continue
        weight = _safe_float(row.get("weight"), default=1.0)
        edges.append(HeteroEdge(source=source, target=target, relation=relation, weight=weight))
        if source not in nodes:
            nodes[source] = HeteroNode(source, source, _infer_missing_type(source), {})
        if target not in nodes:
            nodes[target] = HeteroNode(target, target, _infer_missing_type(target), {})

    return HeteroGraph(nodes=nodes, edges=edges)


def _read_csv(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _first_existing(paths: Iterable[Path]) -> Path | None:
    for path in paths:
        if path.exists():
            return path
    return None


def _preferred_id_value(row: dict[str, str], id_column: str, entity_type: str) -> str:
    if entity_type == "Email":
        return "clean_email" if row.get("clean_email") else id_column
    return id_column


def _first_non_empty(row: dict[str, str], fields: tuple[str, ...]) -> str:
    for field in fields:
        value = row.get(field)
        if value not in (None, ""):
            return value
    return ""


def _clean(value: object) -> str:
    return str(value or "").strip()


def _safe_float(value: object, default: float) -> float:
    try:
        return float(value or default)
    except (TypeError, ValueError):
        return default


def _infer_missing_type(node_id: str) -> str:
    lowered = node_id.lower()
    if lowered.startswith("email:") or "@" in lowered:
        return "Email"
    return "Unknown"
