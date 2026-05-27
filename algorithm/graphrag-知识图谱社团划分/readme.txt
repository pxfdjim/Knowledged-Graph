1.数据清洗：邮箱统一小写，关系类型统一大写，通过别名表映射统一实体名，同时清洗空值，重复记录，孤立节点，并统一时间格式。

2.社区划分：这里更改了一下，让划分的社区只基于语义实体
节点筛选：
Person / Org / Topic / Event / Location -->参与Leiden
Email / Thread / Time / Task / Other --> 不参与Leiden
边筛选：
关系类型在语义白名单里的（如ABOUT），两端都是Person / Org / Topic / Event / Location 这五类语义实体
同一对端点之间多条关系，按照权重累加，当前关系类型权重按照语义亲密度赋值（高：3.0，中：2.0，低：1.5）
社区划分：
递归拆分社区，该数据可以划分level 0（357个社区），level 1（493），final（506）
生成文件为 community_assignments_level0/1/final.csv共3个csv文件，同时可视化文件里也有points.csv, links.csv, cosmograph_config.json

3.可视化：
links.csv为边，points.csv为点，上传Cosmograph即可可视化