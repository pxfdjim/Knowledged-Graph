from __future__ import annotations

import csv
import json
from pathlib import Path


GRAPHITI_ENTITY_SPECS = (
    ("Person", "Name", "entities_person.csv", "node_person_properties_high.csv"),
    ("Organization", "Name", "entities_organization.csv", "node_organization_properties_high.csv"),
    ("Event", "Name", "entities_event.csv", "node_event_properties_high.csv"),
    ("Location", "Name", "entities_location.csv", "node_location_properties_high.csv"),
    ("Task", "Name", "entities_task.csv", "node_task_properties_high.csv"),
    ("Thread", "Thread_ID", "entities_thread.csv", "node_thread_properties_high.csv"),
    ("Topic", "Name", "entities_topic.csv", "node_topic_properties_high.csv"),
    ("Email", "Email_ID", "entities_email.csv", "entities_emai.csv"),
    ("Time", "Name", "entities_time.csv", "node_time_properties_high.csv"),
)


def load_dataset(input_dir: str | Path) -> tuple[list[dict], list[dict], str]:
    input_path = Path(input_dir)
    graph_json = input_path / "graph.json"
    if graph_json.exists():
        nodes, edges = _load_graph_json(graph_json)
        return nodes, edges, "graph_json"

    nodes_by_id: dict[str, dict] = {}
    for entity_type, id_column, primary_name, alternate_name in GRAPHITI_ENTITY_SPECS:
        path = _first_existing(input_path / primary_name, input_path / alternate_name)
        if path is None:
            continue
        for row in _read_csv(path):
            entity_id = str((row.get(id_column) or "").strip())
            if not entity_id:
                continue
            name = str((row.get("Name") or row.get(id_column) or entity_id).strip())
            nodes_by_id.setdefault(
                entity_id,
                {"entity_id": entity_id, "name": name, "type": entity_type},
            )

    relation_path = _first_existing(input_path / "relations.csv", input_path / "hillary_high.csv", input_path / "hillary_high_1-50.csv")
    if relation_path is None:
        raise FileNotFoundError(f"No relation file found in {input_path}")

    edges: list[dict] = []
    for row in _read_csv(relation_path):
        source = str((row.get("Head") or row.get("source") or "").strip())
        target = str((row.get("Tail") or row.get("target") or "").strip())
        relation = str((row.get("Relation") or row.get("type") or row.get("relation") or "related_to").strip())
        if not source or not target:
            continue
        edges.append(
            {
                "source": source,
                "target": target,
                "type": relation,
                "weight": float(row.get("weight", 1.0) or 1.0),
            }
        )
        nodes_by_id.setdefault(source, {"entity_id": source, "name": source, "type": "Unknown"})
        nodes_by_id.setdefault(target, {"entity_id": target, "name": target, "type": "Unknown"})

    return list(nodes_by_id.values()), edges, "graphiti_csv"


def load_projection_scores(projection_root: str | Path, dataset_name: str) -> dict[str, dict[str, float]]:
    root = Path(projection_root) / dataset_name / "projections"
    files = {
        "person_person": root / "person_person" / "node_metrics.csv",
        "event_event": root / "event_event" / "node_metrics.csv",
        "topic_topic": root / "topic_topic" / "node_metrics.csv",
        "entity_core": root / "entity_core" / "node_metrics.csv",
    }
    result: dict[str, dict[str, float]] = {}
    for name, path in files.items():
        rows = _read_csv(path)
        scores: dict[str, float] = {}
        for row in rows:
            entity_id = row.get("entity_id") or row.get("\ufeffentity_id") or row.get("name")
            if not entity_id:
                continue
            scores[str(entity_id)] = float(row.get("pagerank", 0.0) or 0.0)
        result[name] = scores
    return result


def _load_graph_json(path: str | Path) -> tuple[list[dict], list[dict]]:
    with Path(path).open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    nodes = []
    for row in payload.get("nodes", []):
        entity_id = str((row.get("entity_id") or row.get("id") or "").strip())
        if not entity_id:
            continue
        nodes.append(
            {
                "entity_id": entity_id,
                "name": str((row.get("name") or row.get("label") or entity_id).strip()),
                "type": str((row.get("type") or "Unknown").strip()),
            }
        )
    edges = []
    for row in payload.get("edges", []):
        source = str((row.get("source") or "").strip())
        target = str((row.get("target") or "").strip())
        relation = str((row.get("type") or row.get("relation") or "related_to").strip())
        if not source or not target:
            continue
        edges.append(
            {
                "source": source,
                "target": target,
                "type": relation,
                "weight": float(row.get("weight", 1.0) or 1.0),
            }
        )
    return nodes, edges


def _read_csv(path: str | Path) -> list[dict]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _first_existing(*paths: Path) -> Path | None:
    for path in paths:
        if path.exists():
            return path
    return None
