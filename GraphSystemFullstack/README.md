# 图谱系统完整前后端项目

本目录把当前可运行的 Spring Boot 后端和 React/Vite 前端整理到同一个项目中，便于后续打包、迁移、重新导入数据和测试。

## 目录结构

```text
GraphSystemFullstack/
├── backend/                 # Spring Boot 后端，原 java/
│   ├── src/
│   ├── pom.xml
│   ├── db.sqlite            # 问答样例、任务记录等 SQLite 数据
│   └── python_importer.py   # Neo4j + SQLite 数据导入脚本
├── frontend/                # React + Vite 前端，原 java-front/
│   ├── src/
│   ├── package.json
│   └── package-lock.json
├── docs/
│   ├── DATABASE_AND_IMPORT.md
│   └── TEST_PLAN.md
└── scripts/
    └── smoke-test.sh
```

`node_modules`、`target`、`dist`、日志文件不需要纳入版本管理，已经在 `.gitignore` 排除；如果执行过安装或构建，它们会在本地重新生成。

## 技术栈

- 后端：Java 11、Spring Boot 2.7、Spring Web、Spring Data Neo4j、Spring Data JPA、SQLite JDBC
- 前端：React 19、TypeScript、Vite、ECharts、Cytoscape、MapLibre GL JS、deck.gl、Lucide React
- 数据库：Neo4j 4.4.x、SQLite
- 数据导入：Python、Neo4j Python Driver、CSV/JSON/JSONL 数据源

电网 GIS 拓扑已经切换为 `MapLibre GL JS + deck.gl` 的 WebGL 渲染方案：

- `/api/powertopology/viewport` 支持按 bbox 返回电网节点和线路。
- 全量模式默认加载全部有坐标的电力节点和边。
- 线路优先使用 Neo4j 边属性 `geometry` 中的 GeoJSON LineString 绘制真实轨迹；没有 geometry 时退回到起止节点直线。
- 前端仍保留 ECharts 中国地图代码作为可回退实现，但主页面使用 WebGL 地图。

## 启动顺序

0. 启动配套服务 Redis 和 PostGIS：

```bash
cd /home/pengxf/jim/project/GraphSystemFullstack
bash scripts/start-services.sh
```

服务连接信息：

```text
Redis:   0.0.0.0:6379 password=123456
PostGIS: 0.0.0.0:5432 db=graphsystem user=graphsystem password=123456
```

1. 启动 Neo4j，确认 Bolt 端口是 `7688`，HTTP 端口是 `7475`，账号默认 `neo4j/123456`。
2. 启动后端：

```bash
cd /home/pengxf/jim/project/GraphSystemFullstack/backend
mvn spring-boot:run
```

3. 启动前端：

```bash
cd /home/pengxf/jim/project/GraphSystemFullstack/frontend
npm install
npm run dev
```

也可以用项目脚本后台启动前后端：

```bash
cd /home/pengxf/jim/project/GraphSystemFullstack
bash scripts/start-app.sh
```

停止前后端：

```bash
bash scripts/stop-app.sh
```

4. 浏览器访问：

```text
http://localhost:5177
```

如果从同一局域网其他机器访问，使用本机 IP：

```text
http://192.168.110.33:5177
```

后端和前端都按所有网卡监听部署，不限制 `localhost`。

## 常用环境变量

后端可以通过环境变量切换端口、数据库和导入脚本路径：

```bash
export SERVER_PORT=8082
export NEO4J_URI=bolt://localhost:7688
export NEO4J_USERNAME=neo4j
export NEO4J_PASSWORD=123456
export SQLITE_DB_PATH=/home/pengxf/jim/project/GraphSystemFullstack/backend/db.sqlite
export APP_PYTHON_WORKDIR=/home/pengxf/jim/project/GraphSystemFullstack/backend
export REDIS_HOST=127.0.0.1
export REDIS_PORT=6379
export REDIS_PASSWORD=123456
export APP_CACHE_ENABLED=true
export POSTGIS_URL=jdbc:postgresql://127.0.0.1:5432/graphsystem
export POSTGIS_USERNAME=graphsystem
export POSTGIS_PASSWORD=123456
export GRAPH_SYSTEM_POWER_ROOT=/home/pengxf/jim/project/GraphSystemFullstack/data/power_v31_merged
```

## Redis 业务缓存

Redis 已接入后端业务缓存，默认地址 `127.0.0.1:6379`，密码 `123456`。当前重点缓存：

- `/api/powertopology/viewport`：电网全量映射，TTL 20 分钟。
- `/api/powertopology/importance`：电网关键站点排名，TTL 10 分钟。
- `/api/powertopology/communities` 和 `/api/powertopology/communities/{id}`：电网社团发现，TTL 5 分钟。
- `/api/communities`：通用社团接口，TTL 5 分钟。

响应里的 `cached` 字段可用于判断是否命中缓存。重新导入电网数据后清缓存：

```bash
curl -X DELETE http://127.0.0.1:8082/api/cache/power
# 或者
bash scripts/clear-cache.sh
```

后端已开启 JSON gzip 压缩，电网全量映射这类大响应在浏览器侧会自动压缩传输。

数据导入脚本支持这些路径覆盖：

```bash
export GRAPH_SYSTEM_ROOT=/home/pengxf/jim/project/GraphSystemFullstack
export GRAPH_SYSTEM_POWER_ROOT=/home/pengxf/jim/project/GraphSystemFullstack/data/power_v31_merged
export GRAPH_SYSTEM_EXPLICIT_OUTPUT_ROOT=/home/pengxf/jim/project/algorithm/Explicit_Node_Identification/output/outputs
export GRAPH_SYSTEM_HILLARY_GRAPH_DIR=/home/pengxf/jim/project/algorithm/graphrag-知识图谱社团划分/graphiti_output/cleaned
```

电力数据已合并到系统目录：

```text
data/power_v31_merged/
```

该目录整合了 `PowerTopology_Community_for_KG_KeyNode_v31` 的基础拓扑与 GeoJSON 图层，以及 `delivery_v1.4` 的显式评分、外部证据、模型脚本和输出榜单。电力导入脚本默认优先读取这个合并目录。

## 维护入口说明

没有保留隐藏后门或绕过认证的入口。为了后续维护，系统保留了明确可见的维护能力：

- `/api/task/run?dataset=power|hillary|epstein`：启动数据导入任务
- `/api/task/list`：查看任务状态
- `/api/task/kill?taskId=...`：终止仍在运行的导入任务
- 环境变量覆盖 Neo4j、SQLite 和数据源路径

这些入口都写在文档里，便于排查问题和重新导入数据。

## 测试

构建测试：

```bash
cd backend && mvn -DskipTests compile
cd ../frontend && npm run build
```

运行接口冒烟和边界测试：

```bash
cd /home/pengxf/jim/project/GraphSystemFullstack
bash scripts/smoke-test.sh
```

数据库和导入细节见 [docs/DATABASE_AND_IMPORT.md](docs/DATABASE_AND_IMPORT.md)，测试范围见 [docs/TEST_PLAN.md](docs/TEST_PLAN.md)，本次测试记录见 [docs/TEST_REPORT.md](docs/TEST_REPORT.md)。
