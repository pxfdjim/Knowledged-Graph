package com.project.controller;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.data.neo4j.core.Neo4jClient;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.time.Duration;
import java.util.*;
import java.util.stream.Collectors;
import com.project.repository.QaExampleRepository;
import com.project.service.BusinessCacheService;

@RestController
@RequestMapping("/api")

public class GraphController {
    private static final Duration COMMUNITY_CACHE_TTL = Duration.ofMinutes(5);
    private static final Duration POWER_VIEWPORT_CACHE_TTL = Duration.ofMinutes(20);
    private static final Duration POWER_IMPORTANCE_CACHE_TTL = Duration.ofMinutes(10);
    private static final Set<String> PT_SORT_FIELDS = new HashSet<>(Arrays.asList(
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
            "voltage_kv",
            "explicit_final_importance_score",
            "legacy_final_importance_score",
            "connectivity_pca_score",
            "blended_score",
            "llm_score",
            "web_evidence_score",
            "structure_support_score",
            "delivery_rank"
    ));

    @Autowired
    private Neo4jClient neo4jClient;

    @Autowired
    private QaExampleRepository qaExampleRepository;

    @Autowired
    private BusinessCacheService businessCacheService;

    private ResponseEntity<?> cachedCommunityResponse(String key) {
        return businessCacheService.getResponse(key);
    }

    private ResponseEntity<?> cacheCommunityResponse(String key, Object value) {
        return cacheResponse(key, value, COMMUNITY_CACHE_TTL);
    }

    private ResponseEntity<?> cacheResponse(String key, Object value, Duration ttl) {
        return businessCacheService.putResponse(key, value, ttl);
    }

    private String safePtSortField(String sortBy) {
        return sortBy != null && PT_SORT_FIELDS.contains(sortBy) ? sortBy : "final_importance_score";
    }

    private String ptSortClause(String sortField) {
        if ("delivery_rank".equals(sortField)) {
            return "coalesce(n.delivery_rank, 999999) ASC";
        }
        return "coalesce(n." + sortField + ", 0) DESC";
    }

    private int clamp(int value, int min, int max) {
        return Math.max(min, Math.min(max, value));
    }

    private String normalizeCachePart(String value) {
        return value == null ? "" : value.trim().toLowerCase(Locale.ROOT);
    }

    @DeleteMapping("/cache/power")
    public ResponseEntity<?> clearPowerCache() {
        businessCacheService.clearPrefix("pt");
        businessCacheService.clearPrefix("communities");
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("cleared", true);
        result.put("scope", "power");
        return ResponseEntity.ok(result);
    }

    @GetMapping("/graph/overview")
    public ResponseEntity<?> getOverview(@RequestParam(required = false, defaultValue = "power") String dataset) {
        Map<String, Object> result = new HashMap<>();

        try {
            Long nodeCount = neo4jClient.query(
                "MATCH (n) WHERE n.dataset = $dataset RETURN count(n) AS c"
            ).bind(dataset).to("dataset").fetch().one()
            .map(m -> (Long) m.get("c")).orElse(0L);

            Long edgeCount = neo4jClient.query(
                "MATCH (n)-[r]->() WHERE n.dataset = $dataset RETURN count(r) AS c"
            ).bind(dataset).to("dataset").fetch().one()
            .map(m -> (Long) m.get("c")).orElse(0L);

            // 1. Query entity types
            String entityTypesQuery = "MATCH (n) WHERE n.dataset = $dataset RETURN labels(n) AS lbls, count(n) AS c";
            Collection<Map<String, Object>> entityTypesList = neo4jClient.query(entityTypesQuery)
                    .bind(dataset).to("dataset")
                    .fetch().all();
            Map<String, Long> entityTypesMap = new HashMap<>();
            for (Map<String, Object> row : entityTypesList) {
                List<String> labels = (List<String>) row.get("lbls");
                Long count = (Long) row.get("c");
                if (labels != null) {
                    for (String label : labels) {
                        if (!label.equals("BaseNode")) {
                            entityTypesMap.put(label, entityTypesMap.getOrDefault(label, 0L) + count);
                        }
                    }
                }
            }

            // 2. Query relation types
            String relationTypesQuery = "MATCH (n)-[r]->() WHERE n.dataset = $dataset RETURN type(r) AS t, count(r) AS c";
            Collection<Map<String, Object>> relationTypesList = neo4jClient.query(relationTypesQuery)
                    .bind(dataset).to("dataset")
                    .fetch().all();
            Map<String, Long> relationTypesMap = new HashMap<>();
            for (Map<String, Object> row : relationTypesList) {
                String type = (String) row.get("t");
                Long count = (Long) row.get("c");
                if (type != null) {
                    relationTypesMap.put(type, count);
                }
            }

            // 3. Query community levels
            String communityQuery = "MATCH (n) WHERE n.dataset = $dataset AND n.community_id IS NOT NULL " +
                                   "RETURN count(distinct n.community_id) AS commCount, count(n) AS nodeCount";
            Map<String, Object> commStats = neo4jClient.query(communityQuery)
                    .bind(dataset).to("dataset")
                    .fetch().one().orElse(new HashMap<>());
            Long commCount = commStats.get("commCount") != null ? (Long) commStats.get("commCount") : 0L;
            Long nodeCountWithComm = commStats.get("nodeCount") != null ? (Long) commStats.get("nodeCount") : 0L;
            if (commCount < 2) {
                Long fallbackGroups = neo4jClient.query(
                    "MATCH (n) WHERE n.dataset = $dataset " +
                    "WITH n, coalesce(n.matrix_pgtspr, n.score, n.degree, 0) AS score " +
                    "WHERE score > 0 RETURN count(n) AS c"
                ).bind(dataset).to("dataset").fetch().one()
                .map(m -> (Long) m.get("c")).orElse(0L);
                commCount = Math.min(24L, fallbackGroups);
                nodeCountWithComm = fallbackGroups;
            }

            Map<String, Object> communityLevels = new HashMap<>();
            Map<String, Object> finalLevel = new HashMap<>();
            finalLevel.put("community_count", commCount);
            finalLevel.put("assigned_node_count", nodeCountWithComm);
            communityLevels.put("final", finalLevel);

            // 4. Query qa example count
            String dsType = dataset.equals("epstein") || dataset.equals("ep") ? "ep" : dataset;
            long qaCount = 0;
            if (qaExampleRepository != null) {
                try {
                    qaCount = qaExampleRepository.findAllByDatasetType(dsType).size();
                } catch (Exception e) {
                    // ignore
                }
            }

            result.put("node_count", nodeCount);
            result.put("edge_count", edgeCount);
            result.put("entity_types", entityTypesMap);
            result.put("relation_types", relationTypesMap);
            result.put("community_levels", communityLevels);
            result.put("qa_example_count", qaCount);
            result.put("dataset", dataset);
            result.put("status", "success");
        } catch (Exception e) {
            result.put("status", "error");
            result.put("message", e.getMessage());
            e.printStackTrace();
        }

        return ResponseEntity.ok(result);
    }

    @GetMapping("/entities/search")
    public ResponseEntity<?> searchEntities(
            @RequestParam(required = false) String q,
            @RequestParam(required = false, defaultValue = "power") String dataset,
            @RequestParam(required = false, defaultValue = "20") int limit) {
        
        if (q == null || q.trim().isEmpty()) {
            // Return some default entities
            String queryStr = "MATCH (n) WHERE n.dataset = $dataset " +
                              "RETURN n.id AS id, n.name AS name, coalesce(n.type, labels(n)[0]) AS type, " +
                              "coalesce(n.degree, size((n)--()), 0) AS degree, properties(n) AS props " +
                              "ORDER BY degree DESC LIMIT $limit";
            Collection<Map<String, Object>> results = neo4jClient.query(queryStr)
                    .bind(dataset).to("dataset")
                    .bind(limit).to("limit")
                    .fetch().all();
            // Convert to Entity format
            List<Map<String, Object>> entities = new ArrayList<>();
            for (Map<String, Object> row : results) {
                Map<String, Object> entity = new HashMap<>();
                entity.put("id", row.get("id"));
                entity.put("label", row.get("name") != null ? row.get("name") : row.get("id"));
                entity.put("types", new String[]{ row.get("type") != null ? (String) row.get("type") : "Entity" });
                entity.put("degree", row.get("degree") != null ? ((Number)row.get("degree")).intValue() : 0);
                entity.put("properties", row.get("props") != null ? row.get("props") : new HashMap<>());
                entities.add(entity);
            }
            return ResponseEntity.ok(entities);
        }

        String queryStr = "MATCH (n) WHERE n.dataset = $dataset " +
                          "AND (toLower(n.name) CONTAINS toLower($q) OR toLower(n.id) CONTAINS toLower($q)) " +
                          "RETURN n.id AS id, n.name AS name, coalesce(n.type, labels(n)[0]) AS type, " +
                          "coalesce(n.degree, size((n)--()), 0) AS degree, properties(n) AS props " +
                          "ORDER BY degree DESC LIMIT $limit";

        Collection<Map<String, Object>> searchResults = neo4jClient.query(queryStr)
                .bind(dataset).to("dataset")
                .bind(q).to("q")
                .bind(limit).to("limit")
                .fetch().all();

        // Convert to Entity[] format expected by frontend
        List<Map<String, Object>> entities = new ArrayList<>();
        for (Map<String, Object> row : searchResults) {
            Map<String, Object> entity = new HashMap<>();
            entity.put("id", row.get("id"));
            entity.put("label", row.get("name") != null ? row.get("name") : row.get("id"));
            entity.put("types", new String[]{ row.get("type") != null ? (String) row.get("type") : "Entity" });
            entity.put("degree", row.get("degree") != null ? ((Number)row.get("degree")).intValue() : 0);
            entity.put("properties", row.get("props") != null ? row.get("props") : new HashMap<>());
            entities.add(entity);
        }

        return ResponseEntity.ok(entities);
    }

