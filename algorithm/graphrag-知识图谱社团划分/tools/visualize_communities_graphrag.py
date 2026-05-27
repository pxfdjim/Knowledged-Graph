#!/usr/bin/env python3
"""
使用 Microsoft GraphRAG 内置的层次 Leiden（graspologic_native）对清洗后的 relations 做社区划分，
并导出 Cosmograph 可导入的 points.csv + links.csv + cosmograph_config.json。

核心 API：graphrag.graphs.hierarchical_leiden.hierarchical_leiden

用法:
  python tools/visualize_communities_graphrag.py
  python tools/visualize_communities_graphrag.py --level 0
  python tools/visualize_communities_graphrag.py --level 1
  python tools/visualize_communities_graphrag.py --top-n 500   # 可选：仅导出高度子图
  # 省略 --level 时使用 final（最细累积 partition）

在 Cosmograph 桌面应用中：导入 links.csv，再导入 points.csv（或以 config 中的列映射为准）。
"""

from __future__ import annotations

import argparse
import colorsys
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import networkx as nx
import pandas as pd

from graphrag.graphs.hierarchical_leiden import hierarchical_leiden

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

# 参与 Leiden 的节点类型（两端均须为语义实体）
SEMANTIC_NODE_TYPES = frozenset(
    {"Person", "Organization", "Topic", "Event", "Location", "Task"}
)
STRUCTURAL_NODE_TYPES = frozenset({"Email", "Thread", "Time"})


