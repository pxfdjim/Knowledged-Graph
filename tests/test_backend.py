from fastapi.testclient import TestClient

from backend.main import app


client = TestClient(app)


def test_health_and_overview():
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["node_count"] > 0
    assert health.json()["edge_count"] > 0

    overview = client.get("/api/graph/overview")
    assert overview.status_code == 200
    body = overview.json()
    assert body["node_count"] == health.json()["node_count"]
    assert body["qa_example_count"] > 0


def test_entity_search_and_subgraph():
    datasets = client.get("/api/graph/datasets")
    assert datasets.status_code == 200
    assert any(item["id"] == "ep" for item in datasets.json()["items"])

    featured = client.get("/api/entities/featured", params={"dataset": "hillary", "limit": 5, "min_degree": 3})
    assert featured.status_code == 200
    assert featured.json()["items"]

    response = client.get("/api/entities/search", params={"q": "Jeffrey Epstein", "limit": 5})
    assert response.status_code == 200
    items = response.json()["items"]
    assert items

    entity_id = items[0]["id"]
    detail = client.get("/api/entities/detail", params={"entity_id": entity_id})
    assert detail.status_code == 200
    assert detail.json()["id"] == entity_id

    subgraph = client.get("/api/graph/subgraph", params={"entity": entity_id, "depth": 1, "limit": 50})
    assert subgraph.status_code == 200
    assert subgraph.json()["nodes"]

    path = client.get(
        "/api/graph/path",
        params={"dataset": "hillary", "source": "Clinton, Hillary Rodham", "target": "Abedin, Huma", "max_depth": 4},
    )
    assert path.status_code == 200
    assert "found" in path.json()


def test_communities_and_qa_examples():
    communities = client.get("/api/communities", params={"level": "final", "limit": 5})
    assert communities.status_code == 200
    community_body = communities.json()
    assert community_body["total"] > 0
    assert community_body["communities"][0]["theme"]
    assert community_body["communities"][0]["basis"]

    examples = client.get("/api/qa/examples", params={"limit": 5})
    assert examples.status_code == 200
    items = examples.json()["items"]
    assert items

    detail = client.get(f"/api/qa/examples/{items[0]['id']}")
    assert detail.status_code == 200
    assert detail.json()["question"]

    answer = client.get("/api/qa/answer", params={"q": items[0]["question"]})
    assert answer.status_code == 200
    body = answer.json()
    assert body["matched"] is True
    assert body["item"]["question"] == items[0]["question"]


def test_explicit_node_identification_outputs():
    datasets = client.get("/api/explicit-node-identification/datasets")
    assert datasets.status_code == 200
    items = datasets.json()["items"]
    assert items

    dataset = items[0]["dataset"]
    summary = client.get(f"/api/explicit-node-identification/{dataset}/summary")
    assert summary.status_code == 200
    assert summary.json()["summary"]["node_count"] > 0

    rankings = client.get(
        f"/api/explicit-node-identification/{dataset}/rankings",
        params={"ranking": "matrix_pgtspr_top", "limit": 5},
    )
    assert rankings.status_code == 200
    ranking_items = rankings.json()["items"]
    assert ranking_items
    assert ranking_items[0]["score"] > 0

    detail = client.get(
        f"/api/explicit-node-identification/{dataset}/node",
        params={"entity_id": ranking_items[0]["entity_id"]},
    )
    assert detail.status_code == 200
    assert detail.json()["metrics"]["matrix_pgtspr"] > 0


def test_powertopology_keynode_outputs():
    overview = client.get("/api/powertopology/overview")
    assert overview.status_code == 200
    overview_body = overview.json()
    assert overview_body["node_count"] > 0
    assert overview_body["edge_count"] > 0
    assert overview_body["importance_node_count"] > 0

    ranking = client.get("/api/powertopology/importance", params={"limit": 5, "node_type": "substation"})
    assert ranking.status_code == 200
    ranking_body = ranking.json()
    assert ranking_body["items"]
    first = ranking_body["items"][0]
    assert first["rank"] == 1
    assert first["final_importance_score"] > 0

    detail = client.get(f"/api/powertopology/nodes/{first['node_id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == first["node_id"]

    communities = client.get("/api/powertopology/communities", params={"limit": 3})
    assert communities.status_code == 200
    community_items = communities.json()["communities"]
    assert community_items

    community_detail = client.get(f"/api/powertopology/communities/{community_items[0]['community_id']}")
    assert community_detail.status_code == 200
    assert community_detail.json()["nodes"]

    geo = client.get("/api/powertopology/geo", params={"limit": 40, "selected_node": first["node_id"]})
    assert geo.status_code == 200
    geo_body = geo.json()
    assert geo_body["nodes"]
    assert geo_body["bounds"]["min_lon"] < geo_body["bounds"]["max_lon"]

    subgraph = client.get("/api/powertopology/subgraph", params={"entity": first["node_id"], "depth": 1, "limit": 40})
    assert subgraph.status_code == 200
    assert subgraph.json()["found"] is True
    assert subgraph.json()["nodes"]