    @GetMapping("/entities/detail")
    public ResponseEntity<?> getEntityDetail(
            @RequestParam String entity_id,
            @RequestParam(required = false, defaultValue = "power") String dataset) {

        String queryStr = "MATCH (n) WHERE n.id = $id AND n.dataset = $dataset RETURN n LIMIT 1";
        Collection<Map<String, Object>> nodes = neo4jClient.query(queryStr)
                .bind(entity_id).to("id")
                .bind(dataset).to("dataset")
                .fetch().all();

        if (!nodes.isEmpty()) {
            return ResponseEntity.ok(nodes.iterator().next().get("n"));
        } else {
            return ResponseEntity.status(404).body("Entity not found");
        }
    }

    @GetMapping("/graph/subgraph")
    public ResponseEntity<?> getSubgraph(
            @RequestParam String entity,
            @RequestParam(defaultValue = "1") int depth,
            @RequestParam(defaultValue = "120") int limit,
            @RequestParam(required = false, defaultValue = "power") String dataset) {

        int maxDepth = Math.min(3, Math.max(1, depth));

        // First check if entity exists (use .all() + stream to avoid NoSuchRecordException for duplicate IDs)
        Collection<Map<String, Object>> rootCheck = neo4jClient.query(
            "MATCH (n) WHERE n.id = $entity AND n.dataset = $dataset RETURN n.id AS id LIMIT 1"
        ).bind(entity).to("entity").bind(dataset).to("dataset").fetch().all();

        if (rootCheck.isEmpty()) {
            Map<String, Object> empty = new HashMap<>();
            empty.put("root", entity);
            empty.put("found", false);
            empty.put("nodes", new ArrayList<>());
            empty.put("edges", new ArrayList<>());
            return ResponseEntity.ok(empty);
        }

        // Query nodes
        String nodesQuery = String.format(
            "MATCH (n) WHERE n.id = $entity AND n.dataset = $dataset " +
            "MATCH p=(n)-[*1..%d]-(m) " +
            "WHERE all(x in nodes(p) WHERE x.dataset = $dataset) " +
            "UNWIND nodes(p) AS nd " +
            "WITH DISTINCT nd " +
            "RETURN nd.id AS nid, nd.name AS nname, coalesce(nd.type, labels(nd)[0]) AS ntype, " +
            "coalesce(nd.degree, size((nd)--()), 0) AS ndegree, properties(nd) AS props " +
            "LIMIT %d",
            maxDepth, limit
        );

        Collection<Map<String, Object>> nodeRows = neo4jClient.query(nodesQuery)
                .bind(entity).to("entity")
                .bind(dataset).to("dataset")
                .fetch().all();

        // Query edges
        String edgesQuery = String.format(
            "MATCH (n) WHERE n.id = $entity AND n.dataset = $dataset " +
            "MATCH p=(n)-[*1..%d]-(m) " +
            "WHERE all(x in nodes(p) WHERE x.dataset = $dataset) " +
            "UNWIND relationships(p) AS rel " +
            "WITH DISTINCT startNode(rel).id AS src, endNode(rel).id AS tgt, type(rel) AS rtype " +
            "RETURN src, tgt, rtype " +
            "LIMIT %d",
            maxDepth, limit * 2
        );

        Collection<Map<String, Object>> edgeRows = neo4jClient.query(edgesQuery)
                .bind(entity).to("entity")
                .bind(dataset).to("dataset")
                .fetch().all();

        // Build nodes
        Map<String, Map<String, Object>> nodesMap = new LinkedHashMap<>();
        for (Map<String, Object> row : nodeRows) {
            String nid = (String) row.get("nid");
            if (nid != null && !nodesMap.containsKey(nid)) {
                Map<String, Object> node = new HashMap<>();
                node.put("id", nid);
                node.put("label", row.get("nname") != null ? row.get("nname") : nid);
                node.put("types", new String[]{ row.get("ntype") != null ? (String) row.get("ntype") : "Entity" });
                node.put("degree", row.get("ndegree") != null ? ((Number)row.get("ndegree")).intValue() : 0);
                node.put("properties", row.get("props") != null ? row.get("props") : new HashMap<>());
                nodesMap.put(nid, node);
            }
        }

        // Build edges
        Set<String> edgeKeys = new LinkedHashSet<>();
        List<Map<String, Object>> edgesList = new ArrayList<>();
        for (Map<String, Object> row : edgeRows) {
            String src = (String) row.get("src");
            String tgt = (String) row.get("tgt");
            String rtype = (String) row.get("rtype");
            if (src != null && tgt != null) {
                String key = src + "|" + rtype + "|" + tgt;
                if (edgeKeys.add(key)) {
                    Map<String, Object> edge = new HashMap<>();
                    edge.put("source", src);
                    edge.put("target", tgt);
                    edge.put("relation", rtype != null ? rtype : "CONNECTED_TO");
                    edgesList.add(edge);
                }
            }
        }

        Map<String, Object> result = new HashMap<>();
        result.put("root", entity);
        result.put("found", true);
        result.put("nodes", new ArrayList<>(nodesMap.values()));
        result.put("edges", edgesList);
        return ResponseEntity.ok(result);
    }

    @GetMapping("/graph/path")
    public ResponseEntity<?> getShortestPath(
            @RequestParam String source,
            @RequestParam String target,
            @RequestParam(required = false, defaultValue = "power") String dataset) {

        String queryStr = "MATCH (a) WHERE a.id = $source AND a.dataset = $dataset " +
                          "MATCH (b) WHERE b.id = $target AND b.dataset = $dataset " +
                          "MATCH p=shortestPath((a)-[*..6]-(b)) " +
                          "WHERE all(x in nodes(p) WHERE x.dataset = $dataset) " +
                          "UNWIND relationships(p) AS rel " +
                          "RETURN startNode(rel).id AS src, endNode(rel).id AS tgt, type(rel) AS rtype";

        Collection<Map<String, Object>> rows = neo4jClient.query(queryStr)
                .bind(source).to("source")
                .bind(target).to("target")
                .bind(dataset).to("dataset")
                .fetch().all();

        List<Map<String, Object>> path = new ArrayList<>();
        for (Map<String, Object> row : rows) {
            Map<String, Object> edge = new HashMap<>();
            edge.put("source", row.get("src"));
            edge.put("target", row.get("tgt"));
            edge.put("relation", row.get("rtype") != null ? row.get("rtype") : "CONNECTED_TO");
            path.add(edge);
        }

        Map<String, Object> result = new HashMap<>();
        result.put("found", !path.isEmpty());
        result.put("path", path);
        if (path.isEmpty()) {
            result.put("reason", "未找到这两个实体之间的路径。");
        }
        return ResponseEntity.ok(result);
    }

    // ==================== COMMUNITIES ====================

