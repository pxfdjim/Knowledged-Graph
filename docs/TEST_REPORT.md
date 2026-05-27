# 本次测试记录

测试时间：2026-05-24 20:33-20:36

## 构建结果

后端：

```text
mvn -DskipTests compile
BUILD SUCCESS
编译 13 个 Java 源文件
```

前端：

```text
npm ci
found 0 vulnerabilities

npm run build
✓ built in 6.62s
```

前端构建有 Vite chunk 体积提示，属于性能优化提示，不影响构建成功。

新增 WebGL GIS 依赖后，前端构建仍通过。`maplibre-gl` 被 Vite 单独切成独立 chunk。

## 冒烟测试结果

执行：

```bash
bash scripts/smoke-test.sh
```

结果：

```text
[PASS] 图谱总览
[PASS] 电网总览
[PASS] 电网 GIS 默认边界
[PASS] 电网 WebGL 视野接口
[PASS] 电网 GIS limit=0 边界
[PASS] 电网重要性空分页边界
[PASS] 显式节点数据集
[PASS] 问答样例
[PASS] 任务列表
[PASS] 前端首页
Smoke tests completed.
```

## 服务部署验证

Redis：

```text
Container: graph-system-redis
Listen: 0.0.0.0:6379
Password: 123456
redis-cli ping: PONG
```

PostGIS：

```text
Runtime: .services/postgis
Listen: 0.0.0.0:5432
Database: graphsystem
User: graphsystem
Password: 123456
PostGIS: 3.6
```

前后端外部访问：

```text
Frontend: http://192.168.110.33:5177 HTTP 200
Backend:  http://192.168.110.33:8082/api/powertopology/overview HTTP 200
```

当前监听端口：

```text
0.0.0.0:5177  前端 Vite
*:8082        Spring Boot 后端
*:7475        Neo4j HTTP
*:7688        Neo4j Bolt
0.0.0.0:6379  Redis
0.0.0.0:5432  PostGIS
```

## 额外边界请求

非法排序字段：

```text
GET /api/powertopology/geo?limit=5&sort_by=bad_field
HTTP 200
```

结果：后端没有崩溃，回退到默认排序并返回节点。

未知显式节点数据集：

```text
GET /api/explicit-node-identification/unknown/rankings?limit=5
HTTP 200
```

结果：返回空 `items`，没有服务端异常。

空问题问答：

```text
GET /api/qa/ask?dataset=hillary&question=
HTTP 200
```

结果：返回兜底回答，`matched=false`。

不存在的电力社团：

```text
GET /api/powertopology/communities/not-exists?limit=5
HTTP 200
```

结果：返回空节点列表，页面层可以据此展示无数据状态。

电力社团发现接口优化：

```text
GET /api/powertopology/communities?limit=47
首次：1.149s
缓存后：0.012s
```

优化内容：

- Neo4j 新增索引 `power_dataset_community`、`power_dataset_type`。
- 后端从逐社区子查询改为批量聚合查询。
- 社团列表和社团详情都加入 TTL 缓存。

社团详情缓存验证：

```text
GET /api/powertopology/communities/6?limit=80
首次：0.471s
缓存后：0.006s
```

电网 WebGL 全量接口：

```text
GET /api/powertopology/viewport?min_lon=-180&max_lon=180&min_lat=-90&max_lat=90&limit=90000&edge_limit=120000
HTTP 200
```

结果：返回 79,132 个节点、84,424 条边。中国常规 bbox `73,18,135,54` 返回 79,131 个节点、84,423 条边，少 1 个是因为有节点坐标落在该 bbox 之外；全局 bbox 可以完整取回。

## 当前仍建议后续补强

- 后端还没有 JUnit 自动化单元测试，当前主要靠编译、接口冒烟和手工边界请求。
- 前端大 bundle 已超过 Vite 默认建议值，后续可以做路由级动态 import。
- `/api/task/run` 会真实启动导入任务，本次没有触发，以避免重复写入 Neo4j 数据。
