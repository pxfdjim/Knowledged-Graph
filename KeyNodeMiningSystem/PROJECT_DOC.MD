# 电力网络可视化与关键节点分析系统

## 项目概述

本系统提供电力网络的 **GIS 地图可视化** 和 **拓扑图分析** 两大核心功能。支持上传 SHP 格式的电力设备数据（变电站、输电线路、杆塔等）和 CSV 格式的拓扑节点/边数据。在此基础上，通过 **STFRank 算法** 识别电网中的关键节点，评估网络鲁棒性，并支持多算法对比分析。

**架构**：Vue 3 + TypeScript（前端） → FastAPI + SQLite + Celery/Redis（后端）

**核心能力**：
- SHP 文件解析与 GIS 地图渲染（Leaflet Canvas，高德底图）
- CSV 拓扑数据导入与网络图可视化（节点聚合、视野懒加载）
- STFRank 关键节点识别（含语义加权、鲁棒性分析）
- 异步任务处理（Celery + Redis + WebSocket 实时推送）
- 三级缓存系统（内存 LRU → Redis → 文件系统）
- 性能监控（Prometheus 指标 + 系统资源追踪）

---

## 技术栈

| 层级 | 技术 | 说明 |
|------|------|------|
| 前端框架 | Vue 3 + TypeScript + Vite | 组合式 API，`<script setup>` 语法 |
| 状态管理 | Pinia | localStorage 持久化 |
| 地图渲染 | Leaflet + Canvas 渲染器 | 高德瓦片底图 |
| 图表 | ECharts 6 | 鲁棒性曲线 |
| UI 库 | Element Plus | 折叠面板等组件 |
| 后端框架 | FastAPI | 异步 Web 框架 |
| 数据库 | SQLite + R-tree 空间索引 | GIS 要素 + 拓扑节点/边 |
| 异步任务 | Celery + Redis + eventlet | 任务队列，支持优先级 |
| 缓存 | 三级缓存（内存/Redis/文件） | LRU 淘汰，自动回写 |
| 监控 | Prometheus + psutil | API/任务/缓存/系统指标 |
| 算法 | scipy + numpy + networkx | 稀疏矩阵运算，STFRank |

---

## 项目结构

```
毕设-demo/
├── vue-front/                     # Vue 3 前端
│   ├── src/
│   │   ├── views/
│   │   │   ├── Home.vue           # 首页（功能入口）
│   │   │   ├── Login.vue          # 登录
│   │   │   ├── Register.vue       # 注册
│   │   │   ├── Layout.vue         # 主布局（侧边栏 + 内容区）
│   │   │   ├── GisMap.vue         # GIS 地图页面
│   │   │   ├── Topology.vue       # 拓扑图页面
│   │   │   └── NodeRecognition.vue # 关键节点识别（STFRank）
│   │   ├── components/
│   │   │   ├── Header.vue         # 顶部导航栏
│   │   │   └── maps/
│   │   │       └── TopologyMap.vue # 核心地图组件（被 Topology 和 NodeRecognition 复用）
│   │   ├── stores/
│   │   │   ├── gis.store.js       # GIS 状态
│   │   │   ├── topology.store.js   # 拓扑状态（含分析结果）
│   │   │   └── user.js            # 用户认证
│   │   ├── router/index.ts        # 路由配置
│   │   ├── assets/                # 样式（Linear 设计系统 + CSS 变量 + 特效）
│   │   └── main.ts                # 应用入口
│   └── package.json
│
├── fastapi/                       # FastAPI 后端
│   ├── main.py                    # 应用入口，所有 API 端点（~2600 行）
│   ├── db.py                      # SQLite 数据库层（GISDatabase + TopologyDatabase）
│   ├── algorithms.py              # STFRank 算法 + 鲁棒性分析 + 基准测试
│   ├── celery_app.py              # Celery 配置 + 异步任务定义
│   ├── cache_manager.py           # 三级缓存管理器
│   ├── monitoring.py              # Prometheus 性能监控
│   ├── requirements.txt           # Python 依赖
│   ├── fix_db.py                  # 数据库迁移脚本
│   ├── start_async_system.bat     # 一键启动（Redis + Celery + FastAPI）
│   ├── stop_all_services.bat      # 一键停止
│   ├── test_*.py                  # 测试文件
│   └── data/                      # 数据库 + 缓存文件
│
└── spring-boot/                   # Spring Boot 备选后端（GeoTools，基础框架）
```