    @GetMapping("/communities")
    public ResponseEntity<?> getCommunities(
            @RequestParam(required = false, defaultValue = "power") String dataset,
            @RequestParam(required = false) String level,
            @RequestParam(required = false) String community_id,
            @RequestParam(required = false, defaultValue = "500") int limit) {

        String cacheKey = String.join("|",
                "communities:v2",
                dataset == null ? "" : dataset,
                level == null ? "" : level,
                community_id == null ? "" : community_id,
                String.valueOf(limit));
        ResponseEntity<?> cached = cachedCommunityResponse(cacheKey);
        if (cached != null) return cached;

        if (community_id != null && !community_id.isEmpty()) {
            if (community_id.startsWith("ego:")) {
                String centerId = community_id.substring(4);
                String queryStr = "MATCH (center) WHERE center.dataset = $dataset AND center.id = $centerId " +
                                  "OPTIONAL MATCH (center)-[]-(neighbor) WHERE neighbor.dataset = $dataset " +
                                  "WITH center, collect(DISTINCT neighbor)[0..$limit] AS neighbors " +
                                  "UNWIND ([center] + neighbors) AS n " +
                                  "RETURN n.id AS id, coalesce(n.type, labels(n)[0]) AS type, n.name AS name LIMIT $limit";
                Collection<Map<String, Object>> nodeRows = neo4jClient.query(queryStr)
                        .bind(dataset).to("dataset")
                        .bind(centerId).to("centerId")
                        .bind(limit).to("limit")
                        .fetch().all();

                List<Map<String, Object>> nodes = new ArrayList<>();
                Map<String, Integer> dominantTypes = new HashMap<>();
                for (Map<String, Object> row : nodeRows) {
                    Map<String, Object> node = new HashMap<>();
                    node.put("id", row.get("id"));
                    node.put("name", row.get("name") != null ? row.get("name") : row.get("id"));
                    node.put("type", row.get("type") != null ? row.get("type") : "Entity");
                    nodes.add(node);
                    String type = node.get("type").toString();
                    dominantTypes.put(type, dominantTypes.getOrDefault(type, 0) + 1);
                }
                String edgeQuery = "MATCH (center)-[r]-(neighbor) " +
                                   "WHERE center.dataset = $dataset AND neighbor.dataset = $dataset " +
                                   "AND center.id = $centerId " +
                                   "WITH DISTINCT startNode(r).id AS source, endNode(r).id AS target, type(r) AS relation " +
                                   "RETURN source, target, relation LIMIT $edgeLimit";
                Collection<Map<String, Object>> edgeRows = neo4jClient.query(edgeQuery)
                        .bind(dataset).to("dataset")
                        .bind(centerId).to("centerId")
                        .bind(Math.max(limit * 2, 20)).to("edgeLimit")
                        .fetch().all();

                Map<String, Object> detail = new HashMap<>();
                detail.put("level", level != null ? level : "ego");
                detail.put("community_id", community_id);
                detail.put("node_count", nodes.size());
                detail.put("theme", "关键实体关系社区：" + centerId);
                detail.put("basis", "数据集暂无预计算社团时，系统以关键实体的一跳邻域生成可解释社区。");
                detail.put("dominant_types", dominantTypes);
                detail.put("representative_nodes", nodes.stream().limit(5).map(n -> n.get("id")).collect(Collectors.toList()));
                detail.put("nodes", nodes);
                detail.put("edges", edgeRows);
                return cacheCommunityResponse(cacheKey, detail);
            }

            Long totalNodeCount = neo4jClient.query(
                    "MATCH (n) WHERE n.dataset = $dataset AND n.community_id = $commId RETURN count(n) AS c"
            ).bind(dataset).to("dataset")
             .bind(community_id).to("commId")
             .fetch().one()
             .map(m -> (Long) m.get("c")).orElse(0L);

            Map<String, Integer> dominantTypes = new HashMap<>();
            Collection<Map<String, Object>> typeRows = neo4jClient.query(
                    "MATCH (n) WHERE n.dataset = $dataset AND n.community_id = $commId " +
                    "RETURN coalesce(n.type, labels(n)[0]) AS type, count(n) AS c"
            ).bind(dataset).to("dataset")
             .bind(community_id).to("commId")
             .fetch().all();
            for (Map<String, Object> row : typeRows) {
                String type = row.get("type") != null ? row.get("type").toString() : "Entity";
                Long count = row.get("c") != null ? (Long) row.get("c") : 0L;
                dominantTypes.put(type, count.intValue());
            }

            // Return community detail (CommunityDetail)
            String queryStr = "MATCH (n) WHERE n.dataset = $dataset AND n.community_id = $commId " +
                              "RETURN n.id AS id, coalesce(n.type, labels(n)[0]) AS type, n.name AS name, n.community_id AS community_id, " +
                              "coalesce(n.degree, 0) AS degree, coalesce(n.final_importance_score, n.score, 0) AS score, " +
                              "coalesce(n.voltage_kv, 0) AS voltage_kv " +
                              "ORDER BY score DESC, degree DESC " +
                              "LIMIT $limit";
            Collection<Map<String, Object>> nodeRows = neo4jClient.query(queryStr)
                    .bind(dataset).to("dataset")
                    .bind(community_id).to("commId")
                    .bind(limit).to("limit")
                    .fetch().all();

            List<Map<String, Object>> nodes = new ArrayList<>();
            for (Map<String, Object> row : nodeRows) {
                Map<String, Object> node = new HashMap<>();
                node.put("id", row.get("id"));
                node.put("name", row.get("name") != null ? row.get("name") : row.get("id"));
                node.put("type", row.get("type") != null ? row.get("type") : "Entity");
                node.put("degree", row.get("degree") != null ? row.get("degree") : 0);
                node.put("score", row.get("score") != null ? row.get("score") : 0);
                node.put("voltage_kv", row.get("voltage_kv") != null ? row.get("voltage_kv") : 0);
                nodes.add(node);
            }
            List<String> ids = nodes.stream().map(n -> n.get("id").toString()).collect(Collectors.toList());
            Collection<Map<String, Object>> edgeRows = new ArrayList<>();
            if (!ids.isEmpty()) {
                edgeRows = neo4jClient.query(
                    "MATCH (a)-[r]-(b) WHERE a.dataset = $dataset AND b.dataset = $dataset " +
                    "AND a.id IN $ids AND b.id IN $ids " +
                    "WITH CASE WHEN id(a) < id(b) THEN a.id ELSE b.id END AS source, " +
                    "CASE WHEN id(a) < id(b) THEN b.id ELSE a.id END AS target, type(r) AS relation " +
                    "WITH DISTINCT source, target, relation " +
                    "RETURN source, target, relation LIMIT $edgeLimit"
                ).bind(dataset).to("dataset")
                 .bind(ids).to("ids")
                 .bind(Math.max(limit * 2, 100)).to("edgeLimit")
                 .fetch().all();
            }

            // Build community detail
            Map<String, Object> detail = new HashMap<>();
            detail.put("level", level != null ? level : "final");
            detail.put("community_id", community_id);
            detail.put("node_count", totalNodeCount);
            detail.put("theme", "关系群组 #" + community_id);
            detail.put("basis", "该社区包含 " + totalNodeCount + " 个相关实体节点，当前载入 " + nodes.size() + " 个用于可视化。");
            detail.put("dominant_types", dominantTypes);
            detail.put("representative_nodes", nodes.stream().limit(5).map(n -> n.get("id")).collect(Collectors.toList()));
            detail.put("nodes", nodes);
            detail.put("edges", edgeRows);
            detail.put("returned_node_count", nodes.size());
            detail.put("returned_edge_count", edgeRows.size());
            return cacheCommunityResponse(cacheKey, detail);
        } else {
            Long totalCommunities = neo4jClient.query(
                "MATCH (n) WHERE n.dataset = $dataset AND n.community_id IS NOT NULL AND n.community_id <> '' " +
                "RETURN count(DISTINCT n.community_id) AS c"
            ).bind(dataset).to("dataset").fetch().one()
            .map(m -> (Long) m.get("c")).orElse(0L);

            // Return community overview list (Communities)
            String queryStr = "MATCH (n) WHERE n.dataset = $dataset AND n.community_id IS NOT NULL " +
                              "AND n.community_id <> '' " +
                              "RETURN n.community_id AS community_id, count(n) AS node_count, " +
                              "collect(DISTINCT coalesce(n.name, n.id))[0..5] AS sample_names, " +
                              "collect(DISTINCT coalesce(n.type, labels(n)[0]))[0] AS main_type " +
                              "ORDER BY node_count DESC LIMIT $limit";
            Collection<Map<String, Object>> list = neo4jClient.query(queryStr)
                    .bind(dataset).to("dataset")
                    .bind(limit).to("limit")
                    .fetch().all();

            if (list.size() < 2) {
                String fallbackQuery = "MATCH (n) WHERE n.dataset = $dataset " +
                                       "WITH n, coalesce(n.matrix_pgtspr, n.score, n.degree, 0) AS score " +
                                       "OPTIONAL MATCH (n)-[]-(m) WHERE m.dataset = $dataset " +
                                       "WITH n, score, collect(DISTINCT m)[0..5] AS sample_nodes, count(DISTINCT m) AS neighbor_count " +
                                       "ORDER BY neighbor_count DESC, score DESC " +
                                       "RETURN n.id AS center_id, n.name AS center_name, coalesce(n.type, labels(n)[0]) AS main_type, " +
                                       "score, neighbor_count, sample_nodes LIMIT $limit";
                Collection<Map<String, Object>> fallbackRows = neo4jClient.query(fallbackQuery)
                        .bind(dataset).to("dataset")
                        .bind(Math.min(limit, 48)).to("limit")
                        .fetch().all();

                List<Map<String, Object>> communities = new ArrayList<>();
                for (Map<String, Object> row : fallbackRows) {
                    String centerId = row.get("center_id") != null ? row.get("center_id").toString() : "";
                    String centerName = row.get("center_name") != null ? row.get("center_name").toString() : centerId;
                    String mainType = row.get("main_type") != null ? row.get("main_type").toString() : "Entity";
                    Long neighborCount = row.get("neighbor_count") != null ? (Long) row.get("neighbor_count") : 0L;

                    Map<String, Object> comm = new HashMap<>();
                    comm.put("community_id", "ego:" + centerId);
                    comm.put("node_count", neighborCount + 1);
                    comm.put("theme", "关键实体关系社区：" + centerName);
                    comm.put("basis", "围绕关键实体的一跳关系网络，适用于暂无预计算社团的数据集。");

                    Map<String, Integer> dt = new HashMap<>();
                    dt.put(mainType, (int) Math.min(Integer.MAX_VALUE, neighborCount + 1));
                    comm.put("dominant_types", dt);

                    List<Object> representativeNodes = new ArrayList<>();
                    representativeNodes.add(centerName);
                    List<Map<String, Object>> sampleNodeMaps = new ArrayList<>();
                    List<Object> rawSamples = (List<Object>) row.get("sample_nodes");
                    if (rawSamples != null) {
                        for (Object sample : rawSamples) {
                            if (sample instanceof org.neo4j.driver.types.Node) {
                                org.neo4j.driver.types.Node node = (org.neo4j.driver.types.Node) sample;
                                String id = node.get("name").isNull() ? node.get("id").asString("") : node.get("name").asString("");
                                if (!id.isEmpty() && representativeNodes.size() < 5) representativeNodes.add(id);
                                Map<String, Object> sn = new HashMap<>();
                                sn.put("id", id);
                                sn.put("type", node.labels().iterator().hasNext() ? node.labels().iterator().next() : "Entity");
                                sampleNodeMaps.add(sn);
                            }
                        }
                    }
                    comm.put("representative_nodes", representativeNodes);
                    comm.put("sample_nodes", sampleNodeMaps);
                    communities.add(comm);
                }

                Map<String, Object> result = new HashMap<>();
                result.put("level", level != null ? level : "ego");
                result.put("total", communities.size());
                result.put("communities", communities);
                return cacheCommunityResponse(cacheKey, result);
            }
            
            List<Map<String, Object>> communities = new ArrayList<>();
            for (Map<String, Object> row : list) {
                Map<String, Object> comm = new HashMap<>();
                String commId = row.get("community_id") != null ? row.get("community_id").toString() : "";
                Long nodeCount = row.get("node_count") != null ? (Long) row.get("node_count") : 0L;
                List<String> sampleNames = (List<String>) row.get("sample_names");
                String mainType = (String) row.get("main_type");

                comm.put("community_id", commId);
                comm.put("node_count", nodeCount);
                comm.put("theme", "关系群组 #" + commId);
                comm.put("basis", "包含 " + nodeCount + " 个实体, 代表节点: " + 
                         (sampleNames != null ? String.join(", ", sampleNames.subList(0, Math.min(3, sampleNames.size()))) : ""));

                // Build dominant_types
                Map<String, Integer> dt = new HashMap<>();
                if (mainType != null) dt.put(mainType, nodeCount.intValue());
                comm.put("dominant_types", dt);
                comm.put("representative_nodes", sampleNames != null ? sampleNames.subList(0, Math.min(3, sampleNames.size())) : new ArrayList<>());
                
                // sample_nodes
                List<Map<String, String>> sampleNodes = new ArrayList<>();
                if (sampleNames != null) {
                    for (String name : sampleNames.subList(0, Math.min(5, sampleNames.size()))) {
                        Map<String, String> sn = new HashMap<>();
                        sn.put("id", name);
                        sn.put("type", mainType != null ? mainType : "Entity");
                        sampleNodes.add(sn);
                    }
                }
                comm.put("sample_nodes", sampleNodes);

                communities.add(comm);
            }
            
            Map<String, Object> result = new HashMap<>();
            result.put("level", level != null ? level : "final");
            result.put("total", totalCommunities);
            result.put("communities", communities);
            return cacheCommunityResponse(cacheKey, result);
        }
    }

