# Method Notes for Delivery v1.4

本文档说明当前交付版的关键节点识别方法、参数设置、数学表达、权重设计理由，以及输出中的解释字段如何理解。

## 1. 总体思路

当前项目不是单一榜单，而是三条线并行：

1. 变电站/换流站主榜
2. 发电站候选集重排榜
3. 开关站输入数据不足说明

其中：

- 变电站/换流站主榜仍然沿用原主流程
- 发电站榜是 `v1.4` 的核心新增方法
- 开关站当前不作为正式方法交付对象

## 2. 变电站/换流站主榜方法

### 2.1 结构基线

变电站主榜先通过显式结构评分获得基线：

```text
explicit_final_importance_score =
  0.35 * topology_core_score
+ 0.25 * connectivity_pca_score
+ 0.20 * voltage_hub_score
+ 0.20 * source_access_score
```

其中：

- `topology_core_score`：拓扑核心性
- `connectivity_pca_score`：连通性相关指标压缩后的综合分
- `voltage_hub_score`：高压层级枢纽性
- `source_access_score`：电源接入性

### 2.2 外部证据分层

原主榜外部分采用：

```text
external_evidence_score =
  0.25 * evidence_authority_score
+ 0.25 * evidence_scope_score
+ 0.25 * evidence_role_score
+ 0.15 * evidence_specificity_score
+ 0.10 * evidence_recency_score
```

五个分项的设计目标分别是：

- `authority`：控制来源权威性
- `scope`：控制影响范围，全国级/跨区级/区域级
- `role`：控制节点角色强度，尤其是换流站、特高压、受端/送端
- `specificity`：控制证据是否明确指向该站
- `recency`：控制时效性

### 2.3 为什么主榜这样做

变电站/换流站的工程角色通常可以直接从公开证据中较稳定提取：

- 是否为换流站
- 是否为特高压交流/直流节点
- 是否为受端/送端
- 是否为跨区通道枢纽

所以该榜单允许外部证据对结构分形成较强修正。

## 3. 发电站榜方法

### 3.1 为什么不能直接复制主榜

发电站与变电站不同：

- 公开网页文本丰富度对“重要性”有更强偏差
- 公司名和电厂名往往混杂
- 装机容量、外送属性、保供属性、调峰属性比文本叙述更关键

因此，发电站榜在 `v1.4` 中改成：

- 不对全量发电站自由打分
- 只在既定候选集内重排
- 只对有外部证据的候选做代理复核
- 无外部证据节点直接降权，不参与前 50 竞争

### 3.2 候选集约束

发电站正式榜单不是基于全量节点做开放式排序，而是只在：

- `power_plants_external_evidence_candidate_unique_v31.csv`

这批候选中做二次重排。

这是为了控制两个问题：

1. 全量节点自由排序会引入噪声
2. 真正需要的是“在候选集里找更可信的前 50”，不是给 1 万节点做全国绝对精排

### 3.3 发电站结构分与外部分

当前发电站最终分数为：

```text
power_plant_final_score =
  0.15 * structure_score
+ 0.85 * candidate_review_score
```

其中：

- `structure_score = pyramid_final_importance_score`
- `candidate_review_score` 是候选集内、基于外部证据和代理复核规则形成的分数

### 3.4 发电站工程外部分

发电站的外部分先由显式工程分构成：

```text
engineering_role_score =
  0.30 * capacity_score
+ 0.20 * flexibility_score
+ 0.20 * outbound_channel_score
+ 0.20 * load_security_score
+ 0.10 * strategic_status_score
```

再与证据质量分融合：

```text
engineering_external_score =
  0.80 * engineering_role_score
+ 0.20 * evidence_quality_score
```

最后在候选集内形成代理复核分：

```text
candidate_review_score =
  engineering_external_score
+ rule_based_adjustment
```

其中 `rule_based_adjustment` 为小幅加减分，不做大幅重写。

### 3.5 各维度含义

#### `capacity_score`

表示装机容量与大机组规模。

设计理由：

- 大容量机组对全国或区域电力平衡的重要性更高
- 国家级核电/巨型水电通常应天然处于高区间

#### `flexibility_score`

表示调峰、调频、抽蓄、储能、燃机等灵活性支撑能力。

设计理由：

- 发电站不只有“大发电量”价值
- 还承担扰动响应、调峰调频和系统弹性支持

#### `outbound_channel_score`

表示是否属于特高压外送、跨区外送、西电东送、疆电东送等骨干外送电源。

设计理由：

- 这类电源在国家层面更接近“战略骨干”
- 应明显区别于一般区域机组

#### `load_security_score`

表示是否承担重要负荷中心、重点区域、沿海受端或高负荷省份保供职责。

