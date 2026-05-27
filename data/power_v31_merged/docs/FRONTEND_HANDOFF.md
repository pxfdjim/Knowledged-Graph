# Frontend Handoff Notes for Delivery v1.4

本文档用于告诉前端当前交付版可以做什么展示、应该从哪里取数，以及“排名 + 原因溯源”应该如何设计。

## 1. 展示核心

当前最适合前端展示的核心不是复杂建模流程，而是两件事：

1. 排名
2. 原因溯源

也就是说，前端不需要把重点放在“模型很复杂”，而应放在：

- 哪些节点排在前面
- 它为什么排在前面
- 它是被哪类证据和哪种角色定义为重要

## 2. 当前最推荐展示的对象

### A. 变电站/换流站主榜

数据文件：

- `outputs/substations/keynode_rerank_llm_v31.csv`

适合展示：

- Top N 排名列表
- 全国核心站或区域核心站标记
- 社团归属
- 结构分 vs 外部分
- 关键角色标签
- 解释性摘要

### B. 发电站榜

数据文件：

- `outputs/power_plants/power_plants_llm_rerank_v31.csv`

这是当前最适合做“解释型榜单”展示的一部分。

适合展示：

- Top 50 发电站榜单
- 节点类型标签
- 结构底分
- 外部分/候选复核分
- 为什么被判成外送电源、国家级基荷电源、负荷中心保供电源

### C. 开关站

当前不建议作为正式榜单展示。

如果需要保留一个页面，建议只展示说明：

- 样本量不足
- 当前输入中仅有 34 个开关站节点
- 暂不支持正式排名

参考说明文件：

- `input_external/switching_station_data_insufficiency_notice.md`

## 3. 最重要的数据调用位置

### 3.1 发电站榜调用

主表：

- `outputs/power_plants/power_plants_llm_rerank_v31.csv`

补充候选表：

- `outputs/power_plants/power_plants_external_evidence_candidate_unique_v31.csv`

补充外部证据表：

- `input_external/power_plant_external_node_evidence_v31.csv`

### 3.2 变电站/换流站榜调用

主表：

- `outputs/substations/keynode_rerank_llm_v31.csv`

补充全国核心站：

- `outputs/substations/keynode_rerank_llm_v31_national.csv`

补充区域核心站：

- `outputs/substations/regional_core_stations_by_community_v31.csv`

补充外部证据：

- `input_external/substation_external_node_evidence_v31.csv`

### 3.3 如果前端只想接一个总入口

建议优先接：

- 发电站页：`outputs/power_plants/power_plants_llm_rerank_v31.csv`
- 变电站页：`outputs/substations/keynode_rerank_llm_v31.csv`

## 4. 前端推荐展示结构

### 4.1 榜单页

一行一个节点，建议展示字段：

- `rank`
- `name`
- `blended_score`
- `key_node_type`
- `decision_basis`
- `llm_rationale`

### 4.2 详情抽屉/详情页

点击一个节点后，建议展示四组信息：

#### 第一组：基础信息

- 节点名称
- 节点类型
- 省市
- 所属社团

#### 第二组：排序结果

- 最终分数 `blended_score`
- 结构底分 `base_final_importance_score`
- 外部分/候选复核分 `llm_score`
- 外部证据分 `web_evidence_score`

#### 第三组：原因溯源

最重要：

- `key_node_type`
- `decision_basis`
- `llm_rationale`

这是解释“为什么它重要”的主区域。

#### 第四组：证据支撑

建议从外部证据表中关联展示：

- `official_role`
- `cross_region_role`
- `project_significance`
- `generation_evacuator_role`
- `web_summary`

这部分可以直接作为“证据文字解释区”。

## 5. 为什么它重要：前端应如何解释

前端最重要的不是把所有数值平铺，而是把“原因标签”讲清楚。

### 5.1 第一解释字段：`key_node_type`

这是当前最关键的解释入口。

发电站常见标签：

- `uhv_sending_generation`
  含义：特高压或跨区外送骨干电源
- `national_baseload_generation`
  含义：国家级基荷或战略型大型电源
- `load_center_security_supply`
  含义：重点负荷中心保供电源
- `peaking_or_flexibility_support`
  含义：调峰/灵活性支撑电源

前端建议：

- 把 `key_node_type` 显示成更友好的中文标签
- 并给每个标签附一句解释

### 5.2 第二解释字段：`decision_basis`

它表示“这次排序主要是按什么机制形成的”。

当前常见值：

- `proxy_candidate_rerank`
  含义：在既定候选集里经过代理复核后的结果
- `engineering_attribute_dominant`
  含义：主要由工程属性显式分主导
- `insufficient_external_evidence`
  含义：外部证据不足，不建议解释成高置信重要节点

### 5.3 第三解释字段：`llm_rationale`

虽然字段名里有 `llm`，但在当前交付版里它更像“简短解释摘要”。

建议前端直接原样展示。

它通常已经同时包含：

- 为什么重要
- 重要在哪一类属性上
- 是否有加分或惩罚理由

例如：

- 外送通道属性突出
- 国家级基荷/战略电源属性突出
- 按核心保供电源处理
- `[uhv_outbound_bonus]`
- `[national_baseload_bonus]`

这类内容非常适合直接变成“解释理由气泡”。

## 6. 可做的可视化

### 推荐

- Top 10 / Top 20 排名卡片
- Top 50 表格
- 结构分 vs 外部分双条图
- 节点类型标签分布
- 省份分布

### 可选

- 社团视角聚合
- 区域核心站卡片
- 发电站类别统计图

### 暂不推荐

- 开关站正式全国榜单
- 过度强调分数小数点精度
- 把“模型调用过程”做成复杂流程图作为主界面

## 7. 前端实现建议

如果只是快速接数据：

1. 先读 CSV
2. 转成数组对象
3. 用 `rank` 排序
4. 详情页再按 `node_id` 去外部证据表里匹配

最简单的关联键就是：

- `node_id`

## 8. 交付结论

当前前端最值得做的页面是：

1. 变电站/换流站主榜页
2. 发电站榜页
3. 节点详情解释页

它们的核心都应围绕：

- 排名
- 角色标签
- 原因溯源

而不是围绕“模型怎么调用”。