    // ==================== POWER TOPOLOGY ====================

    @GetMapping("/powertopology/overview")
    public ResponseEntity<?> getPtOverview() {
        Map<String, Object> result = new HashMap<>();
        try {
            String dataset = "power";

            Long nodeCount = neo4jClient.query(
                "MATCH (n) WHERE n.dataset = $dataset RETURN count(n) AS c"
            ).bind(dataset).to("dataset").fetch().one()
            .map(m -> (Long) m.get("c")).orElse(0L);

            Long edgeCount = neo4jClient.query(
                "MATCH (n)-[r]->() WHERE n.dataset = $dataset RETURN count(r) AS c"
            ).bind(dataset).to("dataset").fetch().one()
            .map(m -> (Long) m.get("c")).orElse(0L);

            // Type counts
            Collection<Map<String, Object>> typeCounts = neo4jClient.query(
                "MATCH (n) WHERE n.dataset = $dataset RETURN coalesce(n.type, 'substation') AS type, count(n) AS c"
            ).bind(dataset).to("dataset").fetch().all();
            Map<String, Long> typeCountsMap = new HashMap<>();
            for (Map<String, Object> row : typeCounts) {
                String type = row.get("type") != null ? row.get("type").toString() : "substation";
                Long count = (Long) row.get("c");
                typeCountsMap.put(type, count);
            }

            // Province count
            Long provinceCount = neo4jClient.query(
                "MATCH (n) WHERE n.dataset = $dataset AND n.province IS NOT NULL RETURN count(distinct n.province) AS c"
            ).bind(dataset).to("dataset").fetch().one()
            .map(m -> (Long) m.get("c")).orElse(0L);

            // Community count
            Long communityCount = neo4jClient.query(
                "MATCH (n) WHERE n.dataset = $dataset AND n.community_id IS NOT NULL " +
                "AND n.community_id <> '' RETURN count(distinct n.community_id) AS c"
            ).bind(dataset).to("dataset").fetch().one()
            .map(m -> (Long) m.get("c")).orElse(0L);

            // Importance node count (nodes with importance score)
            Long importanceNodeCount = neo4jClient.query(
                "MATCH (n) WHERE n.dataset = $dataset AND n.final_importance_score IS NOT NULL RETURN count(n) AS c"
            ).bind(dataset).to("dataset").fetch().one()
            .map(m -> (Long) m.get("c")).orElse(0L);

            // Quality metrics
            Map<String, Object> quality = new HashMap<>();
            quality.put("node_types", typeCountsMap);
            
            // Edge types
            Collection<Map<String, Object>> edgeTypes = neo4jClient.query(
                "MATCH (n)-[r]->() WHERE n.dataset = $dataset RETURN type(r) AS t, count(r) AS c"
            ).bind(dataset).to("dataset").fetch().all();
            Map<String, Long> edgeTypesMap = new HashMap<>();
            for (Map<String, Object> row : edgeTypes) {
                edgeTypesMap.put(row.get("t").toString(), (Long) row.get("c"));
            }
            quality.put("edge_types", edgeTypesMap);

            result.put("node_count", nodeCount);
            result.put("edge_count", edgeCount);
            result.put("type_counts", typeCountsMap);
            result.put("province_count", provinceCount);
            result.put("community_count", communityCount);
            result.put("importance_node_count", importanceNodeCount);
            result.put("plant_evidence_count", 0);
            result.put("quality", quality);
        } catch (Exception e) {
            result.put("error", e.getMessage());
            e.printStackTrace();
        }
        return ResponseEntity.ok(result);
    }

