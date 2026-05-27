from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .data import GraphDataStore, get_store


app = FastAPI(
    title="Current Graph Demo API",
    description="Backend API for browsing the local graph data, existing ToG results, and explicit node identification outputs.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


StoreDep = Annotated[GraphDataStore, Depends(get_store)]


@app.get("/api/health")
def health(store: StoreDep) -> dict[str, object]:
    return {"status": "ok", "node_count": len(store.nodes), "edge_count": len(store.edges)}


@app.get("/api/graph/overview")
def graph_overview(store: StoreDep) -> dict[str, object]:
    return store.overview()


@app.get("/api/entities/search")
def search_entities(
    store: StoreDep,
    q: Annotated[str, Query(min_length=1)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    entity_type: str | None = None,
    dataset: str | None = None,
) -> dict[str, object]:
    return {"items": store.search_entities(q, limit=limit, entity_type=entity_type, dataset=dataset)}


@app.get("/api/entities/featured")
def featured_entities(
    store: StoreDep,
    dataset: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    q: str | None = None,
    min_degree: Annotated[int, Query(ge=0, le=50)] = 3,
) -> dict[str, object]:
    return {"items": store.featured_entities(dataset=dataset, limit=limit, query=q, min_degree=min_degree)}


@app.get("/api/entities/detail")
def entity_detail(store: StoreDep, entity_id: Annotated[str, Query(min_length=1)]) -> dict[str, object]:
    if entity_id not in store.nodes:
        raise HTTPException(status_code=404, detail="entity_not_found")
    return store.node_summary(entity_id)


@app.get("/api/graph/subgraph")
def graph_subgraph(
    store: StoreDep,
    entity: Annotated[str, Query(min_length=1)],
    depth: Annotated[int, Query(ge=0, le=4)] = 1,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
    dataset: str | None = None,
    min_neighbor_degree: Annotated[int, Query(ge=0, le=50)] = 0,
) -> dict[str, object]:
    result = store.subgraph(
        entity=entity,
        depth=depth,
        limit=limit,
        dataset=dataset,
        min_neighbor_degree=min_neighbor_degree,
    )
    if not result["found"]:
        raise HTTPException(status_code=404, detail="entity_not_found")
    return result


@app.get("/api/graph/datasets")
def graph_datasets(store: StoreDep) -> dict[str, object]:
    return {"items": store.graph_datasets()}


@app.get("/api/graph/path")
def graph_path(
    store: StoreDep,
    source: Annotated[str, Query(min_length=1)],
    target: Annotated[str, Query(min_length=1)],
    max_depth: Annotated[int, Query(ge=1, le=8)] = 4,
    dataset: str | None = None,
) -> dict[str, object]:
    return store.shortest_path(source=source, target=target, max_depth=max_depth, dataset=dataset)


@app.get("/api/communities")
def communities(
    store: StoreDep,
    level: str = "final",
    community_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> dict[str, object]:
    return store.communities(level=level, community_id=community_id, limit=limit)


@app.get("/api/qa/examples")
def qa_examples(
    store: StoreDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
    q: str | None = None,
) -> dict[str, object]:
    return {"items": store.qa_list(limit=limit, query=q)}


@app.get("/api/qa/examples/{example_id}")
def qa_example_detail(store: StoreDep, example_id: int) -> dict[str, object]:
    item = store.qa_detail(example_id)
    if item is None:
        raise HTTPException(status_code=404, detail="qa_example_not_found")
    return item


@app.get("/api/qa/answer")
def qa_answer(store: StoreDep, q: Annotated[str, Query(min_length=1)]) -> dict[str, object]:
    return store.qa_answer(q)


@app.get("/api/powertopology/overview")
def pt_overview(store: StoreDep) -> dict[str, object]:
    return store.pt_overview()


@app.get("/api/powertopology/importance")
def pt_importance(
    store: StoreDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    q: str | None = None,
    node_type: str | None = None,
    province: str | None = None,
    community_id: str | None = None,
    sort_by: str = "final_importance_score",
    min_voltage: Annotated[float, Query(ge=0)] | None = None,
) -> dict[str, object]:
    return store.pt_importance_ranking(
        limit=limit,
        q=q,
        node_type=node_type,
        province=province,
        community_id=community_id,
        sort_by=sort_by,
        min_voltage=min_voltage,
    )


@app.get("/api/powertopology/communities")
def pt_communities(store: StoreDep, limit: Annotated[int, Query(ge=1, le=200)] = 50) -> dict[str, object]:
    return store.pt_community_list(limit=limit)


@app.get("/api/powertopology/communities/{community_id}")
def pt_community_detail(store: StoreDep, community_id: str, limit: Annotated[int, Query(ge=1, le=500)] = 200) -> dict[str, object]:
    result = store.pt_community_detail(community_id, limit=limit)
    if result is None:
        raise HTTPException(status_code=404, detail="community_not_found")
    return result


@app.get("/api/powertopology/geo")
def pt_geo_map(
    store: StoreDep,
    limit: Annotated[int, Query(ge=20, le=260)] = 160,
    q: str | None = None,
    node_type: str | None = "substation",
    province: str | None = None,
    community_id: str | None = None,
    sort_by: str = "final_importance_score",
    min_voltage: Annotated[float, Query(ge=0)] | None = None,
    selected_node: str | None = None,
) -> dict[str, object]:
    return store.pt_geo_map(
        limit=limit,
        q=q,
        node_type=node_type,
        province=province,
        community_id=community_id,
        sort_by=sort_by,
        min_voltage=min_voltage,
        selected_node=selected_node,
    )


@app.get("/api/powertopology/subgraph")
def pt_subgraph(store: StoreDep, entity: Annotated[str, Query(min_length=1)], depth: Annotated[int, Query(ge=0, le=3)] = 1, limit: Annotated[int, Query(ge=1, le=500)] = 80) -> dict[str, object]:
    return store.pt_subgraph(entity=entity, depth=depth, limit=limit)


@app.get("/api/powertopology/nodes/{node_id}")
def pt_node_detail(store: StoreDep, node_id: str) -> dict[str, object]:
    result = store.pt_node_detail(node_id)
    if result is None:
        raise HTTPException(status_code=404, detail="node_not_found")
    return result


@app.get("/api/explicit-node-identification/datasets")
def explicit_node_datasets(store: StoreDep) -> dict[str, object]:
    return {"items": store.explicit_datasets()}


@app.get("/api/explicit-node-identification/{dataset}/summary")
def explicit_node_summary(store: StoreDep, dataset: str) -> dict[str, object]:
    summary = store.explicit_summary(dataset)
    if summary is None:
        raise HTTPException(status_code=404, detail="explicit_dataset_not_found")
    return summary


@app.get("/api/explicit-node-identification/{dataset}/rankings")
def explicit_node_rankings(store: StoreDep, dataset: str, ranking: str = "matrix_pgtspr_top", limit: Annotated[int, Query(ge=1, le=200)] = 50, q: str | None = None, entity_type: str | None = None) -> dict[str, object]:
    result = store.explicit_rankings(dataset, ranking=ranking, limit=limit, query=q, entity_type=entity_type)
    if result is None:
        raise HTTPException(status_code=404, detail="explicit_dataset_not_found")
    return result


@app.get("/api/explicit-node-identification/{dataset}/node")
def explicit_node_detail(store: StoreDep, dataset: str, entity_id: Annotated[str, Query(min_length=1)]) -> dict[str, object]:
    item = store.explicit_node_detail(dataset, entity_id)
    if item is None:
        raise HTTPException(status_code=404, detail="explicit_node_not_found")
    return item
