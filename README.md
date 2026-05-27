# Knowledged-Graph

知识图谱前后端一体项目：

- `java/`: Spring Boot 后端，提供 Neo4j 图谱查询、问答示例、任务管理等 API。
- `java-front/`: React + Vite 前端，提供图谱总览、实体检索、子图探索、问答和电力拓扑展示界面。

## 环境要求

- JDK 11+
- Maven 3.8+
- Node.js 20+
- Neo4j 服务，默认地址 `bolt://localhost:7688`

## 启动后端

从仓库根目录运行：

```bash
mvn -f java/pom.xml spring-boot:run
```

默认配置：

- API 端口：`8082`
- Neo4j：`bolt://localhost:7688`
- SQLite：`java/db.sqlite`

可通过环境变量覆盖：

```bash
SERVER_PORT=8082 \
NEO4J_URI=bolt://localhost:7688 \
NEO4J_USERNAME=neo4j \
NEO4J_PASSWORD=123456 \
SQLITE_DB_PATH=java/db.sqlite \
mvn -f java/pom.xml spring-boot:run
```

如果需要运行后端里的 Python 导入任务，可配置：

```bash
APP_PYTHON_CONDA=conda
APP_PYTHON_ENV=tog
APP_PYTHON_IMPORTER=java/python_importer.py
APP_PYTHON_WORKDIR=java
```

## 启动前端

```bash
cd java-front
npm install
npm run dev
```

前端默认请求 `http://localhost:8082/api`。如需修改后端地址：

```bash
VITE_API_BASE=http://localhost:8082/api npm run dev
```

## 打包

后端：

```bash
mvn -f java/pom.xml package
```

前端：

```bash
cd java-front
npm run build
```
