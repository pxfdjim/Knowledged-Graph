import os
import csv
import json
import sqlite3
import argparse
from pathlib import Path
from neo4j import GraphDatabase

# Paths can be overridden for packaged deployments and future data re-imports.
BACKEND_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = Path(os.getenv("GRAPH_SYSTEM_ROOT", BACKEND_ROOT.parent)).resolve()


def env_path(name, default):
    return Path(os.getenv(name, str(default))).expanduser().resolve()


DEFAULT_GRAPH_DIR = env_path(
    "GRAPH_SYSTEM_HILLARY_GRAPH_DIR",
    PROJECT_ROOT / "algorithm" / "graphrag-知识图谱社团划分" / "graphiti_output" / "cleaned",
)
EXPLICIT_OUTPUT_ROOT = env_path(
    "GRAPH_SYSTEM_EXPLICIT_OUTPUT_ROOT",
    PROJECT_ROOT / "algorithm" / "Explicit_Node_Identification" / "output" / "outputs",
)
POWERTOPOLOGY_ROOT = env_path(
    "GRAPH_SYSTEM_POWER_ROOT",
    PROJECT_ROOT / "data" / "power_v31_merged",
)
SQLITE_DB_PATH = env_path("SQLITE_DB_PATH", BACKEND_ROOT / "db.sqlite")

# Neo4j Settings (match application.properties by default)
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7688")
NEO4J_USER = os.getenv("NEO4J_USERNAME", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "123456")

def get_neo4j_driver():
    return GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

def get_sqlite_conn():
    os.makedirs(os.path.dirname(SQLITE_DB_PATH), exist_ok=True)
    conn = sqlite3.connect(str(SQLITE_DB_PATH))
    conn.execute("""
        CREATE TABLE IF NOT EXISTS qa_examples (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT,
            answer TEXT,
            reasoning_chains TEXT,
            dataset_type TEXT
        )
    """)
    conn.commit()
    return conn

def to_float(value, default=None):
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default

def to_int(value, default=0):
    number = to_float(value)
    if number is None:
        return default
    return int(number)

def power_file(*relative_candidates):
    for relative in relative_candidates:
        candidate = POWERTOPOLOGY_ROOT / relative
        if candidate.exists():
            return candidate
    return POWERTOPOLOGY_ROOT / relative_candidates[0]

def batch_run(session, query, batch):
    if batch:
        session.run(query, batch=batch)