def read_csv_dicts(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        r = csv.DictReader(f)
        fields = list(r.fieldnames or [])
        rows = [{str(k).lstrip("\ufeff"): (v or "") for k, v in row.items()} for row in r]
    return fields, rows


def load_name_set(cleaned_dir: Path, filename: str, column: str) -> set[str]:
    path = cleaned_dir / filename
    if not path.is_file():
        return set()
    fields, rows = read_csv_dicts(path)
    if column not in fields:
        return set()
    return {str(row.get(column, "")).strip() for row in rows if str(row.get(column, "")).strip()}


def classify_node(node: str, sets: dict[str, set[str]]) -> str:
    n = node.strip()
    if not n:
        return "Other"
    if n in sets["email"]:
        return "Email"
    if n in sets["person"]:
        return "Person"
    if n in sets["organization"]:
        return "Organization"
    if n in sets["topic"]:
        return "Topic"
    if n in sets["event"]:
        return "Event"
    if n in sets["location"]:
        return "Location"
    if n in sets["task"]:
        return "Task"
    if n in sets["thread"]:
        return "Thread"
    if n in sets["time"]:
        return "Time"
    if EMAIL_RE.search(n):
        return "Email"
    if "_email_" in n or (n.startswith("HOUSE_OVERSIGHT_") and "email" in n.lower()):
        return "Email"
    return "Other"


def load_entity_type_sets(cleaned_dir: Path) -> dict[str, set[str]]:
    return {
        "person": load_name_set(cleaned_dir, "entities_person.csv", "Name"),
        "organization": load_name_set(cleaned_dir, "entities_organization.csv", "Name"),
        "email": load_name_set(cleaned_dir, "entities_email.csv", "Email_ID"),
        "topic": load_name_set(cleaned_dir, "entities_topic.csv", "Name"),
        "event": load_name_set(cleaned_dir, "entities_event.csv", "Name"),
        "location": load_name_set(cleaned_dir, "entities_location.csv", "Name"),
        "task": load_name_set(cleaned_dir, "entities_task.csv", "Name"),
        "thread": load_name_set(cleaned_dir, "entities_thread.csv", "Thread_ID"),
        "time": load_name_set(cleaned_dir, "entities_time.csv", "Name"),
    }


def community_color(cid: int) -> str:
    if cid < 0:
        return "#94a3b8"
    h = (cid * 0.618033988749895) % 1.0
    r, g, b = colorsys.hsv_to_rgb(h, 0.55, 0.92)
    return f"#{int(r * 255):02x}{int(g * 255):02x}{int(b * 255):02x}"


def short_label(s: str, max_len: int = 36) -> str:
    s = s.strip()
    if len(s) <= max_len:
        return s
    return s[: max_len - 1] + "…"


# 白名单：仅这些关系类型进入社区划分图；未列出类型一律丢弃（不用默认权重）
RELATION_WEIGHTS: dict[str, float] = {
    "AFFILIATED_WITH": 3.0,
    "ABOUT": 3.0,
    "INVOLVE_IN": 3.0,
    "INITIATE_EVENT": 3.0,
    "MENTION_PERSON": 2.0,
    "MENTION_EVENT": 2.0,
    "DO": 2.0,
    "ASSIGN": 2.0,
    "LOCATED_IN": 1.5,
    "PART_OF": 1.5,
}


def build_edges_dataframe(
    rel_path: Path,
    entity_sets: dict[str, set[str]],
) -> tuple[pd.DataFrame, dict[str, int]]:
    """
    从 relations.csv 构建用于 Leiden 的无向加权边表。

    - 不修改 CSV、不删节点记录；仅决定哪些边进入聚类图。
    - 丢弃：未知 Relation、任一端为 Email/Thread/Time、非「语义↔语义」的端点对。
    - 邮件/线程/时间类结构边（SEND、OCCURS_AT 等）因端点类型过滤而不进入图。
    """
    _, rows = read_csv_dicts(rel_path)
    w: dict[tuple[str, str], float] = defaultdict(float)
    stats: dict[str, int] = defaultdict(int)
    stats["rows_total"] = len(rows)

    for row in rows:
        a = str(row.get("Head", "")).strip()
        b = str(row.get("Tail", "")).strip()
        rel = str(row.get("Relation", "")).strip().upper()
        if not a or not b:
            stats["skipped_empty"] += 1
            continue
        if a == b:
            stats["skipped_self_loop"] += 1
            continue

        weight = RELATION_WEIGHTS.get(rel)
        if weight is None:
            stats["skipped_unknown_relation"] += 1
            continue

        ta = classify_node(a, entity_sets)
        tb = classify_node(b, entity_sets)
        if ta in STRUCTURAL_NODE_TYPES or tb in STRUCTURAL_NODE_TYPES:
            stats["skipped_structural_endpoint"] += 1
            continue
        if ta not in SEMANTIC_NODE_TYPES or tb not in SEMANTIC_NODE_TYPES:
            stats["skipped_non_semantic_endpoint"] += 1
            continue

        lo, hi = (a, b) if a <= b else (b, a)
        w[(lo, hi)] += weight
        stats["rows_used"] += 1

    if not w:
        return pd.DataFrame(columns=["source", "target", "weight"]), dict(stats)

    src, tgt, wt = zip(*[(lo, hi, c) for (lo, hi), c in w.items()])
    stats["undirected_pairs"] = len(w)
    return pd.DataFrame({"source": src, "target": tgt, "weight": wt}), dict(stats)


def build_hierarchy_from_hcs(
    hcs: list,
) -> tuple[dict[int, dict[str, int]], dict[str, int], dict[str, int], list[int]]:
    """
    从 hierarchical_leiden 的 HierarchicalCluster 列表构建「全图完整 partition」。

    entry.level 表示递归拆分深度（局部新生成），不是可直接筛选的全图层级。
    对每个节点收集全部记录并按 level 升序；partition level k 取最后一个满足
    entry.level <= k 的 cluster，即该节点在深度 k 时的累积归属。

    返回:
      level_maps[k] — 全图在第 k 层的完整 node -> community
      final_map — 最细叶子（= level_maps[max_level]，与 is_final_cluster 一致）
      final_node_levels — final 时各节点实际采用的记录深度（最后一条记录的 level）
      levels — partition 层级索引 [0 .. max_level]
    """
    by_node: dict[str, list] = defaultdict(list)
    for entry in hcs:
        by_node[entry.node].append(entry)

    if not by_node:
        return {}, {}, {}, []

    for records in by_node.values():
        records.sort(key=lambda e: e.level)

    max_numeric_level = max(rec.level for recs in by_node.values() for rec in recs)
    levels = list(range(max_numeric_level + 1))
    level_maps: dict[int, dict[str, int]] = {}

    for k in levels:
        partition: dict[str, int] = {}
        for node, records in by_node.items():
            chosen = None
            for rec in records:
                if rec.level <= k:
                    chosen = rec
            if chosen is not None:
                partition[node] = chosen.cluster
        level_maps[k] = partition

    final_map = dict(level_maps[max_numeric_level])
    final_node_levels = {
        node: records[-1].level for node, records in by_node.items() if records
    }
    return level_maps, final_map, final_node_levels, levels


def compute_node_communities(
    edge_df: pd.DataFrame,
    *,
    max_cluster_size: int,
    seed: int,
    level: int | None,
) -> tuple[dict[str, int], dict[str, int | str], int, int, int | None, str, str]:
    """
    返回:
      node_to_comm, node_hierarchy_level, total_levels, max_numeric_level,
      effective_level (None=final), level_tag, level_desc
    """
    if edge_df.empty:
        return {}, {}, 0, 0, None, "final", ""

    edge_list: list[tuple[str, str, float]] = sorted(
        zip(
            edge_df["source"].astype(str),
            edge_df["target"].astype(str),
            edge_df["weight"].astype(float),
            strict=True,
        )
    )
    hcs = hierarchical_leiden(
        edge_list,
        max_cluster_size=max_cluster_size,
        random_seed=seed,
    )
    level_maps, final_map, final_node_levels, levels = build_hierarchy_from_hcs(hcs)
    total_levels = len(levels)
    max_numeric_level = max(levels) if levels else 0

    if level is None:
        n_comm = len(set(final_map.values()))
        desc = (
            f"final（partition level {max_numeric_level}，最细全图划分；全图约 {n_comm} 个社区；"
            f"累积层级共 {total_levels} 层，0=最粗 … {max_numeric_level}=最细）"
        )
        return (
            final_map,
            dict(final_node_levels),
            total_levels,
            max_numeric_level,
            None,
            "final",
            desc,
        )

    requested = level
    effective = level
    if level < 0:
        print(
            f"warning: Requested level {level} is below 0; using level 0.",
            file=sys.stderr,
        )
        effective = 0
    elif level > max_numeric_level:
        print(
            "warning: Requested level exceeds maximum hierarchy depth "
            f"({max_numeric_level}); using level {max_numeric_level}.",
            file=sys.stderr,
        )
        effective = max_numeric_level

    node_to_comm = level_maps.get(effective, {})
    n_comm = len(set(node_to_comm.values()))
    node_hierarchy_level = {n: effective for n in node_to_comm}
    level_note = (
        f"（请求 level={requested}，已回退到 level={effective}）"
        if requested != effective
        else ""
    )
    desc = (
        f"层级 Level {effective}{level_note}；全图该层 {n_comm} 个社区、"
        f"{len(node_to_comm)} 个节点；层次共 {total_levels} 个数值层（0–{max_numeric_level}）"
    )
    return (
        node_to_comm,
        node_hierarchy_level,
        total_levels,
        max_numeric_level,
        effective,
        str(effective),
        desc,
    )



def export_cosmograph_bundle(
    out_dir: Path,
    *,
    sub: nx.Graph,
    node_to_comm: dict[str, int],
    node_hierarchy_level: dict[str, int | str],
    entity_sets: dict[str, set[str]],
    level_display: str,
    level_desc: str,
    graph_scope: str,
    global_num_communities: int,
    total_levels: int,
    max_numeric_level: int,
) -> tuple[Path, Path, Path]:
    """导出 Cosmograph 的 points.csv、links.csv 与 cosmograph_config.json。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    points_path = out_dir / "points.csv"
    links_path = out_dir / "links.csv"
    config_path = out_dir / "cosmograph_config.json"

    sub_deg = dict(sub.degree())
    with points_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "id",
                "label",
                "community_id",
                "hierarchy_level",
                "entity_type",
                "degree",
                "color",
            ],
        )
        w.writeheader()
        for n in sorted(sub.nodes()):
            cid = int(node_to_comm.get(n, -1))
            w.writerow(
                {
                    "id": n,
                    "label": short_label(n, 48),
                    "community_id": cid,
                    "hierarchy_level": node_hierarchy_level.get(n, ""),
                    "entity_type": classify_node(n, entity_sets),
                    "degree": sub_deg[n],
                    "color": community_color(cid),
                }
            )

    with links_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["source", "target", "weight"])
        w.writeheader()
        for u, v, data in sorted(sub.edges(data=True), key=lambda e: (e[0], e[1])):
            w.writerow(
                {
                    "source": u,
                    "target": v,
                    "weight": f"{float(data.get('weight', 1.0)):.4f}",
                }
            )

    viz_n_comm = len(
        {int(node_to_comm[n]) for n in sub.nodes() if n in node_to_comm}
    )
    config = {
        "description": "GraphRAG hierarchical Leiden — Cosmograph Data Kit column mapping",
        "level": level_display,
        "level_description": level_desc,
        "graph_scope": graph_scope,
        "statistics": {
            "nodes": sub.number_of_nodes(),
            "links": sub.number_of_edges(),
            "communities_in_view": viz_n_comm,
            "communities_global": global_num_communities,
            "hierarchy_total_levels": total_levels,
            "hierarchy_max_level": max_numeric_level,
        },
        "points": {
            "pointIdBy": "id",
            "pointColorBy": "color",
            "pointSizeBy": "degree",
            "pointLabelBy": "label",
            "pointIncludeColumns": [
                "community_id",
                "hierarchy_level",
                "entity_type",
            ],
        },
        "links": {
            "linkSourceBy": "source",
            "linkTargetsBy": ["target"],
            "linkWidthBy": "weight",
        },
    }
    config_path.write_text(
        json.dumps(config, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    (out_dir / "README_cosmograph.txt").write_text(
        f"""Cosmograph 导入说明
====================

目录: {out_dir}
层级: {level_display}
范围: {graph_scope}

文件:
  links.csv   — 边（source, target, weight）
  points.csv  — 点（id, color, degree, community_id, …）
  cosmograph_config.json — Data Kit 列映射

Cosmograph (https://cosmograph.app):
  1. 新建 Graph → 导入 links.csv
  2. 导入 points.csv，以 id 关联
  3. 颜色=color，大小=degree，标签=label

{level_desc}

节点 {sub.number_of_nodes()}，边 {sub.number_of_edges()}，社区 {viz_n_comm}。
""",
        encoding="utf-8",
    )
    return points_path, links_path, config_path


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--cleaned-dir",
        type=Path,
        default=root / "graphiti_output" / "cleaned",
    )
    ap.add_argument(
        "--top-n",
        type=int,
        default=0,
        help="仅导出按度排序的前 N 个节点子图；0（默认）= 聚类图全部节点与边",
    )
    ap.add_argument("--max-cluster-size", type=int, default=12)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument(
        "--level",
        type=int,
        default=None,
        help="指定 hierarchical Leiden 的数值层级。0=最粗层；数字越大越细。默认 None 表示 final（is_final_cluster）",
    )
    ap.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Cosmograph 导出目录，默认 <cleaned-dir>/cosmograph/<scope>_<level>",
    )
    ap.add_argument("--output-csv", type=Path, default=None)
    args = ap.parse_args()
    cleaned: Path = args.cleaned_dir
    use_full_graph = args.top_n <= 0
    top_n = args.top_n if args.top_n > 0 else None

    rel_path = cleaned / "relations.csv"
    if not rel_path.is_file():
        raise SystemExit(f"未找到 {rel_path}")

    entity_sets = load_entity_type_sets(cleaned)
    edge_df, edge_stats = build_edges_dataframe(rel_path, entity_sets)
    if edge_df.empty:
        raise SystemExit("语义实体边为空，无法划分社区（请检查 relations 与实体表）")

    print(
        "聚类边构建: "
        f"原始关系 {edge_stats.get('rows_total', 0)} 条 → "
        f"用于聚类 {edge_stats.get('rows_used', 0)} 条 → "
        f"无向边对 {edge_stats.get('undirected_pairs', len(edge_df))}  "
        f"权重总和 {edge_df['weight'].sum():.2f}"
    )
    for key in (
        "skipped_unknown_relation",
        "skipped_structural_endpoint",
        "skipped_non_semantic_endpoint",
        "skipped_empty",
        "skipped_self_loop",
    ):
        if edge_stats.get(key):
            print(f"  {key}: {edge_stats[key]}")

    (
        node_to_comm,
        node_hierarchy_level,
        total_levels,
        max_numeric_level,
        effective_level,
        level_tag,
        level_desc,
    ) = compute_node_communities(
        edge_df,
        max_cluster_size=args.max_cluster_size,
        seed=args.seed,
        level=args.level,
    )

    if args.level is None:
        level_display = "final"
    elif effective_level is not None:
        level_display = f"Level {effective_level}"
    else:
        level_display = "final"

    file_tag = "final" if args.level is None else f"level{level_tag}"
    scope_tag = "full" if use_full_graph else f"top{top_n}"
    cosmograph_dir = args.output_dir or (
        cleaned / "cosmograph" / f"{scope_tag}_{file_tag}"
    )
    out_csv = args.output_csv or (cleaned / f"community_assignments_{file_tag}.csv")

    n_comm = len(set(node_to_comm.values()))
    print(
        f"当前层级: {level_display}  全图社区数: {n_comm}  "
        f"已赋节点: {len(node_to_comm)}  总数值层数: {total_levels}  "
        f"最大数值层: {max_numeric_level}"
    )
    print(f"说明: {level_desc}")

    G = nx.Graph()
    for _, r in edge_df.iterrows():
        G.add_edge(str(r["source"]), str(r["target"]), weight=float(r["weight"]))

    if use_full_graph:
        sub = G
        graph_scope = "完整聚类图"
    else:
        deg_all = dict(G.degree())
        ranked = sorted(deg_all.keys(), key=lambda n: deg_all[n], reverse=True)[:top_n]
        sub = G.subgraph(ranked).copy()
        graph_scope = f"Top-{top_n} 子图"
    points_path, links_path, config_path = export_cosmograph_bundle(
        cosmograph_dir,
        sub=sub,
        node_to_comm=node_to_comm,
        node_hierarchy_level=node_hierarchy_level,
        entity_sets=entity_sets,
        level_display=level_display,
        level_desc=level_desc,
        graph_scope=graph_scope,
        global_num_communities=n_comm,
        total_levels=total_levels,
        max_numeric_level=max_numeric_level,
    )

    with out_csv.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["node_id", "community_id", "hierarchy_level", "entity_type_hint"])
        for nid in sorted(node_to_comm.keys()):
            w.writerow(
                [
                    nid,
                    node_to_comm[nid],
                    node_hierarchy_level.get(nid, ""),
                    classify_node(nid, entity_sets),
                ]
            )

    viz_n_comm = len(
        {int(node_to_comm[n]) for n in sub.nodes() if n in node_to_comm}
    )
    print(
        f"视图: {graph_scope}  节点 {sub.number_of_nodes()}  "
        f"边 {sub.number_of_edges()}  社区数: {viz_n_comm}"
    )
    print(f"已写入 Cosmograph 目录: {cosmograph_dir}")
    print(f"  points: {points_path.name}")
    print(f"  links:  {links_path.name}")
    print(f"  config: {config_path.name}")
    print(f"已写入社区表: {out_csv}")


if __name__ == "__main__":
    main()