---

## 核心架构

### 前端路由

```
/                       → Home.vue
/login                  → Login.vue
/register               → Register.vue
/layout                 → Layout.vue（嵌套布局）
  ├── /layout/gis       → GisMap.vue
  ├── /layout/topology  → Topology.vue
  └── /layout/node      → NodeRecognition.vue
```

`App.vue` 使用 `<keep-alive>` 缓存 `GisMap` 和 `Topology` 组件，路由切换不丢失状态。

### 组件关系

```
App.vue
└── RouterView
    └── Layout.vue                    # 侧边栏导航 + 主内容区
        ├── GisMap.vue                # 直接使用 Leaflet
        ├── Topology.vue              # 使用 TopologyMap 组件
        │   └── TopologyMap.vue       # 复用核心地图组件
        └── NodeRecognition.vue        # 使用 TopologyMap + ECharts
            └── TopologyMap.vue
```

### 数据流

**GIS 流程**：
```
SHP 文件上传 → FastAPI 解析（pyshp）→ 坐标转换(GPS→WGS84)
→ 计算边界框 → 写入 SQLite + R-tree 索引 → 返回 dataset_id
→ 前端地图视野变化 → 防抖 → GET /gis/features → R-tree 空间查询
→ GeoJSON 返回 → Leaflet Canvas 渲染
```

**拓扑流程**：
```
CSV 上传 → FastAPI 解析（pandas）→ WKT 几何提取
→ 写入 topology_nodes / topology_edges 表 → 返回 dataset_id
→ 地图视野变化 → GET /topology/range → 空间查询 + 节点聚合
→ 前端 TopologyMap 渲染（聚合点/明细点/边/高亮）
```

---

## 数据库设计

使用单个 SQLite 文件 `fastapi/data/gis.db`，GIS 和拓扑数据通过 `data_type` 字段区分。

### 核心表结构

**datasets** — 统一的数据集元数据表：

| 字段 | 类型 | 说明 |
|------|------|------|
| `dataset_id` | TEXT UNIQUE | UUID 主键 |
| `name` | TEXT | 数据集名称 |
| `data_type` | TEXT | `'gis'` 或 `'topology'` |
| `feature_count` | INTEGER | 要素总数 |
| `bbox_min_x/y`, `bbox_max_x/y` | REAL | 边界框 |
| `uploaded_at` | TIMESTAMP | 上传时间 |

**gis_features** — GIS 要素表：

| 字段 | 类型 | 说明 |
|------|------|------|
| `dataset_id` | TEXT FK | 关联数据集 |
| `layer_name` | TEXT | 图层名（如"变电站"、"输电线路"） |
| `geom_type` | TEXT | Point / LineString / Polygon |
| `properties` | TEXT | JSON 属性 |
| `geometry` | BLOB | WKB 几何数据 |
| `bbox_*` | REAL×4 | 边界框 |

**topology_nodes** — 拓扑节点表：

| 字段 | 类型 | 说明 |
|------|------|------|
| `dataset_id` + `node_id` | TEXT PK | 复合主键 |
| `node_type` | TEXT | substation / power_plant / tower / transformer |
| `voltage_kv` | REAL | 电压等级 |
| `capacity_mw` | REAL | 发电容量 |
| `lng`, `lat` | REAL | 经纬度 |
| `geometry_wkt` | TEXT | WKT 几何 |
| `intrinsic_score` | REAL | 语义重要度评分 |

**topology_edges** — 拓扑边表：

| 字段 | 类型 | 说明 |
|------|------|------|
| `dataset_id` + `edge_id` | TEXT PK | 复合主键 |
| `source`, `target` | TEXT | 起止节点 ID |
| `line_type` | TEXT | transmission / distribution / cable |
| `voltage_kv` | REAL | 电压等级 |
| `length_m` | REAL | 线路长度 |
| `weight_factor` | REAL | 语义权重系数 |
| `coords` | TEXT | JSON 坐标数组 |

