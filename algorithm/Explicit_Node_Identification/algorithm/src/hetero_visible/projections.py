from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations

import networkx as nx

from .schema import HeteroEdge, HeteroGraph


CORE_ENTITY_TYPES = {"Person", "Event", "Organization", "Location", "Task", "Topic"}
MESSAGE_TYPES = {"Email", "Thread"}
CONTENT_TYPES = {"Event", "Task", "Topic", "Organization", "Location"}
EVENT_CONTEXT_TYPES = {"Person", "Organization", "Location", "Task", "Topic", "Email", "Thread", "Time"}
TOPIC_CONTEXT_TYPES = {"Person", "Event", "Organization", "Location", "Task", "Email", "Thread", "Time"}

DIRECT_CORE_RELATIONS = {
    "AFFILIATED_WITH",
    "LOCATED_IN",
    "OCCURS_AT",
    "STARTS_AT",
    "ENDS_AT",
    "ACTIVE_AT",
    "BEFORE",
    "DUE_AT",
    "PART_OF",
    "ASSIGN",
    "DO",
    "INVOLVE_IN",
    "INITIATE_EVENT",
}

PERSON_MESSAGE_RELATIONS = {"SEND", "RECEIVE", "CC", "MENTION_PERSON"}
MESSAGE_CONTENT_RELATIONS = {"MENTION_EVENT", "ABOUT", "HAS_ATTACHMENT", "BELONG_TO", "PART_OF"}
PERSON_EVENT_RELATIONS = {"INVOLVE_IN", "INITIATE_EVENT"}

RELATION_WEIGHTS = {
    "SEND": 1.0,
    "RECEIVE": 0.9,
    "CC": 0.45,
    "MENTION_PERSON": 0.55,
    "MENTION_EVENT": 0.7,
    "ABOUT": 0.45,
    "INVOLVE_IN": 1.0,
    "INITIATE_EVENT": 1.15,
    "ASSIGN": 0.9,
    "DO": 0.9,
    "AFFILIATED_WITH": 0.85,
    "LOCATED_IN": 0.75,
    "OCCURS_AT": 0.75,
}

MAX_INTERMEDIARY_PARTICIPANTS = 80

PERSON_INTERMEDIARY_TYPE_WEIGHTS = {
    "Event": 1.0,
    "Task": 0.95,
    "Organization": 0.8,
    "Email": 0.65,
    "Thread": 0.55,
    "Topic": 0.4,
    "Location": 0.3,
}

EVENT_INTERMEDIARY_TYPE_WEIGHTS = {
    "Person": 1.0,
    "Topic": 0.9,
    "Organization": 0.8,
    "Location": 0.75,
    "Task": 0.65,
    "Email": 0.45,
    "Thread": 0.35,
    "Time": 0.3,
}

TOPIC_INTERMEDIARY_TYPE_WEIGHTS = {
    "Person": 0.95,
    "Event": 0.9,
    "Organization": 0.75,
    "Task": 0.65,
    "Email": 0.35,
    "Thread": 0.25,
    "Time": 0.2,
    "Location": 0.25,
}


@dataclass(slots=True)
class Projection:
    name: str
    graph: nx.Graph | nx.DiGraph
    description: str


def build_projections(hetero: HeteroGraph) -> list[Projection]:
    return [
        Projection("person_person", build_person_person_projection(hetero), "Person-Person weighted projection from explicit person links and shared typed intermediates."),
        Projection("event_event", build_event_event_projection(hetero), "Event-Event weighted projection from shared participants, messages, topics, locations and other typed intermediaries."),
        Projection("topic_topic", build_topic_topic_projection(hetero), "Topic-Topic weighted projection from shared people, events, organizations, messages and other typed intermediaries."),
        Projection("entity_core", build_entity_core_graph(hetero), "Core entity graph excluding Email/Thread carriers from metric competition."),
    ]


def build_entity_core_graph(hetero: HeteroGraph) -> nx.DiGraph:
    graph = nx.DiGraph()
    for node_id, node in hetero.nodes.items():
        if node.type in CORE_ENTITY_TYPES:
            graph.add_node(node_id, name=node.name, type=node.type)

    for edge in hetero.edges:
        if edge.source not in graph or edge.target not in graph:
            continue
        if edge.relation not in DIRECT_CORE_RELATIONS:
            continue
        _add_weighted_edge(graph, edge.source, edge.target, _relation_weight(edge), {edge.relation})
    return graph


def build_person_person_projection(hetero: HeteroGraph) -> nx.Graph:
    graph = nx.Graph()
    for node_id, node in hetero.nodes.items():
        if node.type == "Person":
            graph.add_node(node_id, name=node.name, type=node.type)

    # Direct Person-Person evidence remains visible, but it does not require an intermediary.
    for edge in hetero.edges:
        if hetero.node_type(edge.source) == "Person" and hetero.node_type(edge.target) == "Person":
            _add_weighted_edge(graph, edge.source, edge.target, _relation_weight(edge) * 1.15, {edge.relation})

    memberships: dict[str, list[tuple[str, float, str]]] = defaultdict(list)
    for edge in hetero.edges:
        source_type = hetero.node_type(edge.source)
        target_type = hetero.node_type(edge.target)
        if source_type == "Person" and target_type in MESSAGE_TYPES | CONTENT_TYPES:
            memberships[edge.target].append((edge.source, _relation_weight(edge), edge.relation))
        elif target_type == "Person" and source_type in MESSAGE_TYPES | CONTENT_TYPES:
            memberships[edge.source].append((edge.target, _relation_weight(edge), edge.relation))

    for intermediary, participants in memberships.items():
        unique = _merge_participants(participants)
        if len(unique) < 2:
            continue
        if len(unique) > MAX_INTERMEDIARY_PARTICIPANTS:
            continue
        penalty = max(len(unique) - 1, 1)
        intermediary_type = hetero.node_type(intermediary)
        for (left, left_weight, left_rel), (right, right_weight, right_rel) in combinations(unique, 2):
            if left == right:
                continue
            type_weight = PERSON_INTERMEDIARY_TYPE_WEIGHTS.get(intermediary_type, 0.25)
            weight = (left_weight * right_weight) ** 0.5 * type_weight / penalty
            _add_weighted_edge(
                graph,
                left,
                right,
                weight,
                {f"{left_rel}->{intermediary_type}->{right_rel}"},
            )
    return graph