    @GetMapping("/powertopology/importance")
    public ResponseEntity<?> getPtImportance(
            @RequestParam(defaultValue = "50") int limit,
            @RequestParam(required = false) String q,
            @RequestParam(required = false) String node_type,
            @RequestParam(required = false) String province,
            @RequestParam(required = false, defaultValue = "0") double min_voltage,
            @RequestParam(required = false, defaultValue = "final_importance_score") String sort_by) {

        String dataset = "power";
        int safeLimit = clamp(limit, 1, 300);
        String sortField = safePtSortField(sort_by);
        String cacheKey = String.join("|",
                "ptImportance",
                String.valueOf(safeLimit),
                normalizeCachePart(q),
                normalizeCachePart(node_type),
                normalizeCachePart(province),
                String.format(Locale.ROOT, "%.3f", min_voltage),
                sortField);
        ResponseEntity<?> cached = businessCacheService.getResponse(cacheKey);
        if (cached != null) return cached;

        StringBuilder sb = new StringBuilder("MATCH (n) WHERE n.dataset = $dataset ");
        if (q != null && !q.trim().isEmpty()) {
            sb.append("AND toLower(n.name) CONTAINS toLower($q) ");
        }
        if (node_type != null && !node_type.isEmpty()) {
            sb.append("AND toLower(coalesce(n.type, 'substation')) = toLower($nodeType) ");
        }
        if (province != null && !province.trim().isEmpty()) {
            sb.append("AND toLower(n.province) CONTAINS toLower($province) ");
        }
        if (min_voltage > 0) {
            sb.append("AND coalesce(n.voltage_kv, 0) >= $minVoltage ");
        }
        sb.append("RETURN n.id AS node_id, n.name AS name, coalesce(n.type, 'substation') AS type, ");
        sb.append("coalesce(n.lng, 0) AS lon, coalesce(n.lat, 0) AS lat, ");
        sb.append("coalesce(n.voltage_kv, 0) AS voltage_kv, coalesce(n.province, '') AS province, ");
        sb.append("coalesce(n.city, '') AS city, coalesce(n.district, '') AS district, ");
        sb.append("coalesce(n.degree, 0) AS degree, coalesce(n.community_id, '') AS community_id, ");
        sb.append("coalesce(n.importance_score, 0) AS importance_score, ");
        sb.append("coalesce(n.final_importance_score, 0) AS final_importance_score, ");
        sb.append("coalesce(n.topology_core_score, 0) AS topology_core_score, ");
        sb.append("coalesce(n.boundary_gateway_score, 0) AS boundary_gateway_score, ");
        sb.append("coalesce(n.voltage_hub_score, 0) AS voltage_hub_score, ");
        sb.append("coalesce(n.source_access_score, 0) AS source_access_score, ");
        sb.append("coalesce(n.betweenness_score, 0) AS betweenness_score, ");
        sb.append("coalesce(n.participation_coefficient, 0) AS participation_coefficient, ");
        sb.append("coalesce(n.pagerank, 0) AS pagerank, ");
        sb.append("coalesce(n.weighted_degree, 0) AS weighted_degree, ");
        sb.append("coalesce(n.explicit_final_importance_score, 0) AS explicit_final_importance_score, ");
        sb.append("coalesce(n.legacy_final_importance_score, 0) AS legacy_final_importance_score, ");
        sb.append("coalesce(n.connectivity_pca_score, 0) AS connectivity_pca_score, ");
        sb.append("coalesce(n.delivery_rank, 0) AS delivery_rank, coalesce(n.ranking_scope, '') AS ranking_scope, ");
        sb.append("coalesce(n.base_final_importance_score, 0) AS base_final_importance_score, ");
        sb.append("coalesce(n.llm_score, 0) AS llm_score, coalesce(n.blended_score, 0) AS blended_score, ");
        sb.append("coalesce(n.llm_confidence, 0) AS llm_confidence, coalesce(n.national_core_flag, 0) AS national_core_flag, ");
        sb.append("coalesce(n.key_node_type, '') AS key_node_type, coalesce(n.decision_basis, '') AS decision_basis, ");
        sb.append("coalesce(n.web_evidence_score, 0) AS web_evidence_score, ");
        sb.append("coalesce(n.web_evidence_confidence, 0) AS web_evidence_confidence, ");
        sb.append("coalesce(n.structure_support_score, 0) AS structure_support_score, ");
        sb.append("coalesce(n.critical_role_tags, '') AS critical_role_tags, ");
        sb.append("coalesce(n.llm_rationale, '') AS llm_rationale ");
        
        // Sort
        sb.append("ORDER BY ").append(ptSortClause(sortField)).append(" LIMIT $limit");

        Neo4jClient.RunnableSpec spec = neo4jClient.query(sb.toString()).bind(dataset).to("dataset").bind(safeLimit).to("limit");
        if (q != null && !q.trim().isEmpty()) spec = spec.bind(q).to("q");
        if (node_type != null && !node_type.isEmpty()) spec = spec.bind(node_type).to("nodeType");
        if (province != null && !province.trim().isEmpty()) spec = spec.bind(province).to("province");
        if (min_voltage > 0) spec = spec.bind(min_voltage).to("minVoltage");

        Collection<Map<String, Object>> rows = spec.fetch().all();

        List<Map<String, Object>> items = new ArrayList<>();
        int rank = 1;
        for (Map<String, Object> row : rows) {
            Map<String, Object> item = new LinkedHashMap<>(row);
            item.put("rank", rank++);
            items.add(item);
        }

        Map<String, Object> result = new HashMap<>();
        result.put("items", items);
        result.put("total_available", items.size());
        result.put("returned", items.size());
        result.put("sort_by", sortField);
        return cacheResponse(cacheKey, result, POWER_IMPORTANCE_CACHE_TTL);
    }

    @GetMapping("/powertopology/geo")
    public ResponseEntity<?> getPtGeo(
            @RequestParam(required = false, defaultValue = "180") int limit,
            @RequestParam(required = false) String q,
            @RequestParam(required = false) String node_type,
            @RequestParam(required = false) String province,
            @RequestParam(required = false, defaultValue = "0") double min_voltage,
            @RequestParam(required = false) String sort_by,
            @RequestParam(required = false) String selected_node) {
        
        String dataset = "power";
        StringBuilder sb = new StringBuilder("MATCH (n) WHERE n.dataset = $dataset ");
        sb.append("AND n.lng IS NOT NULL AND n.lat IS NOT NULL ");
        sb.append("AND n.lng <> 0 AND n.lat <> 0 ");
        if (q != null && !q.trim().isEmpty()) sb.append("AND toLower(n.name) CONTAINS toLower($q) ");
        if (node_type != null && !node_type.isEmpty()) sb.append("AND toLower(coalesce(n.type, 'substation')) = toLower($nodeType) ");
        if (province != null && !province.trim().isEmpty()) sb.append("AND toLower(n.province) CONTAINS toLower($province) ");
        if (min_voltage > 0) sb.append("AND coalesce(n.voltage_kv, 0) >= $minVoltage ");

        sb.append("RETURN n.id AS id, n.name AS name, coalesce(n.type, 'substation') AS type, ");
        sb.append("n.lng AS lon, n.lat AS lat, coalesce(n.voltage_kv, 0) AS voltage_kv, ");
        sb.append("coalesce(n.province, '') AS province, coalesce(n.city, '') AS city, ");
        sb.append("coalesce(n.degree, 0) AS degree, coalesce(n.community_id, '') AS community_id, ");
        sb.append("coalesce(n.final_importance_score, 0) AS final_importance_score, ");
        sb.append("coalesce(n.importance_score, 0) AS importance_score, ");
        sb.append("coalesce(n.explicit_final_importance_score, 0) AS explicit_final_importance_score, ");
        sb.append("coalesce(n.blended_score, 0) AS blended_score, ");
        sb.append("coalesce(n.delivery_rank, 0) AS delivery_rank, ");
        sb.append("coalesce(n.key_node_type, '') AS key_node_type, ");
        sb.append("coalesce(n.llm_rationale, '') AS llm_rationale ");
        String sortField = safePtSortField(sort_by);
        sb.append("ORDER BY ").append(ptSortClause(sortField)).append(" LIMIT $limit");

        Neo4jClient.RunnableSpec spec = neo4jClient.query(sb.toString()).bind(dataset).to("dataset").bind(limit).to("limit");
        if (q != null && !q.trim().isEmpty()) spec = spec.bind(q).to("q");
        if (node_type != null && !node_type.isEmpty()) spec = spec.bind(node_type).to("nodeType");
        if (province != null && !province.trim().isEmpty()) spec = spec.bind(province).to("province");
        if (min_voltage > 0) spec = spec.bind(min_voltage).to("minVoltage");

        Collection<Map<String, Object>> nodeRows = spec.fetch().all();
        List<Map<String, Object>> nodes = new ArrayList<>(nodeRows);

        // Get edges between these nodes
        Set<String> nodeIds = nodes.stream().map(n -> (String) n.get("id")).collect(Collectors.toSet());
        List<Map<String, Object>> edges = new ArrayList<>();

        if (!nodeIds.isEmpty()) {
            String edgeQ = "MATCH (a)-[r]->(b) WHERE a.dataset = $dataset AND b.dataset = $dataset " +
                           "AND a.id IN $ids AND b.id IN $ids " +
                           "AND a.lng IS NOT NULL AND b.lng IS NOT NULL " +
                           "RETURN a.id AS source, b.id AS target, type(r) AS relation, " +
                           "a.lng AS source_lon, a.lat AS source_lat, b.lng AS target_lon, b.lat AS target_lat, " +
                           "coalesce(r.voltage_kv, 0) AS voltage_kv, coalesce(r.length_m, r.physical_length_m, 0) AS length_m " +
                           "LIMIT 1200";
            Collection<Map<String, Object>> edgeRows = neo4jClient.query(edgeQ)
                    .bind(dataset).to("dataset")
                    .bind(new ArrayList<>(nodeIds)).to("ids")
                    .fetch().all();
            edges.addAll(edgeRows);
        }

        // Compute bounds
        double minLon = 180, maxLon = -180, minLat = 90, maxLat = -90;
        for (Map<String, Object> node : nodes) {
            double lon = ((Number) node.get("lon")).doubleValue();
            double lat = ((Number) node.get("lat")).doubleValue();
            if (lon < minLon) minLon = lon;
            if (lon > maxLon) maxLon = lon;
            if (lat < minLat) minLat = lat;
            if (lat > maxLat) maxLat = lat;
        }
        if (nodes.isEmpty()) { minLon = 73; maxLon = 135; minLat = 18; maxLat = 53; }

        Map<String, Object> bounds = new HashMap<>();
        bounds.put("min_lon", minLon);
        bounds.put("max_lon", maxLon);
        bounds.put("min_lat", minLat);
        bounds.put("max_lat", maxLat);

        Map<String, Object> result = new HashMap<>();
        result.put("bounds", bounds);
        result.put("nodes", nodes);
        result.put("edges", edges);
        return ResponseEntity.ok(result);
    }

