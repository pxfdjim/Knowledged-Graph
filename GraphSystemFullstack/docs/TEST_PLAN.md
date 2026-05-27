# 测试计划与边界情况

## 构建测试

后端：

```bash
cd backend
mvn -DskipTests compile
```

前端：

```bash
cd frontend
npm run build
```

## 接口冒烟测试

```bash
bash scripts/smoke-test.sh
```

覆盖接口：

- `/api/graph/overview`
- `/api/powertopology/overview`
- `/api/powertopology/geo`
- `/api/powertopology/viewport`
- `/api/powertopology/importance`
- `/api/explicit-node-identification/datasets`
- `/api/qa/examples`
- `/api/task/list`
- 前端首页 `http://localhost:5177`

## 需要重点关注的边界情况

1. 数据为空

   Neo4j 中没有对应数据集时，页面不能白屏，接口应返回空数组或带错误说明的 JSON。

2. 图谱边引用不存在节点

   前端 Cytoscape/ECharts 渲染前必须过滤无效边，避免因为 source/target 缺失导致白屏。

3. 地图经纬度缺失或非法

   电网 GIS 地图只渲染合法经纬度节点，非法坐标不进入地图 series。

4. 大规模节点加载

   电网 GIS 拓扑默认限制返回数量，避免一次性渲染几万节点导致浏览器卡死。

5. 社团发现大社区

   大社区页面需要限制子图规模、按关系数或重要性排序，并使用缓存降低重复查询成本。

6. 智能问答空答案

   样例列表不展示空答案；右侧只展示当前问题对应的答案和推理链。

7. 导入任务异常退出

   `/api/task/list` 应显示 `FAILED`，后台日志文件保留导入错误，便于定位。

8. 重复导入

   Neo4j 节点使用 `MERGE`，同一数据集同一 ID 不应重复创建节点。

9. 非法参数

   `limit=0`、未知 `sort_by`、未知数据集名称等请求不能导致后端崩溃。

10. 服务未启动

   前端应能给出加载失败状态；测试时先确认 `8082`、`5177`、`7475`、`7688` 端口。

## 手工验收点

- 数据总览：三个数据集切换正常，图谱不白屏。
- 智能问答：样例下拉列表高度合理，推理链展示在右侧。
- 关键节点识别：排序、颜色、标签清晰，无系统 ID、奖杯和多余 `#`。
- 社团发现：电力、希拉里、爱泼斯坦都能进入页面；无数据时有明确提示。
- 电网 GIS 拓扑：国家地图、节点、线路、电压图例、省份排行和 tooltip 都能正常渲染。
- 电网 WebGL 全量图：全量模式能加载约 7.9 万节点、8.4 万边；抽样模式能快速展示重点节点；线路优先按 `geometry` 绘制。
