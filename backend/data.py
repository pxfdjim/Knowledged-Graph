from __future__ import annotations

import csv
import json
from difflib import SequenceMatcher
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GRAPH_DIR = (
    PROJECT_ROOT
    / "algorithm"
    / "graphrag-知识图谱社团划分"
    / "graphiti_output"
    / "cleaned"
)
DEFAULT_QA_FILES = (
    PROJECT_ROOT / "algorithm" / "ToG-大模型rag推理" / "ToG" / "ToG_graphiti_outputs_neo4j.jsonl",
    PROJECT_ROOT / "algorithm" / "ToG-大模型rag推理" / "ToG" / "ToG_epstein_neo4j.jsonl",
    PROJECT_ROOT / "algorithm" / "ToG-大模型rag推理" / "ToG" / "ToG_hillary_neo4j.jsonl",
)
EXPLICIT_NODE_ROOT = PROJECT_ROOT / "algorithm" / "Explicit_Node_Identification"
EXPLICIT_OUTPUT_ROOT = EXPLICIT_NODE_ROOT / "output" / "outputs"
POWERTOPOLOGY_ROOT = PROJECT_ROOT / "PowerTopology_Community_for_KG_KeyNode_v31"
KEY_NODE_SYSTEM_ROOT = PROJECT_ROOT / "KeyNodeMiningSystem"


@dataclass(frozen=True)
class Edge:
    source: str
    target: str
    relation: str


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [{str(k): ("" if v is None else str(v)) for k, v in row.items()} for row in csv.DictReader(f)]


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as f:
        return json.load(f)


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _normalize_text(value: str) -> str:
    return " ".join(value.lower().strip().split())


def _compact_record(record: dict[str, str], max_fields: int = 8) -> dict[str, str]:
    compact: dict[str, str] = {}
    for key, value in record.items():
        if value == "":
            continue
        compact[key] = value
        if len(compact) >= max_fields:
            break
    return compact


def _entity_type_from_file(path: Path) -> str:
    name = path.stem
    if name.startswith("entities_"):
        name = name.removeprefix("entities_")
    return name.lower()


