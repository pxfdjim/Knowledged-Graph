# PowerTopology 社团划分与知识图谱/关键节点识别交付文件说明

本数据包用于交接当前 v31 版本的电力 GIS 拓扑社团划分结果，并为后续知识图谱构建和显性关键节点识别提供基础数据。

当前负责人主要完成的是变电站社团划分。知识图谱构建和关键节点识别属于后续下游工作。

## 文件清单

| 文件 | 作用 |
|---|---|
| `nodes.csv` | 节点实体表。包含电厂、变电站、拓扑点等节点的基础属性，如节点 ID、类型、名称、坐标、电压、行政区等。知识图谱中可作为实体来源。 |
| `analysis_edges.csv` | 分析用关系边表。包含节点之间的可信连接关系，如电厂接入变电站、变电站之间连接、线路连接等。建议用于网络分析、知识图谱关系抽取和关键节点识别。 |
| `station_communities_fused_balanced_r01.csv` | 当前推荐的变电站社团划分结果。每个变电站带有 `community_id`，表示其所属社团。该文件是本次社团划分的核心交付文件。 |
| `importance_v31_enhanced.csv` | 基于当前拓扑和社团结果生成的关键节点参考评分。包含拓扑核心性、跨社团联络性、高压枢纽性、电源接入性、介数中心性等显性分项分数。该文件可供下游参考，不是社团划分本身的评价结果。 |
| `plant_line_evidence.csv` | 电厂接入线路证据表。用于解释电厂和变电站之间的接入关系是否有真实线路证据支持。 |
| `quality_report.json` | 当前拓扑图质量报告。包含节点数、边数、连通分量、未接入电厂、弱证据边等整体质量指标。 |
| `v31_multi_distribution_topology_nodes.geojson` | 拓扑节点 GeoJSON 图层，可直接放入 QGIS 查看节点空间位置和属性。 |
| `v31_multi_distribution_topology_edges.geojson` | 拓扑边 GeoJSON 图层，可直接放入 QGIS 查看拓扑边空间位置和属性。 |
| `station_communities_fused_balanced_r01.geojson` | 带地理坐标的变电站社团划分结果，可直接放入 QGIS 查看社团空间分布。 |

## 推荐使用方式

### 1. 复现或使用社团划分结果

主要使用：

- `station_communities_fused_balanced_r01.csv`
- `station_communities_fused_balanced_r01.geojson`

其中 `station_communities_fused_balanced_r01.csv` 是程序分析用表格，`station_communities_fused_balanced_r01.geojson` 是 QGIS 可视化图层。

### 2. 构建知识图谱

建议使用：

- `nodes.csv` 作为实体表
- `analysis_edges.csv` 作为关系表
- `station_communities_fused_balanced_r01.csv` 给变电站补充社团属性
- `plant_line_evidence.csv` 给电厂接入关系补充线路证据

可构建的实体包括：

- 电厂
- 变电站
- 拓扑节点
- 社团
- 行政区域
- 电压等级

可构建的关系包括：

- 节点连接节点
- 电厂接入变电站
- 变电站属于社团
- 节点位于行政区域
- 节点具有电压等级
- 电厂接入关系由线路证据支持

### 3. 显性关键节点识别

建议使用：

- `nodes.csv`
- `analysis_edges.csv`
- `station_communities_fused_balanced_r01.csv`
- `importance_v31_enhanced.csv`
- `plant_line_evidence.csv`

其中 `importance_v31_enhanced.csv` 是一个参考评分结果，包含以下显性关键性维度：

- `topology_core_score`：拓扑核心性
- `boundary_gateway_score`：跨社团联络性
- `voltage_hub_score`：高压枢纽性
- `source_access_score`：电源接入性
- `betweenness_score`：通道/桥梁作用

后续人员可以直接使用该文件作为初始关键节点排序，也可以基于这些分项指标重新设计权重。

## 社团划分与关键节点识别的关系

社团划分不是关键节点识别的最终结果，而是关键节点识别的结构基础。

社团划分回答：

> 全国变电站网络可以被划分成哪些电网功能区域？

关键节点识别回答：

> 在全国电网中，哪些变电站最关键，为什么关键？

有了社团结果后，后续关键节点识别可以进一步区分：

- 社团内部核心站
- 跨社团边界联络站
- 高压枢纽站
- 电源接入关键站
- 通道/桥梁节点

因此，`community_id` 是后续显性关键节点识别的重要解释字段。

## 注意事项

1. `analysis_edges.csv` 是推荐用于分析的边表，比完整边表更适合网络分析。
2. GeoJSON 文件主要用于 QGIS 查看和空间检查，不一定适合作为程序分析的首选输入。
3. `importance_v31_enhanced.csv` 是基于当前社团结果生成的下游参考结果，不应被当作社团划分方法本身的评价指标。
4. 如果只关注社团划分，最核心文件是 `station_communities_fused_balanced_r01.csv`。
5. 如果要做知识图谱和关键节点识别，建议至少使用 `nodes.csv`、`analysis_edges.csv`、`station_communities_fused_balanced_r01.csv` 和 `importance_v31_enhanced.csv`。

