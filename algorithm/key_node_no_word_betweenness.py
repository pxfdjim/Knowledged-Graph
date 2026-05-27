from __future__ import annotations

import argparse
from pathlib import Path

import networkx as nx
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TRIPLE_CSV_PATH = (
    PROJECT_ROOT
    / "algorithm"
    / "graphrag-知识图谱社团划分"
    / "graphiti_output"
    / "cleaned"
    / "relations.csv"
)


def calculate_betweenness_centrality(csv_path, top_n=30, sample_size=500, seed=42, exact=False):
    """
    从三元组 CSV 文件构建图，计算节点的 betweenness centrality，并返回前 N 名节点。

    Args:
        csv_path (str): 三元组 CSV 文件的路径。
        top_n (int): 要返回的桥接节点数量。
        sample_size (int): 近似 betweenness centrality 的采样节点数。
        seed (int): 近似采样随机种子。
        exact (bool): 是否使用精确计算。大图上精确计算会很慢。

    Returns:
        list: 包含 (node, centrality_score) 元组的列表，按 centrality_score 降序排列。
    """
    try:
        # 读取三元组 CSV 文件
        df = pd.read_csv(csv_path)
    except FileNotFoundError:
        print(f"错误：文件未找到在 {csv_path}")
        return []
    except Exception as e:
        print(f"读取 CSV 文件时发生错误：{e}")
        return []

    # 确保 CSV 包含源和目标列
    # 假设 CSV 列名为 'source', 'relation', 'target' 或 'Head', 'Relation', 'Tail'
    # 需要处理列名不一致的情况
    source_col = None
    target_col = None
    
    # 尝试识别 source 和 target 列
    for col in df.columns:
        lower_col = str(col).strip().lower()
        if lower_col in ("head", "source", "subject", "src", "s"):
            source_col = col
        elif lower_col in ("tail", "target", "object", "dst", "o"):
            target_col = col
    
    if source_col is None or target_col is None:
        print(f"错误：CSV 文件中未找到 'source' 和 'target' 列。现有列：{df.columns.tolist()}")
        return []

    # 创建图
    G = nx.Graph()
    for _, row in df.iterrows():
        source = row[source_col]
        target = row[target_col]
        if pd.notna(source) and pd.notna(target):
            G.add_edge(str(source), str(target))

    print(f"图已构建：节点数={G.number_of_nodes()}, 边数={G.number_of_edges()}", flush=True)

    if G.number_of_nodes() == 0:
        print("图中没有节点，无法计算 betweenness centrality。")
        return []

    # 精确 betweenness_centrality 在当前图规模上计算较慢；默认使用 NetworkX 采样近似。
    if exact:
        print("正在精确计算 betweenness centrality，大图可能需要较长时间...", flush=True)
        betweenness = nx.betweenness_centrality(G)
    else:
        k = min(max(1, sample_size), G.number_of_nodes())
        print(f"正在近似计算 betweenness centrality：sample_size={k}...", flush=True)
        betweenness = nx.betweenness_centrality(G, k=k, seed=seed)
    print("betweenness centrality 计算完成。", flush=True)

    # 按照 betweenness centrality 降序排序
    sorted_betweenness = sorted(betweenness.items(), key=lambda item: item[1], reverse=True)

    # 返回前 N 名节点
    return sorted_betweenness[:top_n]

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="计算三元组 CSV 图中的桥接节点。")
    parser.add_argument(
        "--csv-path",
        default=str(DEFAULT_TRIPLE_CSV_PATH),
        help="三元组 CSV 文件路径，默认使用项目内 graphiti_output/cleaned/relations.csv",
    )
    parser.add_argument("--top-n", type=int, default=30, help="输出前 N 个桥接节点")
    parser.add_argument(
        "--sample-size",
        type=int,
        default=500,
        help="近似 betweenness centrality 的采样节点数；默认 500",
    )
    parser.add_argument("--seed", type=int, default=42, help="近似采样随机种子")
    parser.add_argument("--exact", action="store_true", help="使用精确 betweenness centrality 计算")
    args = parser.parse_args()

    print("开始计算桥接节点...", flush=True)
    top_betweenness_nodes = calculate_betweenness_centrality(
        args.csv_path,
        top_n=args.top_n,
        sample_size=args.sample_size,
        seed=args.seed,
        exact=args.exact,
    )

    if top_betweenness_nodes:
        print(f"\n=== 前 {len(top_betweenness_nodes)} 名桥接节点 (Betweenness Centrality) ===")
        for i, (node, score) in enumerate(top_betweenness_nodes, 1):
            print(f"{i}. 节点: {node!r}, Betweenness Centrality: {score:.4f}")
    else:
        print("未找到任何桥接节点或计算失败。")