### 空间索引

三张 R-tree 虚拟表：`gis_features_rtree`、`topology_nodes_rtree`、`topology_edges_rtree`，加速边界框查询。

---

## 前端核心模块

### TopologyMap.vue — 核心地图组件

被 `Topology.vue` 和 `NodeRecognition.vue` 共用，封装了完整的拓扑网络渲染逻辑。

**Props**：
| 属性 | 类型 | 说明 |
|------|------|------|
| `datasetId` | String | 数据集 ID |
| `highlightNodeIds` | Array | 高亮节点 ID 列表 |
| `includeEdges` | Boolean | 是否渲染边（默认 true） |
| `autoFitBounds` | Boolean | 自动缩放到高亮节点 |
| `showControls` | Boolean | 是否显示地图控件 |

**暴露方法**（父组件通过 ref 调用）：`fitBounds()`、`flyTo()`、`getNodeLatLng()`、`reloadViewport()`

**核心机制**：
- **视野懒加载**：监听 `moveend`/`zoomend` 事件，220ms 防抖，请求序列号防止竞态
- **节点聚合**：低缩放级别启用网格聚合，点击聚合点放大查看明细
- **视觉编码**：节点按类型着色（电厂=橙、变电站=蓝、变压器=紫、杆塔=绿），聚合点=橙红色
- **边渲染**：zoom ≥ 8 时才加载边，按电压等级着色和调整线宽
- **高亮层**：Top 10 黄色脉动动画、Top 11-50 紫色、Top 51+ 蓝色

### GIS 地图（GisMap.vue）

- SHP 文件夹上传（webkitdirectory），支持 GBK 编码
- 图层控制面板（勾选切换、按图层着色）
- 数据集管理（列表、选择、加载、删除）
- GIS → 拓扑转换：可从 GIS 数据生成拓扑数据集

### 拓扑图（Topology.vue）

- CSV 节点/边文件上传
- 数据集 CRUD（选择、加载、删除、编辑名称/描述）
- 视野统计面板（原始节点/聚合节点/边数量/聚合状态）
- 通过 TopologyMap 组件渲染完整网络

### 关键节点识别（NodeRecognition.vue）

- **算法配置**：解析法/数值法、Sigma、步长、收敛精度、最大迭代等
- **语义加权**：可选的电气属性融合（电压等级、设备类型、发电容量、变压枢纽、线路权重）
- **结果展示**（四个标签页）：
  1. **节点排名**：可排序表格（排名、名称、电压、省份、城市、STFRank 值），导出 CSV
  2. **网络指标**：连通性、密度、鲁棒性评分、计算时间卡片 + ECharts 鲁棒性曲线
  3. **参数信息**：算法参数摘要
  4. **地图可视化**：TopologyMap 嵌入，按排名分层着色
- **节点详情面板**：点击地图节点显示排名、STFRank 值、电气参数、类型权重，支持跳转排名表格
- **算法对比**：STFRank vs 度中心性 vs 介数中心性 vs 接近中心性，计算 Top 10 匹配度

---

## 后端 API 完整列表

### GIS 模块

| 方法 | 端点 | 功能 |
|------|------|------|
| POST | `/gis/parse-shp` | 临时解析 SHP（不持久化） |
| POST | `/gis/upload-shp` | 上传 SHP 到数据库 |
| GET | `/gis/datasets` | 数据集列表 |
| GET | `/gis/layers/{dataset_id}` | 图层统计 |
| GET | `/gis/features` | 空间范围查询（R-tree） |
| DELETE | `/gis/dataset/{dataset_id}` | 删除数据集 |
| POST | `/gis/{dataset_id}/generate-topology` | GIS 转拓扑 |

### 拓扑模块

| 方法 | 端点 | 功能 |
|------|------|------|
| POST | `/topology/upload-csv` | 上传节点/边 CSV |
| GET | `/topology/datasets` | 拓扑数据集列表 |
| GET | `/topology/summary` | 数据集摘要（节点/边数） |
| GET | `/topology/range` | 视野范围查询（含聚合） |
| DELETE | `/topology/dataset/{dataset_id}` | 删除 |
| PUT | `/topology/dataset/{dataset_id}` | 编辑名称/描述 |

