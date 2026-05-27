Cosmograph 导入说明
====================

目录: E:\RAG\new_ex\graphiti_output\cleaned\cosmograph\full_level1
层级: Level 1
范围: 完整聚类图

文件:
  links.csv   — 边（source, target, weight）
  points.csv  — 点（id, color, degree, community_id, …）
  cosmograph_config.json — Data Kit 列映射

Cosmograph (https://cosmograph.app):
  1. 新建 Graph → 导入 links.csv
  2. 导入 points.csv，以 id 关联
  3. 颜色=color，大小=degree，标签=label

层级 Level 1；全图该层 493 个社区、2146 个节点；层次共 3 个数值层（0–2）

节点 2146，边 2014，社区 493。
