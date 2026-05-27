# 数据库启动与数据重新导入说明

## 1. Neo4j

当前系统使用 Neo4j 存储图谱节点和关系。

默认连接配置：

```text
Bolt: bolt://localhost:7688
HTTP: http://localhost:7475
Username: neo4j
Password: 123456
```

当前机器上的 Neo4j 路径是：

```bash
/home/pengxf/software/neo4j-community-4.4.17
```

启动示例：

```bash
cd /home/pengxf/software/neo4j-community-4.4.17
bin/neo4j console
```

如果端口被占用，先确认进程：

```bash
ss -ltnp | grep -E ':7475|:7688'
```

## 1.1 Redis

Redis 使用 Docker 容器部署，监听所有网卡：

```text
Host: 0.0.0.0
Port: 6379
Password: 123456
Container: graph-system-redis
```

启动：

```bash
cd /home/pengxf/jim/project/GraphSystemFullstack
bash scripts/start-services.sh
```

测试：

```bash
docker exec graph-system-redis redis-cli -a 123456 ping
```

后端已接入 Redis 业务缓存：

```text
spring.redis.host=127.0.0.1
spring.redis.port=6379
spring.redis.password=123456
```

缓存范围：

```text
/api/powertopology/viewport              TTL 20 分钟
/api/powertopology/importance            TTL 10 分钟
/api/powertopology/communities           TTL 5 分钟
/api/powertopology/communities/{id}      TTL 5 分钟
/api/communities                         TTL 5 分钟
```

重新导入电网数据后清理旧缓存：

```bash
curl -X DELETE http://127.0.0.1:8082/api/cache/power
# 或者在项目根目录执行
bash scripts/clear-cache.sh
```

后端已开启 JSON gzip 压缩，浏览器访问大规模电网全量映射接口时会自动压缩传输。

## 1.2 PostgreSQL/PostGIS

当前机器没有 sudo 权限，PostGIS 使用 conda 用户态部署在项目目录：

```text
Runtime: /home/pengxf/jim/project/GraphSystemFullstack/.services/postgis
Data:    /home/pengxf/jim/project/GraphSystemFullstack/.services/postgres-data
Host:    0.0.0.0
Port:    5432
DB:      graphsystem
User:    graphsystem
Pass:    123456
```

已启用扩展：

```sql
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_topology;
```

连接测试：

```bash
PGPASSWORD=123456 .services/postgis/bin/psql -h 127.0.0.1 -p 5432 -U graphsystem -d graphsystem -c 'SELECT postgis_full_version();'
```

服务状态：

```bash
bash scripts/status-services.sh
```

停止：

```bash
bash scripts/stop-services.sh
```

前后端应用后台启动：

```bash
bash scripts/start-app.sh
```

前后端应用停止：

```bash
bash scripts/stop-app.sh
```

## 2. SQLite

SQLite 文件位于：

```text
GraphSystemFullstack/backend/db.sqlite
```

主要存储：

- 智能问答样例 `qa_examples`
- 问答历史 `qa_history`
- 数据导入任务记录 `process_tasks`

后端默认读取当前 `backend/db.sqlite`。也可以通过环境变量覆盖：

```bash
export SQLITE_DB_PATH=/absolute/path/to/db.sqlite
```

## 3. 后端配置

核心配置在：

```text
backend/src/main/resources/application.properties
```

默认端口和数据库配置：

```properties
server.port=${SERVER_PORT:8082}
spring.neo4j.uri=${NEO4J_URI:bolt://localhost:7688}
spring.neo4j.authentication.username=${NEO4J_USERNAME:neo4j}
spring.neo4j.authentication.password=${NEO4J_PASSWORD:123456}
spring.datasource.url=jdbc:sqlite:${SQLITE_DB_PATH:db.sqlite}
```

启动后端：

```bash
cd /home/pengxf/jim/project/GraphSystemFullstack/backend
mvn spring-boot:run
```

## 4. 前端配置

前端默认开发端口是 `5177`：

```bash
cd /home/pengxf/jim/project/GraphSystemFullstack/frontend
npm install
npm run dev
```

访问：

```text
http://localhost:5177
```

## 5. 重新导入数据

导入脚本：

```text
backend/python_importer.py
```

支持三个数据集：

```text
power     电力拓扑数据
hillary   希拉里邮件数据
epstein   爱泼斯坦数据
```

命令行直接导入：

```bash
cd /home/pengxf/jim/project/GraphSystemFullstack/backend
python python_importer.py --dataset power
python python_importer.py --dataset hillary
python python_importer.py --dataset epstein
```