### 分析模块

| 方法 | 端点 | 功能 |
|------|------|------|
| POST | `/topology/analysis/stfrank` | 同步执行 STFRank |
| POST | `/topology/analysis/stfrank/async` | 异步执行（返回 task_id） |
| POST | `/topology/analysis/benchmark` | 算法对比 |
| POST | `/topology/analysis/benchmark/async` | 异步算法对比 |
| GET | `/topology/analysis/{dataset_id}/results` | 查询缓存分析结果 |
| DELETE | `/topology/analysis/cache` | 清空分析缓存 |

### 任务管理

| 方法 | 端点 | 功能 |
|------|------|------|
| GET | `/tasks/{task_id}/status` | 查询任务进度 |
| GET | `/tasks/{task_id}/result` | 获取任务结果 |
| DELETE | `/tasks/{task_id}` | 取消任务 |
| WebSocket | `/ws/tasks/{task_id}/progress` | 实时进度推送 |

### 缓存与监控

| 方法 | 端点 | 功能 |
|------|------|------|
| GET | `/cache/stats` | 缓存统计（命中率、大小） |
| GET | `/cache/health` | 缓存健康检查 |
| DELETE | `/cache/clear-all` | 清空全部缓存 |
| GET | `/monitoring/metrics` | Prometheus 格式指标 |
| GET | `/monitoring/stats` | JSON 性能统计 |
| GET | `/monitoring/health` | 监控系统健康 |

---

## STFRank 算法

### 核心原理

STFRank 基于节点动态支配模型，核心方程为：

$$\frac{d\psi_i}{dt} = \sigma \sum_{j} A_{ij}(1 - \psi_j) - \psi_i$$

其中 $\psi_i$ 是节点 $i$ 的支配状态（0~1），$A$ 是邻接矩阵，$\sigma$ 是影响力参数。

**物理意义**：第一项表示节点通过邻居获得的影响力（邻居越重要，获取越多），第二项是自身状态的衰减。

**解析解**（$\sigma$ 小于临界值时）：$\psi = \sigma(\sigma A + I)^{-1} A \cdot \mathbf{1}$

**数值解**（大规模网络）：欧拉法迭代，$\psi_i^{(t+1)} = \psi_i^{(t)} + dt[\sigma \sum A_{ij}(1-\psi_j) - \psi_i]$

### Sigma 参数

$\sigma$ 控制影响力传播强度，自动计算策略：
- `degree_based`：$\sigma = 1/(\text{maxDegree} \times 1.2)$（快速保守估计）
- `spectral_radius`：通过幂迭代估算最大特征值，$\sigma = 0.9/\lambda_{max}$（更精确）

### 算法自动选择

| 网络规模 | 方法 | 原因 |
|----------|------|------|
| N < 50,000 | 解析法（spsolve） | 稀疏矩阵求逆可行 |
| 50,000 ~ 150,000 | 解析法或数值法 | 取决于内存 |
| N > 150,000 | 数值法（迭代） | 避免内存溢出 |

### 语义加权扩展

当启用语义加权时，两个维度融合入算法：

**节点固有重要性**（$v_i$）：综合评分归一化到 [0,1]：
- 电压等级：幂函数映射（1000kV→1.00, 500kV→0.64, 110kV→0.24, 10kV→0.05）
- 设备类型：变电站=1.0, 发电厂=0.9, 杆塔端点=0.3
- 发电容量：仅对发电厂生效
- 变压枢纽加权：连接多电压等级 → 额外提升

**边语义权重**（加权邻接矩阵）：高电压/长距离/主干线路获得更高权重。

最终方程扩展为：$\psi = \sigma A'(1-\psi) - \psi + \alpha v$，其中 $A'$ 是加权邻接矩阵，$\alpha$ 控制语义影响强度。

### 鲁棒性分析

按 STFRank 值降序模拟攻击：依次移除关键节点，采样记录最大连通分量和边数量的衰减曲线，评估网络脆弱性。

---

## 缓存系统

三级缓存架构，读取时逐级回写：

```
请求 → L1 内存(LRU) → L2 Redis → L3 文件系统 → 重新计算
         命中返回       命中回写L1    命中回写L2+L1
```