设计理由：

- 有些机组不以外送见长，但承担负荷中心保供任务
- 这类重要性不能被简单看成普通本地电源

#### `strategic_status_score`

表示是否属于国家级、世界级、示范工程或大型战略能源基地。

设计理由：

- 工程战略地位本身就是重要性的一部分
- 例如三峡、白鹤滩、溪洛渡等应被拉开层级

#### `evidence_quality_score`

表示证据本身是否可信、明确、较新。

设计理由：

- 不让单一来源、模糊来源或旧信息直接主导排序

### 3.6 代理复核规则

在工程外部分的基础上，当前交付版增加一层“代理复核规则”，相当于把 AI 的角色收缩为一个可复现的规则复核者。

当前典型规则包括：

- `national_baseload_bonus`
- `uhv_outbound_bonus`
- `load_security_bonus`
- `flexibility_support_bonus`
- `captive_plant_penalty`
- `small_local_plant_penalty`

规则背后的原因是：

- 国家级基荷电源应比一般大型机组更高
- 特高压外送骨干电源应比普通区域火电更高
- 重点保供机组应适度上调
- 抽蓄/调峰型大机组应适度上调
- 自备电厂如果缺少全国级/跨区属性，应被压低
- 小型地方性垃圾焚烧/余热机组不应冲到前排

### 3.7 为什么用“代理复核”而不是在线 LLM 主判

原因很直接：

1. 在线 LLM 串行调用太慢
2. 候选集重排只需要浅层判断，不需要大模型做全国级自由推理
3. 交付时更强调可复现和稳定，而不是每次在线调用都可能波动

所以 `v1.4` 当前的正式结果是：

- 候选集限定
- 工程外部分显式化
- AI/代理角色收缩为规则复核

## 4. 参数设置

### 4.1 变电站/换流站主榜

- 结构分：`15%`
- 外部分：`85%`

### 4.2 发电站榜

- 结构分：`15%`
- 候选复核分：`85%`

内部参数：

- `capacity_score`：`30%`
- `flexibility_score`：`20%`
- `outbound_channel_score`：`20%`
- `load_security_score`：`20%`
- `strategic_status_score`：`10%`

外部质量融合：

- 工程角色分：`80%`
- 证据质量分：`20%`

## 5. 输出解释字段

### 5.1 为什么它重要

如果要回答“AI 为什么认为它重要”，最重要的字段不是总分，而是：

1. `key_node_type`
2. `llm_rationale`
3. `decision_basis`

当前可解释逻辑如下：

#### `key_node_type`

这是最核心的解释标签。

例如：

- `uhv_sending_generation`
  说明它被识别为特高压/跨区外送骨干电源
- `national_baseload_generation`
  说明它被识别为国家级基荷或战略性大型电源
- `load_center_security_supply`
  说明它承担重点负荷中心保供角色
- `peaking_or_flexibility_support`
  说明它主要承担调峰或系统灵活性支撑

#### `llm_rationale`

这个字段记录了当前系统给出的简要解释。

在 `v1.4` 发电站交付版里，它更准确地说不是“自由生成的 LLM 理由”，而是：

- 工程属性解释
- 再加代理复核原因标签

例如：

- `外送通道属性突出，装机约2520MW，按特高压外送电源上调。 [uhv_outbound_bonus]`

这个解释可以被直接拆成：

1. 工程事实：外送通道属性 + 装机容量
2. 复核动作：为何上调

#### `decision_basis`

这个字段记录当前分数形成机制。

例如：

- `proxy_candidate_rerank`
  表示该节点在既定候选集内，且经过代理复核规则重排
- `engineering_attribute_dominant`
  表示该节点主要按工程属性显式分排序
- `insufficient_external_evidence`
  表示该节点缺少足够外部证据，不参与前排候选竞争

## 6. 当前局限

### 6.1 发电站榜

当前仍然存在以下局限：

- 工程属性还主要依赖显式规则和文本抽取后的结构化字段
- 还没有接入真实潮流介数、机组爬坡率、调频性能、全社会负荷保供清单等更强数据

### 6.2 开关站榜

当前输入中仅有 `34` 个 `switching_station` 节点。

因此：

- 当前不建议把开关站榜单作为正式交付结果解释
- 应优先补足输入数据

## 7. 为什么当前版本合理

`v1.4` 的核心不是“做出唯一正确的榜单”，而是把原本不稳定、难复现的自由打分链路，收缩成：

- 有候选边界
- 有显式公式
- 有可解释标签
- 有规则原因
- 有输入约束说明

这使得当前交付版更适合：

- 汇报
- 复现
- 后续人工复核
- 下一轮继续迭代