class GraphDataStore:
    def __init__(
        self,
        graph_dir: Path = DEFAULT_GRAPH_DIR,
        qa_files: tuple[Path, ...] = DEFAULT_QA_FILES,
        explicit_output_root: Path = EXPLICIT_OUTPUT_ROOT,
    ):
        self.graph_dir = graph_dir
        self.qa_files = qa_files
        self.explicit_output_root = explicit_output_root
        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: list[Edge] = []
        self.adjacency: dict[str, list[Edge]] = defaultdict(list)
        self.relation_counts: Counter[str] = Counter()
        self.entity_type_counts: Counter[str] = Counter()
        self.communities_by_level: dict[str, dict[str, list[dict[str, Any]]]] = {}
        self.qa_examples: list[dict[str, Any]] = []
        self.explicit_node_datasets: dict[str, dict[str, Any]] = {}
        # PowerTopology 社团划分数据
        self.pt_nodes: dict[str, dict[str, Any]] = {}
        self.pt_edges: list[Edge] = []
        self.pt_adjacency: dict[str, list[Edge]] = defaultdict(list)
        self.pt_communities: dict[str, list[dict[str, Any]]] = {}
        self.pt_importance: dict[str, dict[str, Any]] = {}
        self.pt_plant_evidence: list[dict[str, str]] = []
        self.pt_quality_report: dict[str, Any] = {}
        self._load()

    def _load(self) -> None:
        self._load_entities()
        self._load_relations()
        self._load_communities()
        self._load_qa_examples()
        self._load_explicit_node_results()
        self._load_powertopology()

    def _load_entities(self) -> None:
        for path in sorted(self.graph_dir.glob("entities_*.csv")):
            entity_type = _entity_type_from_file(path)
            rows = _read_csv(path)
            for row in rows:
                node_id = row.get("Name") or row.get("Key") or next(iter(row.values()), "")
                node_id = node_id.strip()
                if not node_id:
                    continue
                existing = self.nodes.setdefault(
                    node_id,
                    {"id": node_id, "label": node_id, "types": set(), "properties": {}},
                )
                existing["types"].add(entity_type)
                existing["properties"].update(_compact_record(row))

        for node in self.nodes.values():
            node["types"] = sorted(node["types"])
            for entity_type in node["types"]:
                self.entity_type_counts[entity_type] += 1

    def _load_relations(self) -> None:
        path = self.graph_dir / "relations.csv"
        if not path.exists():
            return

        for row in _read_csv(path):
            source = (row.get("Head") or row.get("source") or row.get("Source") or "").strip()
            target = (row.get("Tail") or row.get("target") or row.get("Target") or "").strip()
            relation = (row.get("Relation") or row.get("relation") or "").strip() or "RELATED"
            if not source or not target:
                continue

            self._ensure_node(source)
            self._ensure_node(target)
            edge = Edge(source=source, target=target, relation=relation)
            reverse = Edge(source=target, target=source, relation=f"{relation} [reverse]")
            self.edges.append(edge)
            self.adjacency[source].append(edge)
            self.adjacency[target].append(reverse)
            self.relation_counts[relation] += 1

    def _ensure_node(self, node_id: str) -> None:
        self.nodes.setdefault(
            node_id,
            {"id": node_id, "label": node_id, "types": ["unknown"], "properties": {}},
        )

    def _load_communities(self) -> None:
        for level in ("level0", "level1", "final"):
            path = self.graph_dir / f"community_assignments_{level}.csv"
            if not path.exists():
                continue
            grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for row in _read_csv(path):
                community_id = row.get("community_id", "").strip()
                node_id = row.get("node_id", "").strip()
                if not community_id or not node_id:
                    continue
                grouped[community_id].append(
                    {
                        "id": node_id,
                        "type": row.get("entity_type_hint", "") or self.primary_type(node_id),
                    }
                )
            self.communities_by_level[level] = dict(grouped)

    def _load_qa_examples(self) -> None:
        seen: set[tuple[str, str]] = set()
        for file_path in self.qa_files:
            if not file_path.exists():
                continue
            with file_path.open("r", encoding="utf-8") as f:
                for line_no, line in enumerate(f, start=1):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    question = str(item.get("question", "")).strip()
                    result = str(item.get("results", "")).strip()
                    if not question or not result:
                        continue
                    key = (question, result)
                    if key in seen:
                        continue
                    seen.add(key)
                    self.qa_examples.append(
                        {
                            "id": len(self.qa_examples),
                            "source_file": str(file_path.relative_to(PROJECT_ROOT)),
                            "line": line_no,
                            "question": question,
                            "result": result,
                            "reasoning_chains": item.get("reasoning_chains", []),
                        }
                    )

    def _load_explicit_node_results(self) -> None:
        if not self.explicit_output_root.exists():
            return

        for dataset_dir in sorted(path for path in self.explicit_output_root.iterdir() if path.is_dir()):
            frontend_dir = dataset_dir / "frontend"
            rankings_path = frontend_dir / "node_rankings.json"
            summary_path = frontend_dir / "summary.json"
            raw_nodes_path = dataset_dir / "raw" / "nodes.csv"
            raw_edges_path = dataset_dir / "raw" / "semantic_edges.csv"
            if not rankings_path.exists() or not summary_path.exists():
                continue

            rankings = _read_json(rankings_path)
            summary = _read_json(summary_path)
            manifest = _read_json(dataset_dir / "manifest.json") if (dataset_dir / "manifest.json").exists() else {}
            raw_nodes = _read_csv(raw_nodes_path) if raw_nodes_path.exists() else []
            raw_edges = _read_csv(raw_edges_path) if raw_edges_path.exists() else []
            nodes_by_id = {row.get("entity_id", ""): row for row in raw_nodes if row.get("entity_id")}
            type_counts = Counter((row.get("type") or "Unknown").strip() or "Unknown" for row in raw_nodes)
            graph_nodes = {
                row.get("entity_id", ""): {
                    "id": row.get("entity_id", ""),
                    "label": row.get("name") or row.get("entity_id", ""),
                    "types": [row.get("type") or "Unknown"],
                    "properties": _compact_record(row, max_fields=10),
                }
                for row in raw_nodes
                if row.get("entity_id")
            }
            graph_edges: list[Edge] = []
            graph_adjacency: dict[str, list[Edge]] = defaultdict(list)
            for row in raw_edges:
                source = (row.get("source") or "").strip()
                target = (row.get("target") or "").strip()
                if not source or not target:
                    continue
                graph_nodes.setdefault(
                    source,
                    {"id": source, "label": source, "types": [row.get("source_type") or "Unknown"], "properties": {}},
                )
                graph_nodes.setdefault(
                    target,
                    {"id": target, "label": target, "types": [row.get("target_type") or "Unknown"], "properties": {}},
                )
                edge = Edge(source=source, target=target, relation="语义关联")
                reverse = Edge(source=target, target=source, relation="语义关联 [reverse]")
                graph_edges.append(edge)
                graph_adjacency[source].append(edge)
                graph_adjacency[target].append(reverse)

            self.explicit_node_datasets[dataset_dir.name] = {
                "dataset": dataset_dir.name,
                "summary": summary,
                "manifest": manifest,
                "rankings": rankings,
                "nodes_by_id": nodes_by_id,
                "type_counts": dict(type_counts.most_common()),
                "graph_nodes": graph_nodes,
                "graph_edges": graph_edges,
                "graph_adjacency": graph_adjacency,
                "paths": {
                    "output_dir": str(dataset_dir.relative_to(PROJECT_ROOT)),
                    "rankings": str(rankings_path.relative_to(PROJECT_ROOT)),
                    "summary": str(summary_path.relative_to(PROJECT_ROOT)),
                },
            }

    def primary_type(self, node_id: str) -> str:
        node = self.nodes.get(node_id)
        if not node:
            return "unknown"
        types = node.get("types") or ["unknown"]
        return types[0]

    def overview(self) -> dict[str, Any]:
        return {
            "graph_dir": str(self.graph_dir.relative_to(PROJECT_ROOT)),
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
            "entity_types": dict(self.entity_type_counts.most_common()),
            "relation_types": dict(self.relation_counts.most_common()),
            "community_levels": {
                level: {
                    "community_count": len(groups),
                    "assigned_node_count": sum(len(nodes) for nodes in groups.values()),
                }
                for level, groups in self.communities_by_level.items()
            },
            "qa_example_count": len(self.qa_examples),
            "explicit_node_dataset_count": len(self.explicit_node_datasets),
            "powertopology": self.pt_overview(),
        }

    def _graph_context(
        self,
        dataset: str | None = None,
    ) -> tuple[dict[str, dict[str, Any]], list[Edge], dict[str, list[Edge]]]:
        if dataset and dataset != "current" and dataset in self.explicit_node_datasets:
            graph = self.explicit_node_datasets[dataset]
            return graph["graph_nodes"], graph["graph_edges"], graph["graph_adjacency"]
        return self.nodes, self.edges, self.adjacency

    def graph_datasets(self) -> list[dict[str, Any]]:
        labels = {"current": "综合图谱", "ep": "爱泼斯坦数据集", "hillary": "希拉里数据集"}
        items = [
            {
                "id": "current",
                "label": labels["current"],
                "node_count": len(self.nodes),
                "edge_count": len(self.edges),
            }
        ]
        for dataset_name, dataset in sorted(self.explicit_node_datasets.items()):
            items.append(
                {
                    "id": dataset_name,
                    "label": labels.get(dataset_name, dataset_name),
                    "node_count": len(dataset["graph_nodes"]),
                    "edge_count": len(dataset["graph_edges"]),
                }
            )
        return items

    def search_entities(
        self,
        query: str,
        limit: int = 20,
        entity_type: str | None = None,
        dataset: str | None = None,
    ) -> list[dict[str, Any]]:
        needle = query.strip().lower()
        if not needle:
            return []

        nodes, _, adjacency = self._graph_context(dataset)
        matches: list[tuple[int, str, dict[str, Any]]] = []
        for node_id, node in nodes.items():
            node_types = [str(item).lower() for item in node.get("types", [])]
            if entity_type and entity_type.lower() not in node_types:
                continue
            haystack = node_id.lower()
            pos = haystack.find(needle)
            if pos < 0:
                continue
            score = 0 if haystack == needle else 1 if haystack.startswith(needle) else 2
            matches.append((score, node_id.lower(), self.node_summary(node_id, dataset=dataset, adjacency=adjacency)))
        matches.sort(key=lambda item: (item[0], item[1]))
        return [item[2] for item in matches[:limit]]

    def featured_entities(
        self,
        dataset: str | None = None,
        limit: int = 20,
        query: str | None = None,
        min_degree: int = 3,
    ) -> list[dict[str, Any]]:
        nodes, _, adjacency = self._graph_context(dataset)
        needle = query.strip().lower() if query else ""
        rows: list[tuple[int, int, str, dict[str, Any]]] = []
        for node_id, node in nodes.items():
            label = str(node.get("label") or node_id)
            if needle and needle not in node_id.lower() and needle not in label.lower():
                continue
            degree = len(adjacency.get(node_id, []))
            if degree < min_degree:
                continue
            primary_type = str((node.get("types") or ["unknown"])[0]).lower()
            type_score = 3 if "person" in primary_type else 2 if primary_type in {"organization", "topic", "event"} else 1
            rows.append((type_score, degree, label.lower(), self.node_summary(node_id, dataset=dataset, adjacency=adjacency)))
        rows.sort(key=lambda item: (-item[0], -item[1], item[2]))
        return [item[3] for item in rows[: max(1, min(limit, 100))]]

    def node_summary(
        self,
        node_id: str,
        dataset: str | None = None,
        adjacency: dict[str, list[Edge]] | None = None,
    ) -> dict[str, Any]:
        nodes, _, graph_adjacency = self._graph_context(dataset)
        adjacency = adjacency or graph_adjacency
        node = nodes.get(node_id)
        if not node:
            return {"id": node_id, "label": node_id, "types": ["unknown"], "degree": 0, "properties": {}}
        return {
            "id": node_id,
            "label": node.get("label", node_id),
            "types": node.get("types", ["unknown"]),
            "degree": len(adjacency.get(node_id, [])) or _to_int(node.get("properties", {}).get("degree")),
            "properties": node.get("properties", {}),
        }

    def subgraph(
        self,
        entity: str,
        depth: int = 1,
        limit: int = 200,
        dataset: str | None = None,
        min_neighbor_degree: int = 0,
    ) -> dict[str, Any]:
        nodes, _, adjacency = self._graph_context(dataset)
        if entity not in nodes:
            return {"root": entity, "nodes": [], "edges": [], "found": False}

        depth = max(0, min(depth, 4))
        limit = max(1, min(limit, 1000))
        min_neighbor_degree = max(0, min(min_neighbor_degree, 50))
        visited = {entity}
        queue: deque[tuple[str, int]] = deque([(entity, 0)])
        out_edges: list[Edge] = []

        while queue and len(visited) < limit:
            current, current_depth = queue.popleft()
            if current_depth >= depth:
                continue
            for edge in adjacency.get(current, []):
                if edge.relation.endswith("[reverse]"):
                    continue
                if edge.target != entity and len(adjacency.get(edge.target, [])) < min_neighbor_degree:
                    continue
                out_edges.append(edge)
                if edge.target not in visited and len(visited) < limit:
                    visited.add(edge.target)
                    queue.append((edge.target, current_depth + 1))

        visible = set(visited)
        edges = [
            {"source": edge.source, "target": edge.target, "relation": edge.relation}
            for edge in out_edges
            if edge.source in visible and edge.target in visible
        ]
        return {
            "root": entity,
            "found": True,
            "nodes": [self.node_summary(node_id, dataset=dataset, adjacency=adjacency) for node_id in sorted(visible)],
            "edges": edges,
        }

    def shortest_path(self, source: str, target: str, max_depth: int = 4, dataset: str | None = None) -> dict[str, Any]:
        nodes, _, adjacency = self._graph_context(dataset)
        if source not in nodes or target not in nodes:
            return {"found": False, "reason": "source_or_target_not_found", "path": []}

        max_depth = max(1, min(max_depth, 8))
        queue: deque[tuple[str, list[Edge]]] = deque([(source, [])])
        visited = {source}

        while queue:
            current, path = queue.popleft()
            if len(path) >= max_depth:
                continue
            for edge in adjacency.get(current, []):
                next_node = edge.target
                if next_node in visited:
                    continue
                next_path = path + [edge]
                if next_node == target:
                    return {
                        "found": True,
                        "path": [
                            {"source": item.source, "target": item.target, "relation": item.relation}
                            for item in next_path
                        ],
                    }
                visited.add(next_node)
                queue.append((next_node, next_path))

        return {"found": False, "reason": "path_not_found_within_max_depth", "path": []}

    def communities(self, level: str = "final", community_id: str | None = None, limit: int = 50) -> dict[str, Any]:
        level = level if level in self.communities_by_level else "final"
        groups = self.communities_by_level.get(level, {})
        limit = max(1, min(limit, 500))

        if community_id is not None:
            nodes = groups.get(str(community_id), [])
            theme = self._community_theme(nodes)
            return {
                "level": level,
                "community_id": str(community_id),
                "node_count": len(nodes),
                **theme,
                "nodes": nodes[:limit],
            }

        summaries = sorted(
            (
                {
                    "community_id": cid,
                    "node_count": len(nodes),
                    "sample_nodes": nodes[:5],
                    **self._community_theme(nodes),
                }
                for cid, nodes in groups.items()
            ),
            key=lambda item: (-item["node_count"], item["community_id"]),
        )
        return {"level": level, "communities": summaries[:limit], "total": len(summaries)}

    def _community_theme(self, nodes: list[dict[str, Any]]) -> dict[str, Any]:
        type_counts = Counter(str(node.get("type") or "unknown").lower() for node in nodes)
        topic_nodes = [str(node["id"]) for node in nodes if str(node.get("type", "")).lower() == "topic"]
        ranked_nodes = sorted(
            (str(node["id"]) for node in nodes),
            key=lambda node_id: len(self.adjacency.get(node_id, [])),
            reverse=True,
        )
        representatives = ranked_nodes[:3]
        theme_nodes = topic_nodes[:3] or representatives[:3]
        theme = " / ".join(theme_nodes) if theme_nodes else "未命名社区"
        dominant_types = dict(type_counts.most_common(4))
        return {
            "theme": theme,
            "basis": "按图谱连接密度划分；主题由社区内 Topic 节点、主要实体类型和高连接代表节点自动概括",
            "dominant_types": dominant_types,
            "representative_nodes": representatives,
        }

    def qa_list(self, limit: int = 20, query: str | None = None) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        examples = self.qa_examples
        if query:
            needle = query.lower()
            examples = [
                item
                for item in examples
                if needle in item["question"].lower() or needle in item["result"].lower()
            ]
        examples = sorted(examples, key=lambda item: (not bool(item.get("reasoning_chains")), item["id"]))
        return examples[:limit]

    def qa_detail(self, example_id: int) -> dict[str, Any] | None:
        if example_id < 0 or example_id >= len(self.qa_examples):
            return None
        return self.qa_examples[example_id]

    def qa_answer(self, question: str) -> dict[str, Any]:
        query = _normalize_text(question)
        if not query:
            return {"matched": False, "reason": "empty_question"}

        best_item: dict[str, Any] | None = None
        best_score = 0.0
        exact = False
        query_tokens = set(query.split())

        for item in self.qa_examples:
            candidate = _normalize_text(str(item.get("question", "")))
            if not candidate:
                continue
            if candidate == query:
                score = 1.0
                exact = True
                if (
                    best_item is None
                    or best_score < score
                    or (best_score == score and item.get("reasoning_chains") and not best_item.get("reasoning_chains"))
                ):
                    best_item = item
                    best_score = score
                continue

            candidate_tokens = set(candidate.split())
            token_overlap = len(query_tokens & candidate_tokens) / max(1, len(query_tokens | candidate_tokens))
            sequence_score = SequenceMatcher(None, query, candidate).ratio()
            contains_score = 0.92 if query in candidate or candidate in query else 0.0
            score = max(sequence_score, token_overlap, contains_score)
            chain_bonus = 0.03 if item.get("reasoning_chains") else 0.0
            comparable_score = min(0.999, score + chain_bonus)
            if comparable_score > best_score:
                best_item = item
                best_score = comparable_score

        if best_item is None or best_score < 0.28:
            return {
                "matched": False,
                "reason": "no_saved_question_matched",
                "score": best_score,
                "question": question,
            }

        return {
            "matched": True,
            "exact": exact,
            "score": round(best_score, 4),
            "item": best_item,
        }

    def explicit_datasets(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for dataset_name, dataset in sorted(self.explicit_node_datasets.items()):
            summary = dataset["summary"]
            manifest = dataset["manifest"]
            items.append(
                {
                    "dataset": dataset_name,
                    "algorithm": manifest.get("algorithm", "matrix_projection_guided_topic_sensitive_pagerank"),
                    "node_count": _to_int(summary.get("node_count")),
                    "edge_count": _to_int(summary.get("edge_count")),
                    "top_node": summary.get("top_node"),
                    "top_node_score": _to_float(summary.get("top_node_score")),
                    "source_type": summary.get("source_type"),
                    "ranking_types": list(dataset["rankings"].keys()),
                    "type_counts": dataset["type_counts"],
                    "paths": dataset["paths"],
                }
            )
        return items

    def explicit_summary(self, dataset_name: str) -> dict[str, Any] | None:
        dataset = self.explicit_node_datasets.get(dataset_name)
        if dataset is None:
            return None
        return {
            "dataset": dataset_name,
            "summary": dataset["summary"],
            "manifest": dataset["manifest"],
            "ranking_types": list(dataset["rankings"].keys()),
            "type_counts": dataset["type_counts"],
            "paths": dataset["paths"],
        }

    def explicit_rankings(
        self,
        dataset_name: str,
        ranking: str = "matrix_pgtspr_top",
        limit: int = 50,
        query: str | None = None,
        entity_type: str | None = None,
    ) -> dict[str, Any] | None:
        dataset = self.explicit_node_datasets.get(dataset_name)
        if dataset is None:
            return None

        rankings = dataset["rankings"]
        ranking_name = ranking if ranking in rankings else "matrix_pgtspr_top"
        rows = list(rankings.get(ranking_name, []))
        needle = query.strip().lower() if query else ""
        wanted_type = entity_type.strip().lower() if entity_type else ""
        nodes_by_id = dataset["nodes_by_id"]

        items: list[dict[str, Any]] = []
        for index, item in enumerate(rows, start=1):
            entity_id = str(item.get("entity_id", ""))
            node = nodes_by_id.get(entity_id, {})
            node_type = str(item.get("type") or node.get("type") or "Unknown")
            name = str(item.get("name") or node.get("name") or entity_id)
            if needle and needle not in entity_id.lower() and needle not in name.lower():
                continue
            if wanted_type and wanted_type != node_type.lower():
                continue
            items.append(
                {
                    "rank": index,
                    "entity_id": entity_id,
                    "name": name,
                    "type": node_type,
                    "score": _to_float(item.get("score")),
                    "metrics": {
                        "matrix_pgtspr": _to_float(node.get("matrix_pgtspr")),
                        "projection_prior": _to_float(node.get("projection_prior")),
                        "teleport_prior": _to_float(node.get("teleport_prior")),
                        "degree": _to_int(node.get("degree")),
                        "in_degree": _to_int(node.get("in_degree")),
                        "out_degree": _to_int(node.get("out_degree")),
                    },
                }
            )
            if len(items) >= limit:
                break

        return {
            "dataset": dataset_name,
            "ranking": ranking_name,
            "items": items,
            "total_available": len(rows),
        }

    def explicit_node_detail(self, dataset_name: str, entity_id: str) -> dict[str, Any] | None:
        dataset = self.explicit_node_datasets.get(dataset_name)
        if dataset is None:
            return None
        row = dataset["nodes_by_id"].get(entity_id)
        if row is None:
            return None
        return {
            "dataset": dataset_name,
            "entity_id": entity_id,
            "name": row.get("name") or entity_id,
            "type": row.get("type") or "Unknown",
            "metrics": {
                "matrix_pgtspr": _to_float(row.get("matrix_pgtspr")),
                "projection_prior": _to_float(row.get("projection_prior")),
                "type_prior": _to_float(row.get("type_prior")),
                "teleport_prior": _to_float(row.get("teleport_prior")),
                "weighted_out_degree": _to_float(row.get("weighted_out_degree")),
                "degree": _to_int(row.get("degree")),
                "in_degree": _to_int(row.get("in_degree")),
                "out_degree": _to_int(row.get("out_degree")),
                "matrix_rank": _to_int(row.get("matrix_rank")),
            },
            "raw": row,
        }



    # ──────────────────────────────────────────────
    #  PowerTopology 社团划分 & 关键节点评分
    # ──────────────────────────────────────────────
    def _load_powertopology(self) -> None:
        """加载 PowerTopology 社团划分结果和关键节点评分数据"""
        if not POWERTOPOLOGY_ROOT.exists():
            return

        # 1. 加载节点
        nodes_path = POWERTOPOLOGY_ROOT / "nodes.csv"
        if nodes_path.exists():
            for row in _read_csv(nodes_path):
                node_id = (row.get("node_id") or "").strip()
                if not node_id:
                    continue
                self.pt_nodes[node_id] = {
                    "id": node_id,
                    "name": row.get("name", ""),
                    "label": row.get("name", "") or node_id,
                    "type": row.get("node_type", "unknown"),
                    "lon": _to_float(row.get("lon")),
                    "lat": _to_float(row.get("lat")),
                    "voltage_kv": _to_float(row.get("voltage_kv")),
                    "voltage_list": row.get("voltage_list", ""),
                    "capacity_mw": _to_float(row.get("capacity_mw")),
                    "province": row.get("adprovince", ""),
                    "city": row.get("adcity", ""),
                    "district": row.get("addistrict", ""),
                    "degree": _to_int(row.get("degree")),
                    "weighted_degree": _to_float(row.get("weighted_degree")),
                    "pagerank": _to_float(row.get("pagerank")),
                    "betweenness_approx": _to_float(row.get("betweenness_approx")),
                    "properties": _compact_record(row, max_fields=12),
                }

        # 2. 加载分析边
        edges_path = POWERTOPOLOGY_ROOT / "analysis_edges.csv"
        if edges_path.exists():
            for row in _read_csv(edges_path):
                source = (row.get("source") or row.get("from") or "").strip()
                target = (row.get("target") or row.get("to") or "").strip()
                if not source or not target:
                    continue
                relation = (row.get("relation") or row.get("type") or "CONNECTED").strip()
                edge = Edge(source=source, target=target, relation=relation)
                self.pt_edges.append(edge)
                self.pt_adjacency[source].append(edge)
                reverse = Edge(source=target, target=source, relation=f"{relation} [reverse]")
                self.pt_adjacency[target].append(reverse)
                self.pt_nodes.setdefault(source, {"id": source, "name": source, "label": source, "type": "unknown", "properties": {}})
                self.pt_nodes.setdefault(target, {"id": target, "name": target, "label": target, "type": "unknown", "properties": {}})

        # 3. 加载社团划分结果
        communities_path = POWERTOPOLOGY_ROOT / "station_communities_fused_balanced_r01.csv"
        if communities_path.exists():
            grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for row in _read_csv(communities_path):
                node_id = (row.get("node_id") or "").strip()
                community_id = (row.get("community_id") or "").strip()
                if not node_id or not community_id:
                    continue
                base_node = self.pt_nodes.get(node_id, {})
                if node_id in self.pt_nodes:
                    self.pt_nodes[node_id]["community_id"] = community_id
                grouped[community_id].append({
                    "id": node_id,
                    "name": base_node.get("name") or row.get("name") or node_id,
                    "type": row.get("node_type") or base_node.get("type", "unknown"),
                    "voltage_kv": _to_float(row.get("voltage_kv") or base_node.get("voltage_kv")),
                    "province": row.get("adprovince") or base_node.get("province", ""),
                    "city": row.get("adcity") or base_node.get("city", ""),
                    "district": row.get("addistrict") or base_node.get("district", ""),
                    "degree": _to_int(row.get("degree") or base_node.get("degree")),
                    "importance_score": _to_float(row.get("importance_score") or base_node.get("importance_score")),
                })
            self.pt_communities = dict(grouped)

        # 4. 加载关键节点评分
        importance_path = POWERTOPOLOGY_ROOT / "importance_v31_enhanced.csv"
        if importance_path.exists():
            for row in _read_csv(importance_path):
                node_id = (row.get("node_id") or "").strip()
                if not node_id:
                    continue
                self.pt_importance[node_id] = {
                    "degree": _to_int(row.get("degree")),
                    "weighted_degree": _to_float(row.get("weighted_degree")),
                    "pagerank": _to_float(row.get("pagerank")),
                    "betweenness_approx": _to_float(row.get("betweenness_approx")),
                    "importance_score": _to_float(row.get("importance_score")),
                    "final_importance_score": _to_float(row.get("final_importance_score")),
                    "topology_core_score": _to_float(row.get("topology_core_score")),
                    "boundary_gateway_score": _to_float(row.get("boundary_gateway_score")),
                    "voltage_hub_score": _to_float(row.get("voltage_hub_score")),
                    "source_access_score": _to_float(row.get("source_access_score")),
                    "betweenness_score": _to_float(row.get("betweenness_score")),
                    "community_id": row.get("community_id", ""),
                    "inter_community_edge_count": _to_int(row.get("inter_community_edge_count")),
                    "neighbor_community_count": _to_int(row.get("neighbor_community_count")),
                    "participation_coefficient": _to_float(row.get("participation_coefficient")),
                }
                if node_id in self.pt_nodes:
                    self.pt_nodes[node_id].update({
                        "degree": _to_int(row.get("degree")),
                        "weighted_degree": _to_float(row.get("weighted_degree")),
                        "pagerank": _to_float(row.get("pagerank")),
                        "betweenness_approx": _to_float(row.get("betweenness_approx")),
                        "importance_score": _to_float(row.get("importance_score")),
                        "final_importance_score": _to_float(row.get("final_importance_score")),
                        "community_id": row.get("community_id", ""),
                    })

        # 5. 加载电厂线路证据
        evidence_path = POWERTOPOLOGY_ROOT / "plant_line_evidence.csv"
        if evidence_path.exists():
            for row in _read_csv(evidence_path):
                self.pt_plant_evidence.append(dict(row))

        # 6. 加载质量报告
        quality_path = POWERTOPOLOGY_ROOT / "quality_report.json"
        if quality_path.exists():
            self.pt_quality_report = _read_json(quality_path)

    def pt_overview(self) -> dict[str, Any]:
        """PowerTopology 数据概览"""
        type_counts = Counter(str(node.get("type") or "unknown") for node in self.pt_nodes.values())
        provinces = {str(node.get("province")) for node in self.pt_nodes.values() if node.get("province")}
        return {
            "node_count": len(self.pt_nodes),
            "edge_count": len(self.pt_edges),
            "type_counts": dict(type_counts.most_common()),
            "province_count": len(provinces),
            "community_count": len(self.pt_communities),
            "importance_node_count": len(self.pt_importance),
            "plant_evidence_count": len(self.pt_plant_evidence),
            "quality": self.pt_quality_report,
        }

    def pt_community_list(self, limit: int = 50) -> dict[str, Any]:
        """列出所有社团"""
        def community_summary(cid: str, nodes: list[dict[str, Any]]) -> dict[str, Any]:
            type_counts = Counter(str(node.get("type") or "unknown") for node in nodes)
            provinces = sorted({str(node.get("province")) for node in nodes if node.get("province")})
            ranked = sorted(nodes, key=lambda node: _to_float(node.get("importance_score")), reverse=True)
            top_node = ranked[0] if ranked else {}
            return {
                "community_id": cid,
                "node_count": len(nodes),
                "type_counts": dict(type_counts.most_common()),
                "province_count": len(provinces),
                "provinces": provinces[:6],
                "top_node": top_node.get("name") or top_node.get("id") or "",
                "top_importance": _to_float(top_node.get("importance_score")),
                "sample_nodes": ranked[:5] if ranked else nodes[:5],
            }

        limit = max(1, min(limit, 200))
        summaries = sorted(
            (community_summary(cid, nodes) for cid, nodes in self.pt_communities.items()),
            key=lambda item: (-item["node_count"], item["community_id"]),
        )
        return {"communities": summaries[:limit], "total": len(summaries)}

    def pt_community_detail(self, community_id: str, limit: int = 200) -> dict[str, Any] | None:
        """获取某个社团的详细信息"""
        nodes = self.pt_communities.get(community_id)
        if nodes is None:
            return None
        limit = max(1, min(limit, 500))
        enriched_nodes = []
        for node in nodes:
            node_id = str(node.get("id") or "")
            base = self.pt_nodes.get(node_id, {})
            importance = self.pt_importance.get(node_id, {})
            enriched_nodes.append({**node, **base, **importance})
        enriched_nodes.sort(key=lambda node: _to_float(node.get("final_importance_score") or node.get("importance_score")), reverse=True)
        type_counts = Counter(str(node.get("type") or "unknown") for node in enriched_nodes)
        return {
            "community_id": community_id,
            "node_count": len(nodes),
            "type_counts": dict(type_counts.most_common()),
            "nodes": enriched_nodes[:limit],
        }

    def pt_node_detail(self, node_id: str) -> dict[str, Any] | None:
        """获取 PowerTopology 中某个节点的详情"""
        node = self.pt_nodes.get(node_id)
        if node is None:
            return None
        importance = self.pt_importance.get(node_id, {})
        return {**node, "importance": importance}

    def pt_importance_ranking(
        self,
        sort_by: str = "final_importance_score",
        limit: int = 50,
        q: str | None = None,
        node_type: str | None = None,
        province: str | None = None,
        community_id: str | None = None,
        min_voltage: float | None = None,
    ) -> dict[str, Any]:
        """获取关键节点排名"""
        allowed_sort = {
            "final_importance_score",
            "importance_score",
            "topology_core_score",
            "boundary_gateway_score",
            "voltage_hub_score",
            "source_access_score",
            "betweenness_score",
            "pagerank",
            "weighted_degree",
            "degree",
        }
        if sort_by not in allowed_sort:
            sort_by = "final_importance_score"
        limit = max(1, min(limit, 200))
        needle = q.strip().lower() if q else ""
        rows: list[dict[str, Any]] = []
        for node_id, imp in self.pt_importance.items():
            node = self.pt_nodes.get(node_id, {})
            if community_id and imp.get("community_id") != community_id:
                continue
            if node_type and str(node.get("type", "")).lower() != node_type.lower():
                continue
            if province and province not in str(node.get("province", "")):
                continue
            if min_voltage and _to_float(node.get("voltage_kv")) < min_voltage:
                continue
            name = str(node.get("name") or node_id)
            if needle and needle not in node_id.lower() and needle not in name.lower():
                continue
            rows.append({
                "node_id": node_id,
                "name": name,
                "type": node.get("type", "unknown"),
                "lon": _to_float(node.get("lon")),
                "lat": _to_float(node.get("lat")),
                "voltage_kv": _to_float(node.get("voltage_kv")),
                "province": node.get("province", ""),
                "city": node.get("city", ""),
                "district": node.get("district", ""),
                "degree": _to_int(imp.get("degree") or node.get("degree")),
                "weighted_degree": _to_float(imp.get("weighted_degree") or node.get("weighted_degree")),
                "pagerank": _to_float(imp.get("pagerank") or node.get("pagerank")),
                "community_id": imp.get("community_id", ""),
                "importance_score": imp.get("importance_score", 0),
                "final_importance_score": imp.get("final_importance_score", 0),
                "topology_core_score": imp.get("topology_core_score", 0),
                "boundary_gateway_score": imp.get("boundary_gateway_score", 0),
                "voltage_hub_score": imp.get("voltage_hub_score", 0),
                "source_access_score": imp.get("source_access_score", 0),
                "betweenness_score": imp.get("betweenness_score", 0),
                "participation_coefficient": imp.get("participation_coefficient", 0),
            })
        rows.sort(key=lambda item: _to_float(item.get(sort_by, 0)), reverse=True)
        ranked = [{**item, "rank": index + 1} for index, item in enumerate(rows)]
        return {
            "sort_by": sort_by,
            "items": ranked[:limit],
            "total_available": len(ranked),
            "returned": min(limit, len(ranked)),
        }

    def pt_geo_map(
        self,
        sort_by: str = "final_importance_score",
        limit: int = 160,
        q: str | None = None,
        node_type: str | None = "substation",
        province: str | None = None,
        community_id: str | None = None,
        min_voltage: float | None = None,
        selected_node: str | None = None,
    ) -> dict[str, Any]:
        """返回适合前端中国地图投影的关键节点和地理线路。"""
        ranking = self.pt_importance_ranking(
            sort_by=sort_by,
            limit=limit,
            q=q,
            node_type=node_type,
            province=province,
            community_id=community_id,
            min_voltage=min_voltage,
        )
        selected_ids = {
            item["node_id"]
            for item in ranking["items"]
            if _to_float(item.get("lon")) and _to_float(item.get("lat"))
        }

        needle = q.strip().lower() if q else ""

        def matches_geo_filters(node_id: str) -> bool:
            node = self.pt_nodes.get(node_id, {})
            importance = self.pt_importance.get(node_id, {})
            if community_id and importance.get("community_id") != community_id:
                return False
            if node_type and str(node.get("type", "")).lower() != node_type.lower():
                return False
            if province and province not in str(node.get("province", "")):
                return False
            if min_voltage and _to_float(node.get("voltage_kv")) < min_voltage:
                return False
            name = str(node.get("name") or node_id)
            if needle and needle not in node_id.lower() and needle not in name.lower():
                return False
            return True

        if selected_node and selected_node in self.pt_nodes and matches_geo_filters(selected_node):
            selected_ids.add(selected_node)
            for edge in self.pt_adjacency.get(selected_node, []):
                if len(selected_ids) >= max(limit + 36, 80):
                    break
                if edge.target in self.pt_nodes and matches_geo_filters(edge.target):
                    selected_ids.add(edge.target)

        nodes = []
        for node_id in selected_ids:
            node = self.pt_nodes.get(node_id, {})
            lon = _to_float(node.get("lon"))
            lat = _to_float(node.get("lat"))
            if not lon or not lat:
                continue
            importance = self.pt_importance.get(node_id, {})
            nodes.append({
                "id": node_id,
                "name": node.get("name") or node_id,
                "type": node.get("type", "unknown"),
                "lon": lon,
                "lat": lat,
                "voltage_kv": _to_float(node.get("voltage_kv")),
                "province": node.get("province", ""),
                "city": node.get("city", ""),
                "degree": _to_int(importance.get("degree") or node.get("degree")),
                "community_id": importance.get("community_id") or node.get("community_id", ""),
                "final_importance_score": _to_float(importance.get("final_importance_score") or node.get("final_importance_score")),
                "importance_score": _to_float(importance.get("importance_score") or node.get("importance_score")),
            })
        nodes.sort(key=lambda item: _to_float(item.get("final_importance_score") or item.get("importance_score")), reverse=True)

        visible_ids = {node["id"] for node in nodes}
        edges = []
        seen_edges: set[tuple[str, str]] = set()
        for edge in self.pt_edges:
            if edge.source not in visible_ids or edge.target not in visible_ids:
                continue
            source = self.pt_nodes.get(edge.source, {})
            target = self.pt_nodes.get(edge.target, {})
            source_lon = _to_float(source.get("lon"))
            source_lat = _to_float(source.get("lat"))
            target_lon = _to_float(target.get("lon"))
            target_lat = _to_float(target.get("lat"))
            if not source_lon or not source_lat or not target_lon or not target_lat:
                continue
            key = tuple(sorted((edge.source, edge.target)))
            if key in seen_edges:
                continue
            seen_edges.add(key)
            edges.append({
                "source": edge.source,
                "target": edge.target,
                "relation": edge.relation,
                "source_lon": source_lon,
                "source_lat": source_lat,
                "target_lon": target_lon,
                "target_lat": target_lat,
            })
            if len(edges) >= 360:
                break

        return {
            "bounds": {"min_lon": 73, "max_lon": 135, "min_lat": 18, "max_lat": 54},
            "nodes": nodes[: max(1, min(limit + 36, 260))],
            "edges": edges,
        }

    def pt_subgraph(
        self,
        entity: str,
        depth: int = 1,
        limit: int = 200,
    ) -> dict[str, Any]:
        """获取 PowerTopology 网络的子图"""
        if entity not in self.pt_nodes:
            return {"root": entity, "nodes": [], "edges": [], "found": False}

        depth = max(0, min(depth, 4))
        limit = max(1, min(limit, 1000))
        visited = {entity}
        queue: deque[tuple[str, int]] = deque([(entity, 0)])
        out_edges: list[Edge] = []

        while queue and len(visited) < limit:
            current, current_depth = queue.popleft()
            if current_depth >= depth:
                continue
            for edge in self.pt_adjacency.get(current, []):
                out_edges.append(edge)
                if edge.target not in visited and len(visited) < limit:
                    visited.add(edge.target)
                    queue.append((edge.target, current_depth + 1))

        visible = set(visited)
        edges = []
        seen_edges: set[tuple[str, str, str]] = set()
        for edge in out_edges:
            if edge.source not in visible or edge.target not in visible:
                continue
            relation = edge.relation.replace(" [reverse]", "")
            key = tuple(sorted((edge.source, edge.target)) + [relation])
            if key in seen_edges:
                continue
            seen_edges.add(key)
            edges.append({"source": edge.source, "target": edge.target, "relation": relation})
        nodes = []
        for node_id in sorted(visible):
            node = self.pt_nodes.get(node_id, {})
            importance = self.pt_importance.get(node_id, {})
            nodes.append({**node, "importance": importance})
        return {"root": entity, "found": True, "nodes": nodes, "edges": edges}


@lru_cache(maxsize=1)
def get_store() -> GraphDataStore:
    return GraphDataStore()
