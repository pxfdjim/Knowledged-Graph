# 电网 v31 合并数据包

本目录合并了以下两个来源：

- `/home/pengxf/jim/project/PowerTopology_Community_for_KG_KeyNode_v31`
- `/home/pengxf/jim/project/delivery_v1.4`

基础拓扑数据沿用 v31 原始结果，`nodes.csv`、`analysis_edges.csv`、`plant_line_evidence.csv` 和变电站社团分配与旧目录保持一致。`delivery_v1.4` 新增的显式评分、检索特征、外部证据、模型脚本和输出榜单已经合并进来。

## 目录说明

- `input_internal/`：系统导入用核心输入，包括节点、边、社团、显式评分、检索特征和质量报告。
- `input_external/`：外部证据与数据不足说明。
- `outputs/`：变电站、发电站、开关站的结构榜和重排榜。
- `models/`：交付版复现实验脚本。
- `docs/`：交付版方法和前端交接说明。
- `geodata/`：旧 v31 包中的 GeoJSON 空间图层。
- `source_readmes/`：源目录 README 备份。

## 系统导入优先级

`backend/python_importer.py` 默认优先读取本目录：

- `input_internal/nodes.csv`
- `input_internal/analysis_edges.csv`
- `input_internal/importance_v31_enhanced_explicit.csv`
- `input_internal/community_station_assignments_v31.csv`
- `outputs/substations/keynode_rerank_llm_v31_national.csv`
- `outputs/power_plants/power_plants_llm_rerank_v31.csv`
- `outputs/switching_stations/switching_stations_llm_rerank_v31.csv`

如果后续重新导入数据，优先替换本目录中的对应文件。