    @GetMapping("/powertopology/viewport")
    public ResponseEntity<?> getPtViewport(
            @RequestParam(required = false, defaultValue = "73") double min_lon,
            @RequestParam(required = false, defaultValue = "135") double max_lon,
            @RequestParam(required = false, defaultValue = "18") double min_lat,
            @RequestParam(required = false, defaultValue = "54") double max_lat,
            @RequestParam(required = false, defaultValue = "90000") int limit,
            @RequestParam(required = false, defaultValue = "120000") int edge_limit,
            @RequestParam(required = false) String q,
            @RequestParam(required = false) String node_type,
            @RequestParam(required = false) String province,
            @RequestParam(required = false, defaultValue = "0") double min_voltage,
            @RequestParam(required = false) String sort_by) {

        String dataset = "power";
        int nodeLimit = clamp(limit, 1, 100000);
        int edgeLimit = clamp(edge_limit, 1, 150000);

        double minLon = Math.min(min_lon, max_lon);
        double maxLon = Math.max(min_lon, max_lon);
        double minLat = Math.min(min_lat, max_lat);
        double maxLat = Math.max(min_lat, max_lat);
        if (maxLon - minLon < 0.001 || maxLat - minLat < 0.001) {
            minLon = 73; maxLon = 135; minLat = 18; maxLat = 54;
        }
        String sortField = safePtSortField(sort_by);
        String cacheKey = String.join("|",
                "ptViewport",
                String.format(Locale.ROOT, "%.4f", minLon),
                String.format(Locale.ROOT, "%.4f", maxLon),
                String.format(Locale.ROOT, "%.4f", minLat),
                String.format(Locale.ROOT, "%.4f", maxLat),
                String.valueOf(nodeLimit),
                String.valueOf(edgeLimit),
                normalizeCachePart(q),
                normalizeCachePart(node_type),
                normalizeCachePart(province),
                String.format(Locale.ROOT, "%.3f", min_voltage),
                sortField);
        ResponseEntity<?> cached = businessCacheService.getResponse(cacheKey);
        if (cached != null) return cached;

        StringBuilder where = new StringBuilder("n.dataset = $dataset ");
        where.append("AND n.lng IS NOT NULL AND n.lat IS NOT NULL ");
        where.append("AND n.lng <> 0 AND n.lat <> 0 ");
        where.append("AND n.lng >= $minLon AND n.lng <= $maxLon ");
        where.append("AND n.lat >= $minLat AND n.lat <= $maxLat ");
        if (q != null && !q.trim().isEmpty()) where.append("AND toLower(n.name) CONTAINS toLower($q) ");
        if (node_type != null && !node_type.isEmpty()) where.append("AND toLower(coalesce(n.type, 'substation')) = toLower($nodeType) ");
        if (province != null && !province.trim().isEmpty()) where.append("AND toLower(n.province) CONTAINS toLower($province) ");
        if (min_voltage > 0) where.append("AND coalesce(n.voltage_kv, 0) >= $minVoltage ");

        String nodeQuery = "MATCH (n) WHERE " + where +
                "RETURN n.id AS id, n.name AS name, coalesce(n.type, 'substation') AS type, " +
                "n.lng AS lon, n.lat AS lat, coalesce(n.voltage_kv, 0) AS voltage_kv, " +
                "coalesce(n.province, '') AS province, coalesce(n.city, '') AS city, " +
                "coalesce(n.degree, 0) AS degree, coalesce(n.community_id, '') AS community_id, " +
                "coalesce(n.final_importance_score, 0) AS final_importance_score, " +
                "coalesce(n.importance_score, 0) AS importance_score, " +
                "coalesce(n.explicit_final_importance_score, 0) AS explicit_final_importance_score, " +
                "coalesce(n.blended_score, 0) AS blended_score, " +
                "coalesce(n.delivery_rank, 0) AS delivery_rank, " +
                "coalesce(n.key_node_type, '') AS key_node_type, " +
                "coalesce(n.llm_rationale, '') AS llm_rationale " +
                "ORDER BY " + ptSortClause(sortField) + " LIMIT $limit";

        Neo4jClient.RunnableSpec nodeSpec = neo4jClient.query(nodeQuery)
                .bind(dataset).to("dataset")
                .bind(minLon).to("minLon")
                .bind(maxLon).to("maxLon")
                .bind(minLat).to("minLat")
                .bind(maxLat).to("maxLat")
                .bind(nodeLimit).to("limit");
        if (q != null && !q.trim().isEmpty()) nodeSpec = nodeSpec.bind(q).to("q");
        if (node_type != null && !node_type.isEmpty()) nodeSpec = nodeSpec.bind(node_type).to("nodeType");
        if (province != null && !province.trim().isEmpty()) nodeSpec = nodeSpec.bind(province).to("province");
        if (min_voltage > 0) nodeSpec = nodeSpec.bind(min_voltage).to("minVoltage");
        List<Map<String, Object>> nodes = new ArrayList<>(nodeSpec.fetch().all());

        String countQuery = "MATCH (n) WHERE " + where + "RETURN count(n) AS c";
        Neo4jClient.RunnableSpec countSpec = neo4jClient.query(countQuery)
                .bind(dataset).to("dataset")
                .bind(minLon).to("minLon")
                .bind(maxLon).to("maxLon")
                .bind(minLat).to("minLat")
                .bind(maxLat).to("maxLat");
        if (q != null && !q.trim().isEmpty()) countSpec = countSpec.bind(q).to("q");
        if (node_type != null && !node_type.isEmpty()) countSpec = countSpec.bind(node_type).to("nodeType");
        if (province != null && !province.trim().isEmpty()) countSpec = countSpec.bind(province).to("province");
        if (min_voltage > 0) countSpec = countSpec.bind(min_voltage).to("minVoltage");
        Long totalNodes = countSpec.fetch().one().map(m -> (Long) m.get("c")).orElse(0L);

        StringBuilder edgeWhere = new StringBuilder("a.dataset = $dataset AND b.dataset = $dataset ");
        edgeWhere.append("AND a.lng IS NOT NULL AND a.lat IS NOT NULL AND b.lng IS NOT NULL AND b.lat IS NOT NULL ");
        edgeWhere.append("AND a.lng >= $minLon AND a.lng <= $maxLon AND a.lat >= $minLat AND a.lat <= $maxLat ");
        edgeWhere.append("AND b.lng >= $minLon AND b.lng <= $maxLon AND b.lat >= $minLat AND b.lat <= $maxLat ");
        if (node_type != null && !node_type.isEmpty()) {
            edgeWhere.append("AND toLower(coalesce(a.type, 'substation')) = toLower($nodeType) ");
            edgeWhere.append("AND toLower(coalesce(b.type, 'substation')) = toLower($nodeType) ");
        }
        if (province != null && !province.trim().isEmpty()) {
            edgeWhere.append("AND toLower(a.province) CONTAINS toLower($province) ");
            edgeWhere.append("AND toLower(b.province) CONTAINS toLower($province) ");
        }
        if (min_voltage > 0) {
            edgeWhere.append("AND coalesce(r.voltage_kv, coalesce(a.voltage_kv, b.voltage_kv, 0)) >= $minVoltage ");
        }

        String edgeQuery = "MATCH (a)-[r]->(b) WHERE " + edgeWhere +
                "RETURN a.id AS source, b.id AS target, type(r) AS relation, " +
                "a.lng AS source_lon, a.lat AS source_lat, b.lng AS target_lon, b.lat AS target_lat, " +
                "coalesce(r.voltage_kv, 0) AS voltage_kv, coalesce(r.length_m, r.physical_length_m, 0) AS length_m, " +
                "coalesce(r.geometry, '') AS geometry " +
                "ORDER BY coalesce(r.voltage_kv, 0) DESC LIMIT $edgeLimit";
        Neo4jClient.RunnableSpec edgeSpec = neo4jClient.query(edgeQuery)
                .bind(dataset).to("dataset")
                .bind(minLon).to("minLon")
                .bind(maxLon).to("maxLon")
                .bind(minLat).to("minLat")
                .bind(maxLat).to("maxLat")
                .bind(edgeLimit).to("edgeLimit");
        if (node_type != null && !node_type.isEmpty()) edgeSpec = edgeSpec.bind(node_type).to("nodeType");
        if (province != null && !province.trim().isEmpty()) edgeSpec = edgeSpec.bind(province).to("province");
        if (min_voltage > 0) edgeSpec = edgeSpec.bind(min_voltage).to("minVoltage");
        List<Map<String, Object>> edges = new ArrayList<>(edgeSpec.fetch().all());

        Map<String, Object> bounds = new LinkedHashMap<>();
        bounds.put("min_lon", minLon);
        bounds.put("max_lon", maxLon);
        bounds.put("min_lat", minLat);
        bounds.put("max_lat", maxLat);

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("bounds", bounds);
        result.put("nodes", nodes);
        result.put("edges", edges);
        result.put("total_nodes_in_view", totalNodes);
        result.put("returned_nodes", nodes.size());
        result.put("returned_edges", edges.size());
        result.put("node_limit", nodeLimit);
        result.put("edge_limit", edgeLimit);
        result.put("sort_by", sortField);
        return cacheResponse(cacheKey, result, POWER_VIEWPORT_CACHE_TTL);
    }