| 层级 | 实现 | 容量 | TTL | 适用场景 |
|------|------|------|-----|----------|
| L1 内存 | OrderedDict LRU | 200 项 | 无 | 高频访问 |
| L2 Redis | redis://localhost:6379/0 | - | 24h | 跨进程共享 |
| L3 文件 | JSON 文件（MD5 哈希命名） | 磁盘容量 | 永久 | 持久化 |

**缓存键格式**：`network_analysis:{MD5(dataset_id + algorithm + sorted_params_json)}`

---

## 异步任务系统

**Celery 配置**：
- Broker/Backend：Redis `localhost:6379/0`
- 序列化：JSON
- Worker 池：eventlet（Windows 兼容），并发 2
- 超时：软限制 1h，硬限制 2h

**优先级队列**：

| 队列 | 任务 |
|------|------|
| `high_priority` | STFRank 分析 |
| `medium_priority` | 算法对比 |
| `default` | 其他任务 |

**任务状态推送**：WebSocket 端点 `/ws/tasks/{task_id}/progress`，每 2 秒推送进度百分比。

---

## 运行指南

### 前端

```bash
cd vue-front
npm install
npm run dev          # 开发服务器 → http://localhost:5174
```

### 后端（基础模式）

```bash
cd fastapi
pip install -r requirements.txt
python main.py       # FastAPI → http://localhost:8000
```

### 后端（完整异步模式）

```bash
# 一键启动（Windows）
start_async_system.bat

# 或手动：
# 1. 确保 Redis 运行
# 2. 启动 Celery Worker
celery -A celery_app worker --loglevel=info --pool=eventlet -Q high_priority,medium_priority,default
# 3. 启动 FastAPI
uvicorn main:app --reload

# 可选：启动 Flower 监控
flower -A celery_app --port=5555
```

### 停止服务

```bash
stop_all_services.bat   # 一键停止所有服务
```

### API 文档

FastAPI 启动后访问 `http://localhost:8000/docs` 查看交互式 Swagger 文档。

---

## 测试

```bash
cd fastapi

# 确保 FastAPI 运行后执行
python test_api.py                  # API 端点 + 数据库架构
python test_algorithms.py           # STFRank 算法（sigma 估计、收敛性、自动选择）
python test_async_tasks.py          # Celery 任务 + WebSocket 端点
python test_optimization_stage3.py  # 缓存 + 监控 + Celery 配置
```

---

## 性能设计要点

1. **空间索引**：所有几何查询走 R-tree，复杂查询 O(log n)
2. **稀疏矩阵**：CSR 格式存储邻接矩阵，避免稠密操作
3. **Canvas 渲染**：Leaflet Canvas 渲染大量要素，优于默认 SVG
4. **节点聚合**：低缩放级别大幅减少渲染元素（15 万节点 → 数百聚合点）
5. **防抖 + 序列号**：地图视野变化 220ms 防抖，请求序列号防竞态
6. **边延迟加载**：zoom < 8 不加载边，边上限 4000
7. **三级缓存**：相同参数的计算结果缓存到磁盘，避免重复运算

---

## 数据格式要求

### SHP 文件（GIS）

- 必须包含 `.shp`、`.shx`、`.dbf`、`.prj` 四个文件
- 支持 Point、LineString、Polygon 几何类型
- 属性表支持中文（GBK 编码自动检测）
- 坐标系支持 EPSG:3857 和 EPSG:4326

### CSV 文件（拓扑）

**nodes.csv**（必需列）：
- `node_id`：节点唯一标识
- `name`：节点名称（可选）
- `geometry_wkt`：WKT 格式坐标，如 `POINT(116.4 39.9)`（可选）
- `latitude`/`longitude`：经纬度（替代 geometry_wkt）
- `node_type`：节点类型（可选）
- `voltage_kv`：电压等级（可选）

**edges.csv**（必需列）：
- `edge_id`：边唯一标识
- `from_node`/`to_node`：起止节点 ID
- `geometry_wkt`：WKT 格式折线（可选）
- `coords`：JSON 坐标数组，如 `[[lng1,lat1],[lng2,lat2]]`
- `voltage_kv`：电压等级（可选）
- `length_m`：长度（可选）