def load_power_delivery_rankings():
    ranking_files = [
        ("substation", power_file("outputs/substations/keynode_rerank_llm_v31_national.csv")),
        ("power_plant", power_file("outputs/power_plants/power_plants_llm_rerank_v31.csv")),
        ("switching_station", power_file("outputs/switching_stations/switching_stations_llm_rerank_v31.csv")),
    ]
    delivery = {}
    for ranking_scope, path in ranking_files:
        if not path.exists():
            continue
        with open(path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                node_id = row.get("node_id")
                if not node_id:
                    continue
                item = delivery.setdefault(node_id, {})
                item.update({
                    "ranking_scope": row.get("ranking_scope") or ranking_scope,
                    "delivery_rank": to_int(row.get("national_rank") or row.get("rank")),
                    "base_final_importance_score": to_float(row.get("base_final_importance_score")),
                    "llm_score": to_float(row.get("llm_score")),
                    "blended_score": to_float(row.get("blended_score")),
                    "llm_confidence": to_float(row.get("llm_confidence")),
                    "national_core_flag": to_int(row.get("national_core_flag")),
                    "national_core_bonus": to_float(row.get("national_core_bonus")),
                    "key_node_type": row.get("key_node_type", ""),
                    "decision_basis": row.get("decision_basis", ""),
                    "web_evidence_score": to_float(row.get("web_evidence_score")),
                    "web_evidence_confidence": to_float(row.get("web_evidence_confidence")),
                    "structure_support_score": to_float(row.get("structure_support_score")),
                    "critical_role_tags": row.get("critical_role_tags", ""),
                    "llm_rationale": row.get("llm_rationale", ""),
                })
    return delivery

def import_hillary_ep(dataset_type):
    print(f"开始导入 {dataset_type} 数据集...")
    
    # 1. Load ranking nodes
    folder = "hillary" if dataset_type == "hillary" else "ep"
    rank_file = EXPLICIT_OUTPUT_ROOT / folder / "frontend" / "node_rankings.json"
    
    rankings = {}
    if rank_file.exists():
        with open(rank_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            items = data.get("matrix_pgtspr_top", [])
            if not items and data:
                items = list(data.values())[0]
            for rank_idx, r in enumerate(items):
                node_id = r.get("entity_id") or r.get("id")
                if node_id:
                    rankings[node_id] = {
                        "score": float(r.get("score", 0.0)),
                        "rank": rank_idx + 1
                    }
            
    if dataset_type == "hillary":
        graph_dir = PROJECT_ROOT / "algorithm" / "graphrag-知识图谱社团划分" / "graphiti_output" / "cleaned"
    else:
        graph_dir = PROJECT_ROOT / "algorithm" / "Explicit_Node_Identification" / "input" / "总图输入" / "outputs5.14" / "ep"
        
    driver = get_neo4j_driver()
    with driver.session() as session:
        # Create Nodes from Entities
        for entity_file in graph_dir.glob("entities_*.csv"):
            label = entity_file.stem.replace("entities_", "").capitalize()
            if label == "Emai":
                label = "Email"
            if label not in ["Person", "Email", "Organization", "Location"]:
                label = "Entity"
                
            print(f"正在导入节点类型: {label}...")
            batch = []
            cypher = f"""
            UNWIND $batch AS row
            MERGE (n:BaseNode:{label} {{id: row.id, dataset: $dataset}})
            SET n.name = row.name, n.score = row.score, n.rank = row.rank
            """
            
            with open(entity_file, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    node_id = row.get("Name") or row.get("Key") or next(iter(row.values()), "")
                    node_id = node_id.strip()
                    if not node_id:
                        continue
                        
                    rank_data = rankings.get(node_id, {})
                    batch.append({
                        "id": node_id,
                        "name": node_id,
                        "score": rank_data.get("score", 0.0),
                        "rank": rank_data.get("rank", 999)
                    })
                    
                    if len(batch) >= 1000:
                        session.run(cypher, batch=batch, dataset=dataset_type)
                        batch = []
            if batch:
                session.run(cypher, batch=batch, dataset=dataset_type)
                    
        # Create Edges from Relations
        rel_file = graph_dir / "relations.csv"
        if rel_file.exists():
            print("正在导入关系边...")
            batch = []
            cypher = """
            UNWIND $batch AS row
            MATCH (a:BaseNode {id: row.source, dataset: $dataset})
            MATCH (b:BaseNode {id: row.target, dataset: $dataset})
            MERGE (a)-[r:CONNECTED_TO {relation: row.relation}]->(b)
            """
            with open(rel_file, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    source = (row.get("Head") or row.get("source") or "").strip()
                    target = (row.get("Tail") or row.get("target") or "").strip()
                    relation = (row.get("Relation") or "").strip() or "RELATED"
                    
                    if not source or not target:
                        continue
                        
                    batch.append({
                        "source": source,
                        "target": target,
                        "relation": relation
                    })
                    
                    if len(batch) >= 1000:
                        session.run(cypher, batch=batch, dataset=dataset_type)
                        batch = []
            if batch:
                session.run(cypher, batch=batch, dataset=dataset_type)
                    
    # 2. Load QA Examples into SQLite
    qa_file_name = "ToG_epstein_neo4j.jsonl" if dataset_type == "ep" else f"ToG_{dataset_type}_neo4j.jsonl"
    qa_file_path = PROJECT_ROOT / "algorithm" / "ToG-大模型rag推理" / "ToG" / qa_file_name
    if qa_file_path.exists():
        print("正在导入问答对至 SQLite...")
        sqlite_conn = get_sqlite_conn()
        with open(qa_file_path, "r", encoding="utf-8") as f:
            for line in f:
                item = json.loads(line)
                question = item.get("question", "")
                answer = item.get("answer") or item.get("results") or ""
                reasoning = json.dumps(item.get("reasoning_chains", []))
                
                sqlite_conn.execute(
                    "INSERT INTO qa_examples (question, answer, reasoning_chains, dataset_type) VALUES (?, ?, ?, ?)",
                    (question, answer, reasoning, dataset_type)
                )
        sqlite_conn.commit()
        sqlite_conn.close()
        
    print(f"{dataset_type} 数据集导入完成！")

def import_power():
    print("开始导入电力网络数据集...")
    nodes_file = power_file("input_internal/nodes.csv", "nodes.csv")
    edges_file = power_file("input_internal/analysis_edges.csv", "analysis_edges.csv")
    importance_file = power_file("input_internal/importance_v31_enhanced_explicit.csv", "importance_v31_enhanced.csv")
    community_file = power_file("input_internal/community_station_assignments_v31.csv", "station_communities_fused_balanced_r01.csv")
    delivery_rankings = load_power_delivery_rankings()
    
    # Load rankings & properties
    rankings = {}
    if importance_file.exists():
        with open(importance_file, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                node_id = row.get("node_id")
                if node_id:
                    rankings[node_id] = {
                        "score": to_float(row.get("final_importance_score"), 0.0),
                        "explicit_final_importance_score": to_float(row.get("explicit_final_importance_score")),
                        "legacy_final_importance_score": to_float(row.get("legacy_final_importance_score") or row.get("final_importance_score")),
                        "connectivity_pca_score": to_float(row.get("connectivity_pca_score")),
                        "explicit_score_formula": row.get("explicit_score_formula", ""),
                        "explicit_weights": row.get("explicit_weights", ""),
                        "connectivity_input_features": row.get("connectivity_input_features", ""),
                        "importance_score": to_float(row.get("importance_score"), 0.0),
                        "topology_core_score": to_float(row.get("topology_core_score"), 0.0),
                        "boundary_gateway_score": to_float(row.get("boundary_gateway_score"), 0.0),
                        "voltage_hub_score": to_float(row.get("voltage_hub_score"), 0.0),
                        "source_access_score": to_float(row.get("source_access_score"), 0.0),
                        "betweenness_score": to_float(row.get("betweenness_score"), 0.0),
                        "participation_coefficient": to_float(row.get("participation_coefficient"), 0.0),
                        "pagerank": to_float(row.get("pagerank"), 0.0),
                        "weighted_degree": to_float(row.get("weighted_degree"), 0.0),
                        "degree": to_float(row.get("degree"), 0.0),
                        "voltage": to_float(row.get("voltage_kv")),
                        "province": row.get("province") or row.get("adprovince", ""),
                        "city": row.get("city") or row.get("adcity", ""),
                        "district": row.get("district") or row.get("addistrict", "")
                    }

    for node_id, delivery in delivery_rankings.items():
        item = rankings.setdefault(node_id, {})
        item.update({k: v for k, v in delivery.items() if v is not None})
        if delivery.get("blended_score") is not None:
            item["score"] = delivery["blended_score"]
                    
    # Load communities
    communities = {}
    if community_file.exists():
        with open(community_file, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                node_id = row.get("node_id")
                if node_id:
                    communities[node_id] = row.get("community_id", "")
                    
    driver = get_neo4j_driver()
    with driver.session() as session:
        # Load Substation Nodes
        if nodes_file.exists():
            print("正在导入电力节点...")
            batch = []
            cypher = """
            UNWIND $batch AS row
            MERGE (n:PowerNode {id: row.id, dataset: 'power'})
            SET n.name = row.name, n.type = row.type, n.lng = row.lng, n.lat = row.lat,
                n.final_importance_score = row.score, n.voltage_kv = row.voltage,
                n.province = row.province, n.city = row.city, n.district = row.district,
                n.community_id = row.comm_id, n.degree = row.degree,
                n.importance_score = row.importance_score,
                n.topology_core_score = row.topology_core_score,
                n.boundary_gateway_score = row.boundary_gateway_score,
                n.voltage_hub_score = row.voltage_hub_score,
                n.source_access_score = row.source_access_score,
                n.betweenness_score = row.betweenness_score,
                n.participation_coefficient = row.participation_coefficient,
                n.pagerank = row.pagerank, n.weighted_degree = row.weighted_degree,
                n.explicit_final_importance_score = row.explicit_final_importance_score,
                n.legacy_final_importance_score = row.legacy_final_importance_score,
                n.connectivity_pca_score = row.connectivity_pca_score,
                n.explicit_score_formula = row.explicit_score_formula,
                n.explicit_weights = row.explicit_weights,
                n.connectivity_input_features = row.connectivity_input_features,
                n.delivery_rank = row.delivery_rank,
                n.ranking_scope = row.ranking_scope,
                n.base_final_importance_score = row.base_final_importance_score,
                n.llm_score = row.llm_score,
                n.blended_score = row.blended_score,
                n.llm_confidence = row.llm_confidence,
                n.national_core_flag = row.national_core_flag,
                n.national_core_bonus = row.national_core_bonus,
                n.key_node_type = row.key_node_type,
                n.decision_basis = row.decision_basis,
                n.web_evidence_score = row.web_evidence_score,
                n.web_evidence_confidence = row.web_evidence_confidence,
                n.structure_support_score = row.structure_support_score,
                n.critical_role_tags = row.critical_role_tags,
                n.llm_rationale = row.llm_rationale,
                n.location = CASE
                    WHEN row.lng IS NULL OR row.lat IS NULL THEN null
                    ELSE point({longitude: row.lng, latitude: row.lat})
                END
            """
            with open(nodes_file, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    node_id = row.get("node_id") or row.get("id")
                    if not node_id:
                        continue
                        
                    name = row.get("name") or node_id
                    lng = float(row.get("lng") or row.get("lon")) if (row.get("lng") or row.get("lon")) else None
                    lat = float(row.get("lat")) if row.get("lat") else None
                    node_type = row.get("node_type") or "substation"
                    
                    rank_data = rankings.get(node_id, {})
                    score = rank_data.get("score", 0.0)
                    voltage = rank_data.get("voltage") or to_float(row.get("voltage_kv"))
                    province = rank_data.get("province") or row.get("province") or row.get("adprovince", "")
                    city = rank_data.get("city") or row.get("city") or row.get("adcity", "")
                    district = rank_data.get("district") or row.get("district") or row.get("addistrict", "")
                    comm_id = communities.get(node_id, "")
                    
                    batch.append({
                        "id": node_id,
                        "name": name,
                        "type": node_type,
                        "lng": lng,
                        "lat": lat,
                        "score": score,
                        "voltage": voltage,
                        "province": province,
                        "city": city,
                        "district": district,
                        "comm_id": comm_id,
                        "degree": rank_data.get("degree") or to_float(row.get("degree"), 0.0),
                        "importance_score": rank_data.get("importance_score", 0.0),
                        "topology_core_score": rank_data.get("topology_core_score", 0.0),
                        "boundary_gateway_score": rank_data.get("boundary_gateway_score", 0.0),
                        "voltage_hub_score": rank_data.get("voltage_hub_score", 0.0),
                        "source_access_score": rank_data.get("source_access_score", 0.0),
                        "betweenness_score": rank_data.get("betweenness_score", 0.0),
                        "participation_coefficient": rank_data.get("participation_coefficient", 0.0),
                        "pagerank": rank_data.get("pagerank", 0.0),
                        "weighted_degree": rank_data.get("weighted_degree", 0.0),
                        "explicit_final_importance_score": rank_data.get("explicit_final_importance_score"),
                        "legacy_final_importance_score": rank_data.get("legacy_final_importance_score"),
                        "connectivity_pca_score": rank_data.get("connectivity_pca_score"),
                        "explicit_score_formula": rank_data.get("explicit_score_formula", ""),
                        "explicit_weights": rank_data.get("explicit_weights", ""),
                        "connectivity_input_features": rank_data.get("connectivity_input_features", ""),
                        "delivery_rank": rank_data.get("delivery_rank", 0),
                        "ranking_scope": rank_data.get("ranking_scope", ""),
                        "base_final_importance_score": rank_data.get("base_final_importance_score"),
                        "llm_score": rank_data.get("llm_score"),
                        "blended_score": rank_data.get("blended_score"),
                        "llm_confidence": rank_data.get("llm_confidence"),
                        "national_core_flag": rank_data.get("national_core_flag", 0),
                        "national_core_bonus": rank_data.get("national_core_bonus"),
                        "key_node_type": rank_data.get("key_node_type", ""),
                        "decision_basis": rank_data.get("decision_basis", ""),
                        "web_evidence_score": rank_data.get("web_evidence_score"),
                        "web_evidence_confidence": rank_data.get("web_evidence_confidence"),
                        "structure_support_score": rank_data.get("structure_support_score"),
                        "critical_role_tags": rank_data.get("critical_role_tags", ""),
                        "llm_rationale": rank_data.get("llm_rationale", "")
                    })
                    
                    if len(batch) >= 1000:
                        session.run(cypher, batch=batch)
                        batch = []
            if batch:
                session.run(cypher, batch=batch)
                                
        # Load Transmission Line Edges
        if edges_file.exists():
            print("正在导入电力拓扑边...")
            batch = []
            cypher = """
            UNWIND $batch AS row
            MATCH (a:PowerNode {id: row.source, dataset: 'power'})
            MATCH (b:PowerNode {id: row.target, dataset: 'power'})
            MERGE (a)-[r:CONNECTED_TO {relation: row.relation}]->(b)
            SET r.confidence = row.confidence, r.length_m = row.length_m,
                r.physical_length_m = row.physical_length_m, r.voltage_kv = row.voltage_kv,
                r.weight_factor = row.weight_factor, r.geometry = row.geometry
            """
            with open(edges_file, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    source = row.get("source")
                    target = row.get("target")
                    relation = row.get("line_type") or "LINE_TO"
                    
                    if not source or not target:
                        continue
                        
                    batch.append({
                        "source": source,
                        "target": target,
                        "relation": relation,
                        "confidence": to_float(row.get("confidence")),
                        "length_m": to_float(row.get("length_m")),
                        "physical_length_m": to_float(row.get("physical_length_m")),
                        "voltage_kv": to_float(row.get("voltage_kv")),
                        "weight_factor": to_float(row.get("weight_factor")),
                        "geometry": row.get("geometry", "")
                    })
                    
                    if len(batch) >= 1000:
                        session.run(cypher, batch=batch)
                        batch = []
            if batch:
                session.run(cypher, batch=batch)
                    
    # Load default mock QA pairs for Power Network
    sqlite_conn = get_sqlite_conn()
    sqlite_conn.execute("DELETE FROM qa_examples WHERE dataset_type = 'power'")
    sqlite_conn.execute(
        "INSERT INTO qa_examples (question, answer, reasoning_chains, dataset_type) VALUES (?, ?, ?, ?)",
        ("电网关键节点有哪些？", "根据重要性评估，核心关键节点包括：南京东主干变电站、苏州北换流站等，其最终重要性评分均在0.95以上。", "[]", "power")
    )
    sqlite_conn.execute(
        "INSERT INTO qa_examples (question, answer, reasoning_chains, dataset_type) VALUES (?, ?, ?, ?)",
        ("变电站A故障会造成什么影响？", "变电站A连接着输电线路L1 and L2。如果发生故障，将导致该区域的传输容量下降约35%，并可能引起部分周边节点过载。", "[]", "power")
    )
    sqlite_conn.commit()
    sqlite_conn.close()
    
    print("电力网络数据集导入完成！")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Neo4j & SQLite Data Importer")
    parser.add_argument("--dataset", required=True, choices=["power", "hillary", "epstein"], help="Dataset to import")
    args = parser.parse_args()
    
    dataset = args.dataset
    if dataset == "epstein":
        dataset = "ep"
        
    if dataset == "power":
        import_power()
    else:
        import_hillary_ep(dataset)
