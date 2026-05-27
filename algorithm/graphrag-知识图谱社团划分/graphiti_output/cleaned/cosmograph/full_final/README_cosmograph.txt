Cosmograph 导入说明
====================

目录: E:\RAG\new_ex\graphiti_output\cleaned\cosmograph\full_final
层级: final
范围: 完整聚类图

文件:
  links.csv   — 边（source, target, weight）
  points.csv  — 点（id, color, degree, community_id, …）
  cosmograph_config.json — Data Kit 列映射

Cosmograph (https://cosmograph.app):
  1. 新建 Graph → 导入 links.csv
  2. 导入 points.csv，以 id 关联
  3. 颜色=color，大小=degree，标签=label

final（partition level 2，最细全图划分；全图约 521 个社区；累积层级共 3 层，0=最粗 … 2=最细）

节点 2146，边 2014，社区 521。