def build_event_event_projection(hetero: HeteroGraph) -> nx.Graph:
    graph = nx.Graph()
    for node_id, node in hetero.nodes.items():
        if node.type == "Event":
            graph.add_node(node_id, name=node.name, type=node.type)

    for edge in hetero.edges:
        if hetero.node_type(edge.source) == "Event" and hetero.node_type(edge.target) == "Event":
            _add_weighted_edge(graph, edge.source, edge.target, _relation_weight(edge) * 1.1, {edge.relation})

    memberships: dict[str, list[tuple[str, float, str]]] = defaultdict(list)
    for edge in hetero.edges:
        source_type = hetero.node_type(edge.source)
        target_type = hetero.node_type(edge.target)
        if source_type == "Event" and target_type in EVENT_CONTEXT_TYPES:
            memberships[edge.target].append((edge.source, _relation_weight(edge), edge.relation))
        elif target_type == "Event" and source_type in EVENT_CONTEXT_TYPES:
            memberships[edge.source].append((edge.target, _relation_weight(edge), edge.relation))

    for intermediary, participants in memberships.items():
        unique = _merge_participants(participants)
        if len(unique) < 2:
            continue
        if len(unique) > MAX_INTERMEDIARY_PARTICIPANTS:
            continue
        penalty = max(len(unique) - 1, 1)
        intermediary_type = hetero.node_type(intermediary)
        for (left, left_weight, left_rel), (right, right_weight, right_rel) in combinations(unique, 2):
            if left == right:
                continue
            type_weight = EVENT_INTERMEDIARY_TYPE_WEIGHTS.get(intermediary_type, 0.25)
            weight = (left_weight * right_weight) ** 0.5 * type_weight / penalty
            _add_weighted_edge(
                graph,
                left,
                right,
                weight,
                {f"{left_rel}->{intermediary_type}->{right_rel}"},
            )
    return graph


def build_topic_topic_projection(hetero: HeteroGraph) -> nx.Graph:
    graph = nx.Graph()
    for node_id, node in hetero.nodes.items():
        if node.type == "Topic":
            graph.add_node(node_id, name=node.name, type=node.type)

    for edge in hetero.edges:
        if hetero.node_type(edge.source) == "Topic" and hetero.node_type(edge.target) == "Topic":
            _add_weighted_edge(graph, edge.source, edge.target, _relation_weight(edge) * 1.1, {edge.relation})

    memberships: dict[str, list[tuple[str, float, str]]] = defaultdict(list)
    for edge in hetero.edges:
        source_type = hetero.node_type(edge.source)
        target_type = hetero.node_type(edge.target)
        if source_type == "Topic" and target_type in TOPIC_CONTEXT_TYPES:
            memberships[edge.target].append((edge.source, _relation_weight(edge), edge.relation))
        elif target_type == "Topic" and source_type in TOPIC_CONTEXT_TYPES:
            memberships[edge.source].append((edge.target, _relation_weight(edge), edge.relation))

    for intermediary, participants in memberships.items():
        unique = _merge_participants(participants)
        if len(unique) < 2:
            continue
        if len(unique) > MAX_INTERMEDIARY_PARTICIPANTS:
            continue
        penalty = max(len(unique) - 1, 1)
        intermediary_type = hetero.node_type(intermediary)
        for (left, left_weight, left_rel), (right, right_weight, right_rel) in combinations(unique, 2):
            if left == right:
                continue
            type_weight = TOPIC_INTERMEDIARY_TYPE_WEIGHTS.get(intermediary_type, 0.2)
            weight = (left_weight * right_weight) ** 0.5 * type_weight / penalty
            _add_weighted_edge(
                graph,
                left,
                right,
                weight,
                {f"{left_rel}->{intermediary_type}->{right_rel}"},
            )
    return graph


def _merge_participants(items: list[tuple[str, float, str]]) -> list[tuple[str, float, str]]:
    merged: dict[str, tuple[float, str]] = {}
    for node_id, weight, relation in items:
        current_weight, current_relation = merged.get(node_id, (0.0, relation))
        if weight > current_weight:
            merged[node_id] = (weight, relation)
        else:
            merged[node_id] = (current_weight, current_relation)
    return [(node_id, weight, relation) for node_id, (weight, relation) in merged.items()]


def _relation_weight(edge: HeteroEdge) -> float:
    return float(edge.weight) * RELATION_WEIGHTS.get(edge.relation, 0.6)


def _add_weighted_edge(graph: nx.Graph | nx.DiGraph, source: str, target: str, weight: float, evidence: set[str]) -> None:
    if source == target:
        return
    if graph.has_edge(source, target):
        graph[source][target]["weight"] += weight
        graph[source][target]["evidence_count"] += 1
        graph[source][target]["relations"].update(evidence)
    else:
        graph.add_edge(source, target, weight=weight, evidence_count=1, relations=set(evidence))