    @GetMapping("/powertopology/communities")
    public ResponseEntity<?> getPtCommunities(
            @RequestParam(required = false, defaultValue = "48") int limit) {
        int safeLimit = clamp(limit, 1, 200);
        String cacheKey = "ptCommunities:" + safeLimit;
        ResponseEntity<?> cached = cachedCommunityResponse(cacheKey);
        if (cached != null) return cached;

        String dataset = "power";
        String queryStr = "MATCH (n:PowerNode) WHERE n.dataset = $dataset AND n.community_id IS NOT NULL " +
                          "AND n.community_id <> '' " +
                          "WITH n.community_id AS cid, count(n) AS node_count, max(coalesce(n.final_importance_score, 0)) AS top_importance " +
                          "ORDER BY node_count DESC LIMIT $limit " +
                          "RETURN cid AS community_id, node_count, top_importance";
        Collection<Map<String, Object>> rows = neo4jClient.query(queryStr)
                .bind(dataset).to("dataset")
                .bind(safeLimit).to("limit")
                .fetch().all();

        List<Map<String, Object>> communities = new ArrayList<>();
        List<String> communityIds = new ArrayList<>();
        for (Map<String, Object> row : rows) {
            Map<String, Object> comm = new LinkedHashMap<>();
            String cid = row.get("community_id") != null ? row.get("community_id").toString() : "";
            comm.put("community_id", cid);
            comm.put("node_count", row.get("node_count") != null ? ((Number) row.get("node_count")).intValue() : 0);
            comm.put("type_counts", new HashMap<String, Integer>());
            comm.put("province_count", 0);
            comm.put("provinces", new ArrayList<>());
            comm.put("top_node", "");
            comm.put("top_importance", row.get("top_importance") != null ? ((Number) row.get("top_importance")).doubleValue() : 0.0);
            communities.add(comm);
            if (!cid.isEmpty()) communityIds.add(cid);
        }

        Map<String, Map<String, Object>> byId = new HashMap<>();
        for (Map<String, Object> comm : communities) {
            byId.put(comm.get("community_id").toString(), comm);
        }

        if (!communityIds.isEmpty()) {
            String typeQuery = "MATCH (n:PowerNode) WHERE n.dataset = $dataset AND n.community_id IN $ids " +
                    "WITH n.community_id AS cid, coalesce(n.type, 'substation') AS type, count(*) AS c " +
                    "ORDER BY cid, c DESC " +
                    "WITH cid, collect({type: type, count: c})[0..5] AS type_counts " +
                    "RETURN cid, type_counts";
            for (Map<String, Object> row : neo4jClient.query(typeQuery)
                    .bind(dataset).to("dataset")
                    .bind(communityIds).to("ids")
                    .fetch().all()) {
                Map<String, Object> comm = byId.get(row.get("cid").toString());
                if (comm == null) continue;
                Map<String, Integer> typeCounts = new LinkedHashMap<>();
                Object typeRows = row.get("type_counts");
                if (typeRows instanceof Collection) {
                    for (Object item : (Collection<?>) typeRows) {
                        if (item instanceof Map) {
                            Map<?, ?> typeRow = (Map<?, ?>) item;
                            Object type = typeRow.get("type");
                            Object count = typeRow.get("count");
                            if (type != null && count instanceof Number) {
                                typeCounts.put(type.toString(), ((Number) count).intValue());
                            }
                        }
                    }
                }
                comm.put("type_counts", typeCounts);
            }

            String provinceQuery = "MATCH (n:PowerNode) WHERE n.dataset = $dataset AND n.community_id IN $ids " +
                    "AND n.province IS NOT NULL AND n.province <> '' " +
                    "WITH n.community_id AS cid, n.province AS province, count(*) AS c " +
                    "ORDER BY cid, c DESC " +
                    "WITH cid, count(province) AS province_count, collect(province)[0..5] AS provinces " +
                    "RETURN cid, province_count, provinces";
            for (Map<String, Object> row : neo4jClient.query(provinceQuery)
                    .bind(dataset).to("dataset")
                    .bind(communityIds).to("ids")
                    .fetch().all()) {
                Map<String, Object> comm = byId.get(row.get("cid").toString());
                if (comm == null) continue;
                comm.put("province_count", row.get("province_count") != null ? ((Number) row.get("province_count")).intValue() : 0);
                List<String> provinces = (List<String>) row.get("provinces");
                comm.put("provinces", provinces != null ? new ArrayList<>(new LinkedHashSet<>(provinces)) : new ArrayList<>());
            }

            String topNodeQuery = "MATCH (n:PowerNode) WHERE n.dataset = $dataset AND n.community_id IN $ids " +
                    "WITH n.community_id AS cid, n " +
                    "ORDER BY cid, coalesce(n.final_importance_score, 0) DESC " +
                    "WITH cid, collect(coalesce(n.name, n.id))[0] AS top_node " +
                    "RETURN cid, top_node";
            for (Map<String, Object> row : neo4jClient.query(topNodeQuery)
                    .bind(dataset).to("dataset")
                    .bind(communityIds).to("ids")
                    .fetch().all()) {
                Map<String, Object> comm = byId.get(row.get("cid").toString());
                if (comm != null) comm.put("top_node", row.get("top_node") != null ? row.get("top_node") : "");
            }
        }

        Map<String, Object> result = new HashMap<>();
        result.put("total", communities.size());
        result.put("communities", communities);
        result.put("cached", false);
        return cacheCommunityResponse(cacheKey, result);
    }

    @GetMapping("/powertopology/communities/{communityId}")
    public ResponseEntity<?> getPtCommunityDetail(
            @PathVariable String communityId,
            @RequestParam(required = false, defaultValue = "80") int limit) {
        int safeLimit = clamp(limit, 1, 300);
        String cacheKey = "ptCommunityDetail:" + communityId + ":" + safeLimit;
        ResponseEntity<?> cached = cachedCommunityResponse(cacheKey);
        if (cached != null) return cached;

        String dataset = "power";
        String queryStr = "MATCH (n) WHERE n.dataset = $dataset AND n.community_id = $commId " +
                          "RETURN n.id AS id, n.name AS name, coalesce(n.type, 'substation') AS type, " +
                          "coalesce(n.voltage_kv, 0) AS voltage_kv, coalesce(n.province, '') AS province, " +
                          "coalesce(n.city, '') AS city, coalesce(n.district, '') AS district, " +
                          "coalesce(n.degree, 0) AS degree, n.community_id AS community_id, " +
                          "coalesce(n.final_importance_score, 0) AS final_importance_score, " +
                          "coalesce(n.importance_score, 0) AS importance_score, " +
                          "coalesce(n.explicit_final_importance_score, 0) AS explicit_final_importance_score, " +
                          "coalesce(n.blended_score, 0) AS blended_score, " +
                          "coalesce(n.delivery_rank, 0) AS delivery_rank, " +
                          "coalesce(n.key_node_type, '') AS key_node_type, " +
                          "coalesce(n.llm_rationale, '') AS llm_rationale " +
                          "ORDER BY final_importance_score DESC LIMIT $limit";
        Collection<Map<String, Object>> rows = neo4jClient.query(queryStr)
                .bind(dataset).to("dataset")
                .bind(communityId).to("commId")
                .bind(safeLimit).to("limit")
                .fetch().all();

        Map<String, Integer> typeCounts = new HashMap<>();
        List<Map<String, Object>> nodes = new ArrayList<>();
        for (Map<String, Object> row : rows) {
            nodes.add(new LinkedHashMap<>(row));
            String type = row.get("type") != null ? row.get("type").toString() : "substation";
            typeCounts.merge(type, 1, Integer::sum);
        }

        Map<String, Object> result = new HashMap<>();
        result.put("community_id", communityId);
        result.put("node_count", nodes.size());
        result.put("type_counts", typeCounts);
        result.put("nodes", nodes);
        result.put("cached", false);
        return cacheCommunityResponse(cacheKey, result);
    }

    @GetMapping("/powertopology/subgraph")
    public ResponseEntity<?> getPtSubgraph(
            @RequestParam String entity,
            @RequestParam(defaultValue = "2") int depth,
            @RequestParam(defaultValue = "110") int limit) {
        String dataset = "power";
        int maxDepth = Math.min(3, Math.max(1, depth));

        // Check if entity exists (use .all() to avoid NoSuchRecordException)
        Collection<Map<String, Object>> rootCheck = neo4jClient.query(
            "MATCH (n) WHERE n.id = $entity AND n.dataset = $dataset RETURN n.id AS id LIMIT 1"
        ).bind(entity).to("entity").bind(dataset).to("dataset").fetch().all();

        if (rootCheck.isEmpty()) {
            Map<String, Object> empty = new HashMap<>();
            empty.put("root", entity);
            empty.put("found", false);
            empty.put("nodes", new ArrayList<>());
            empty.put("edges", new ArrayList<>());
            return ResponseEntity.ok(empty);
        }

        // Query nodes separately
        String nodesQuery = String.format(
            "MATCH (n) WHERE n.id = $entity AND n.dataset = $dataset " +
            "MATCH p=(n)-[*1..%d]-(m) " +
            "WHERE all(x in nodes(p) WHERE x.dataset = $dataset) " +
            "UNWIND nodes(p) AS nd " +
            "WITH DISTINCT nd " +
            "RETURN nd.id AS id, nd.name AS name, coalesce(nd.type, 'substation') AS type, " +
            "coalesce(nd.voltage_kv, 0) AS voltage_kv, coalesce(nd.province, '') AS province, " +
            "coalesce(nd.city, '') AS city, coalesce(nd.degree, 0) AS degree, " +
            "coalesce(nd.community_id, '') AS community_id, " +
            "coalesce(nd.final_importance_score, 0) AS final_importance_score, " +
            "coalesce(nd.importance_score, 0) AS importance_score, " +
            "coalesce(nd.explicit_final_importance_score, 0) AS explicit_final_importance_score, " +
            "coalesce(nd.blended_score, 0) AS blended_score, " +
            "coalesce(nd.delivery_rank, 0) AS delivery_rank, " +
            "coalesce(nd.key_node_type, '') AS key_node_type, " +
            "coalesce(nd.llm_rationale, '') AS llm_rationale " +
            "LIMIT %d",
            maxDepth, limit
        );

        Collection<Map<String, Object>> nodeRows = neo4jClient.query(nodesQuery)
                .bind(entity).to("entity")
                .bind(dataset).to("dataset")
                .fetch().all();

        // Query edges separately
        String edgesQuery = String.format(
            "MATCH (n) WHERE n.id = $entity AND n.dataset = $dataset " +
            "MATCH p=(n)-[*1..%d]-(m) " +
            "WHERE all(x in nodes(p) WHERE x.dataset = $dataset) " +
            "UNWIND relationships(p) AS rel " +
            "WITH DISTINCT startNode(rel).id AS src, endNode(rel).id AS tgt, type(rel) AS rtype " +
            "RETURN src, tgt, rtype " +
            "LIMIT %d",
            maxDepth, limit * 2
        );

        Collection<Map<String, Object>> edgeRows = neo4jClient.query(edgesQuery)
                .bind(entity).to("entity")
                .bind(dataset).to("dataset")
                .fetch().all();

        Map<String, Map<String, Object>> nodesMap = new LinkedHashMap<>();
        for (Map<String, Object> row : nodeRows) {
            String nid = (String) row.get("id");
            if (nid != null && !nodesMap.containsKey(nid)) {
                nodesMap.put(nid, new LinkedHashMap<>(row));
            }
        }

        Set<String> edgeKeys = new LinkedHashSet<>();
        List<Map<String, Object>> edgesList = new ArrayList<>();
        for (Map<String, Object> row : edgeRows) {
            String src = (String) row.get("src");
            String tgt = (String) row.get("tgt");
            String rtype = (String) row.get("rtype");
            if (src != null && tgt != null) {
                String key = src + "|" + rtype + "|" + tgt;
                if (edgeKeys.add(key)) {
                    Map<String, Object> edge = new HashMap<>();
                    edge.put("source", src);
                    edge.put("target", tgt);
                    edge.put("relation", rtype != null ? rtype : "CONNECTED_TO");
                    edgesList.add(edge);
                }
            }
        }

        Map<String, Object> result = new HashMap<>();
        result.put("root", entity);
        result.put("found", true);
        result.put("nodes", new ArrayList<>(nodesMap.values()));
        result.put("edges", edgesList);
        return ResponseEntity.ok(result);
    }