通过后端接口启动导入任务：

```bash
curl -X POST 'http://localhost:8082/api/task/run?dataset=power'
curl -X POST 'http://localhost:8082/api/task/run?dataset=hillary'
curl -X POST 'http://localhost:8082/api/task/run?dataset=epstein'
```

查询任务：

```bash
curl 'http://localhost:8082/api/task/list'
```

终止任务：

```bash
curl -X POST 'http://localhost:8082/api/task/kill?taskId=任务ID'
```

## 6. 数据源路径

电力数据已在系统内合并为一个交付数据包。重新导入时，默认读取：

```bash
export GRAPH_SYSTEM_POWER_ROOT=/home/pengxf/jim/project/GraphSystemFullstack/data/power_v31_merged
export GRAPH_SYSTEM_EXPLICIT_OUTPUT_ROOT=/home/pengxf/jim/project/algorithm/Explicit_Node_Identification/output/outputs
export GRAPH_SYSTEM_HILLARY_GRAPH_DIR=/home/pengxf/jim/project/algorithm/graphrag-知识图谱社团划分/graphiti_output/cleaned
```

电力合并包来自：

```text
/home/pengxf/jim/project/PowerTopology_Community_for_KG_KeyNode_v31
/home/pengxf/jim/project/delivery_v1.4
```

合并后目录：

```text
data/power_v31_merged/
```

电力数据默认优先读取：

```text
input_internal/nodes.csv
input_internal/analysis_edges.csv
input_internal/importance_v31_enhanced_explicit.csv
input_internal/community_station_assignments_v31.csv
outputs/substations/keynode_rerank_llm_v31_national.csv
outputs/power_plants/power_plants_llm_rerank_v31.csv
outputs/switching_stations/switching_stations_llm_rerank_v31.csv
```

其中：

- `nodes.csv` 提供 `PowerNode` 节点、经纬度、节点类型、电压等级等基础属性。
- `analysis_edges.csv` 提供 `source`、`target`、`voltage_kv`、`length_m` 和 `geometry`。`geometry` 是 GeoJSON LineString，WebGL 地图会优先按它绘制真实线路轨迹。
- `importance_v31_enhanced_explicit.csv` 提供显式综合评分、连接性 PCA 分数、公式和旧版分数。
- `community_station_assignments_v31.csv` 提供社团编号。
- `outputs/*` 提供交付重排评分、外部证据评分、关键角色类型和解释文本。
- `geodata/` 保留旧 v31 的 GeoJSON 空间图层，便于 QGIS 或后续地图切片使用。

电网全量地图接口：

```bash
curl 'http://localhost:8082/api/powertopology/viewport?min_lon=-180&max_lon=180&min_lat=-90&max_lat=90&limit=90000&edge_limit=120000'
```

这个接口用于 `MapLibre GL JS + deck.gl` 渲染，支持后续改成按当前视野 bbox 分片加载。

## 7. 重新导入前的注意事项

- Neo4j 必须已经启动，并且密码与环境变量一致。
- 大规模导入前建议备份 Neo4j 和 `backend/db.sqlite`。
- 如果想全量重建图谱，需要先清理 Neo4j 中对应 `dataset` 的旧节点和关系，再执行导入。
- 导入脚本使用 `MERGE`，同 ID 节点会更新属性，通常不会重复创建节点。
- `epstein` 参数会在脚本内部映射为数据集标识 `ep`，前端展示名称仍使用“爱泼斯坦”。

## 8. Neo4j 索引

电力社团和电力地图查询依赖以下索引，当前库已经创建：

```cypher
CREATE INDEX power_dataset_community IF NOT EXISTS
FOR (n:PowerNode) ON (n.dataset, n.community_id);

CREATE INDEX power_dataset_type IF NOT EXISTS
FOR (n:PowerNode) ON (n.dataset, n.type);

CREATE INDEX power_dataset_score IF NOT EXISTS
FOR (n:PowerNode) ON (n.dataset, n.final_importance_score);
```

重新导入或迁移 Neo4j 后建议重新执行一次。索引状态检查：

```bash
/home/pengxf/software/neo4j-community-4.4.17/bin/cypher-shell -a bolt://localhost:7688 -u neo4j -p 123456 \
  "SHOW INDEXES YIELD name, labelsOrTypes, properties, state WHERE name STARTS WITH 'power_' RETURN name, labelsOrTypes, properties, state"
```
