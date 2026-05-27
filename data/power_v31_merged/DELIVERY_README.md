# PowerTopology v31 Delivery v1.4

本目录是当前项目的**收缩交付版**，用于对外提交、复现实验结果和解释当前关键节点识别方法。

该交付包覆盖三条主线：

1. 变电站/换流站主榜
2. 发电站候选集重排榜
3. 开关站数据不足说明

当前版本对应主仓库标签：

- `v1.4`

## 目录结构

### `input_internal/`

内部结构输入与中间结构特征。

- `nodes.csv`
- `analysis_edges.csv`
- `plant_line_evidence.csv`
- `community_station_assignments_v31.csv`
- `community_summary_v31.csv`
- `importance_v31_enhanced_explicit.csv`
- `node_retrieval_features_v31.csv`
- `top94_ground_truth_substations.csv`

### `input_external/`

外部证据输入与说明文档。

- `power_plant_external_node_evidence_v31.csv`
- `substation_external_node_evidence_v31.csv`
- `cec_2025_2026_power_supply_demand_report.txt`
- `evidence_candidate_selection_rules.md`
- `switching_station_data_insufficiency_notice.md`

这里把输入拆成“内”和“外”的目的很明确：

- `input_internal/` 负责图结构、社团、候选、显式结构评分
- `input_external/` 负责网页证据、工程事实、宏观报告与输入约束

### `models/`

当前交付包真正用于复现的方法脚本。

- `common_utils.py`
- `llm_keynode_pipeline.py`
- `build_explicit_importance_score.py`
- `build_local_retrieval_features.py`
- `generate_community_summary.py`
- `build_pyramid_station_rankings.py`
- `build_pyramid_candidate_lists.py`
- `build_pyramid_power_plant_llm_rerank.py`
- `llm_config.example.json`

### `outputs/`

最终输出结果，按站点类型拆开。

#### `outputs/substations/`

- `keynode_rerank_llm_v31.csv`
- `keynode_rerank_llm_v31_national.csv`
- `regional_core_stations_by_community_v31.csv`
- `regional_core_stations_by_community_v31.md`
- `substations_structure_ranking_v31.csv`
- `substations_llm_rerank_no_external_v31.csv`

#### `outputs/power_plants/`

- `power_plants_structure_ranking_v31.csv`
- `power_plants_llm_rerank_v31.csv`
- `power_plants_external_evidence_candidate_unique_v31.csv`

#### `outputs/switching_stations/`

- `switching_stations_llm_rerank_v31.csv`

注意：

- 开关站结果仅作为试验性整理结果保留
- 当前正式结论是：开关站输入样本不足，不建议继续把它当正式榜单使用

### `docs/`

方法文档与补充说明。

- `METHOD.md`

## 当前推荐调用方式

### 1. 复现变电站/换流站主榜

如果要复现原主榜流程，使用：

```bash
python models/generate_community_summary.py
python models/build_local_retrieval_features.py
python models/build_explicit_importance_score.py
python models/llm_keynode_pipeline.py --config models/llm_config.example.json
```

### 2. 复现发电站结构榜

```bash
python models/build_pyramid_station_rankings.py
```

### 3. 复现发电站候选集

```bash
python models/build_pyramid_candidate_lists.py
```

### 4. 复现发电站正式重排榜

当前发电站正式榜单不是对全量节点做自由打分，而是：

- 先用既定候选集限定重排范围
- 再对“有外部证据”的候选做代理复核打分
- 无证据节点直接降权，不参与前 50 竞争

推荐运行方式：

```bash
python models/build_pyramid_power_plant_llm_rerank.py --config models/llm_config.example.json
```

如果后续仍想让 LLM 做很小幅度的分值校正，可以额外开启：

```bash
python models/build_pyramid_power_plant_llm_rerank.py \
  --config models/llm_config.example.json \
  --enable-llm-calibration
```

但 `v1.4` 当前交付结果默认采用的是**不依赖在线 LLM 校正**的稳定版本。

## 输出文件含义

### 变电站/换流站主榜输出

#### `keynode_rerank_llm_v31.csv`

主榜，节点级重排序结果。

关键字段包括：

- `base_final_importance_score`
- `llm_score`
- `blended_score`
- `decision_basis`
- `web_evidence_score`
- `key_node_type`
- `llm_rationale`

#### `keynode_rerank_llm_v31_national.csv`

在主榜基础上叠加全国核心站标记与修正结果。

#### `regional_core_stations_by_community_v31.*`

区域核心站输出，用于按社团查看区域代表节点。

### 发电站输出

#### `power_plants_structure_ranking_v31.csv`

发电站结构层排序，不含外部证据重排。

#### `power_plants_external_evidence_candidate_unique_v31.csv`

发电站外部证据候选集。当前正式发电站榜单只在这批候选内重排。

#### `power_plants_llm_rerank_v31.csv`

当前发电站正式榜单。

这份榜单最重要的解释字段有：

- `key_node_type`
- `decision_basis`
- `llm_rationale`

尤其需要强调：

- `key_node_type` 是“为什么系统觉得它重要”的核心解释标签
- 它不是附属字段，而是当前解释性输出里最重要的原因标签

例如：

- `uhv_sending_generation`
  表示系统判断它是特高压或跨区外送骨干电源
- `national_baseload_generation`
  表示系统判断它是国家级基荷或战略型大型电源
- `load_center_security_supply`
  表示系统判断它承担重点负荷中心保供职责
- `peaking_or_flexibility_support`
  表示系统判断它更偏调峰、调节或灵活性支撑角色

因此，如果需要解释“AI 为什么认为这个节点重要”，最先应该看：

1. `key_node_type`
2. `llm_rationale`
3. `web_evidence_score`
4. `structure_support_score`

### 开关站输出

#### `switching_stations_llm_rerank_v31.csv`

保留当前试验性结果，但不建议作为正式榜单使用。

原因见：

- `input_external/switching_station_data_insufficiency_notice.md`

## 建议阅读顺序

如果要快速理解当前版本，建议按以下顺序阅读：

1. 本文件 `README.md`
2. `docs/METHOD.md`
3. `outputs/power_plants/power_plants_llm_rerank_v31.csv`
4. `outputs/substations/keynode_rerank_llm_v31.csv`

## 当前结论摘要

- 变电站/换流站主榜：保留为主线成果
- 发电站榜：已形成可复现、可解释的候选集重排版本
- 开关站榜：当前暂停，优先补输入数据