    // ==================== EXPLICIT NODE IDENTIFICATION ====================

    @GetMapping("/explicit-node-identification/datasets")
    public ResponseEntity<?> getExplicitDatasets() {
        List<Map<String, Object>> items = new ArrayList<>();

        // Build datasets from Neo4j for hillary and ep
        String[] datasets = {"hillary", "ep"};
        for (String ds : datasets) {
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("dataset", ds);
            item.put("algorithm", "MatrixPGTSPR");
            item.put("source_type", ds.equals("ep") ? "爱泼斯坦关系图" : "希拉里邮件图谱");

            // Get counts
            Long nodeCount = neo4jClient.query(
                "MATCH (n) WHERE n.dataset = $dataset RETURN count(n) AS c"
            ).bind(ds).to("dataset").fetch().one()
            .map(m -> (Long) m.get("c")).orElse(0L);

            Long edgeCount = neo4jClient.query(
                "MATCH (n)-[r]->() WHERE n.dataset = $dataset RETURN count(r) AS c"
            ).bind(ds).to("dataset").fetch().one()
            .map(m -> (Long) m.get("c")).orElse(0L);

            item.put("node_count", nodeCount);
            item.put("edge_count", edgeCount);

            // Get top node by the explicit ranking score when available.
            Optional<Map<String, Object>> topOpt = neo4jClient.query(
                "MATCH (n) WHERE n.dataset = $dataset " +
                "RETURN n.id AS id, n.name AS name, coalesce(n.matrix_pgtspr, n.score, n.degree, 0) AS score " +
                "ORDER BY score DESC LIMIT 1"
            ).bind(ds).to("dataset").fetch().one();
            
            if (topOpt.isPresent()) {
                item.put("top_node", topOpt.get().get("name"));
                Number score = (Number) topOpt.get().get("score");
                item.put("top_node_score", score != null ? score.doubleValue() : 0.0);
            } else {
                item.put("top_node", null);
                item.put("top_node_score", 0.0);
            }

            item.put("ranking_types", Arrays.asList("matrix_pgtspr_top", "projection_prior_top", "teleport_prior_top"));

            // Type counts
            Collection<Map<String, Object>> typeCounts = neo4jClient.query(
                "MATCH (n) WHERE n.dataset = $dataset RETURN labels(n)[0] AS type, count(n) AS c"
            ).bind(ds).to("dataset").fetch().all();
            Map<String, Long> typeCountsMap = new LinkedHashMap<>();
            for (Map<String, Object> row : typeCounts) {
                String type = row.get("type") != null ? row.get("type").toString() : "Entity";
                typeCountsMap.put(type, (Long) row.get("c"));
            }
            item.put("type_counts", typeCountsMap);

            items.add(item);
        }

        Map<String, Object> result = new HashMap<>();
        result.put("items", items);
        return ResponseEntity.ok(result);
    }

    @GetMapping("/explicit-node-identification/{dataset}/rankings")
    public ResponseEntity<?> getExplicitRankings(
            @PathVariable String dataset,
            @RequestParam(required = false, defaultValue = "matrix_pgtspr_top") String ranking,
            @RequestParam(required = false, defaultValue = "80") int limit,
            @RequestParam(required = false) String q,
            @RequestParam(required = false) String entity_type) {

        Map<String, String> rankingFields = new HashMap<>();
        rankingFields.put("matrix_pgtspr_top", "matrix_pgtspr");
        rankingFields.put("matrix_pgtspr", "matrix_pgtspr");
        rankingFields.put("projection_prior_top", "projection_prior");
        rankingFields.put("projection_prior", "projection_prior");
        rankingFields.put("teleport_prior_top", "teleport_prior");
        rankingFields.put("teleport_prior", "teleport_prior");
        rankingFields.put("degree", "degree");
        String rankingField = rankingFields.getOrDefault(ranking, "matrix_pgtspr");

        StringBuilder sb = new StringBuilder("MATCH (n) WHERE n.dataset = $dataset ");
        if (q != null && !q.trim().isEmpty()) {
            sb.append("AND toLower(n.name) CONTAINS toLower($q) ");
        }
        if (entity_type != null && !entity_type.isEmpty()) {
            sb.append("AND $entityType IN labels(n) ");
        }
        sb.append("RETURN n.id AS entity_id, n.name AS name, labels(n)[0] AS type, ");
        sb.append("coalesce(n.degree, 0) AS degree, ");
        sb.append("coalesce(n.in_degree, 0) AS in_degree, coalesce(n.out_degree, 0) AS out_degree, ");
        sb.append("coalesce(n.matrix_pgtspr, 0) AS matrix_pgtspr, ");
        sb.append("coalesce(n.projection_prior, 0) AS projection_prior, ");
        sb.append("coalesce(n.teleport_prior, 0) AS teleport_prior, ");
        sb.append("coalesce(n.").append(rankingField).append(", n.score, n.degree, 0) AS score ");
        sb.append("ORDER BY score DESC LIMIT $limit");

        Neo4jClient.RunnableSpec spec = neo4jClient.query(sb.toString())
                .bind(dataset).to("dataset")
                .bind(limit).to("limit");
        if (q != null && !q.trim().isEmpty()) spec = spec.bind(q).to("q");
        if (entity_type != null && !entity_type.isEmpty()) spec = spec.bind(entity_type).to("entityType");

        Collection<Map<String, Object>> rows = spec.fetch().all();

        List<Map<String, Object>> items = new ArrayList<>();
        int rank = 1;
        for (Map<String, Object> row : rows) {
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("rank", rank++);
            item.put("entity_id", row.get("entity_id"));
            item.put("name", row.get("name"));
            item.put("type", row.get("type") != null ? row.get("type") : "Entity");
            Number score = (Number) row.get("score");
            double scoreVal = score != null ? score.doubleValue() : 0.0;
            item.put("score", scoreVal);
            
            Map<String, Object> metrics = new HashMap<>();
            metrics.put("matrix_pgtspr", row.get("matrix_pgtspr") != null ? ((Number) row.get("matrix_pgtspr")).doubleValue() : scoreVal);
            metrics.put("projection_prior", row.get("projection_prior") != null ? ((Number) row.get("projection_prior")).doubleValue() : 0.0);
            metrics.put("teleport_prior", row.get("teleport_prior") != null ? ((Number) row.get("teleport_prior")).doubleValue() : 0.0);
            Number deg = (Number) row.get("degree");
            int degVal = deg != null ? deg.intValue() : 0;
            metrics.put("degree", degVal);
            metrics.put("in_degree", row.get("in_degree") != null ? ((Number) row.get("in_degree")).intValue() : 0);
            metrics.put("out_degree", row.get("out_degree") != null ? ((Number) row.get("out_degree")).intValue() : 0);
            item.put("metrics", metrics);
            
            items.add(item);
        }

        Map<String, Object> result = new HashMap<>();
        result.put("dataset", dataset);
        result.put("ranking", ranking);
        result.put("items", items);
        result.put("total_available", items.size());
        return ResponseEntity.ok(result);
    }
}
