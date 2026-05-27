"""
电力网络关键节点识别算法模块
集成DomiRank算法和网络分析工具
"""
import numpy as np
import scipy as sp
import scipy.sparse
import networkx as nx
import sqlite3
import json
from typing import List, Dict, Any, Optional, Tuple
import os
from datetime import datetime
import uuid

# 尝试导入数据库类
try:
    from db import TopologyDatabase
except ImportError:
    # 如果导入失败，提供简化版本
    class TopologyDatabase:
        def __init__(self, db_path=None):
            pass
        def query_nodes_by_bbox(self, *args, **kwargs):
            return []
        def query_edges_by_bbox(self, *args, **kwargs):
            return []
        def get_dataset_stats(self, dataset_id):
            return {"node_count": 0, "edge_count": 0}
        def list_datasets(self):
            return []

########## DomiRank核心算法 #############

def domirank(G, analytical=True, sigma=-1, dt=0.1, epsilon=1e-5, maxIter=1000, checkStep=10,
             edge_weight_matrix=None, node_importance=None, alpha=0.0):
    """
    G is the input graph as a (preferably) sparse array.
    This solves the dynamical equation presented in the Paper: "DomiRank Centrality: revealing structural fragility of
    complex networks via node dominance" and yields the following output: bool, DomiRankCentrality

    语义扩展:
    - edge_weight_matrix: 如果提供，使用此加权邻接矩阵代替原始二值邻接矩阵
    - node_importance: 如果提供，在方程中加入 alpha * node_importance 项
    - alpha: 节点固有重要性影响系数（0 则退化为原始算法）

    扩展后的方程:
      数值法: Psi += (sigma * A_w * (1-Psi) - Psi + alpha * v) * dt
      解析法: (sigma * A_w + I) * Psi = sigma * A_w * 1 + alpha * v
    """
    if type(G) == nx.classes.graph.Graph:  # check if it is a networkx Graph
        if edge_weight_matrix is not None:
            # 已有预计算的加权矩阵，无需转换拓扑图
            G = edge_weight_matrix
        else:
            G = nx.to_scipy_sparse_array(G)  # convert to scipy sparse if it is a graph
    else:
        if edge_weight_matrix is not None:
            G = edge_weight_matrix
        else:
            G = G.copy()

    use_semantic = (node_importance is not None and alpha > 0)

    if analytical == False:
        if sigma == -1:
            sigma = estimate_sigma_heuristic(G, method='degree_based')
        pGAdj = sigma * G.astype(np.float64)
        Psi = np.ones(pGAdj.shape[0]).astype(np.float64) / pGAdj.shape[0]
        maxVals = np.zeros(int(maxIter / checkStep)).astype(np.float64)
        dt = np.float64(dt)
        j = 0
        boundary = epsilon * pGAdj.shape[0] * dt
        for i in range(maxIter):
            if use_semantic:
                tempVal = ((pGAdj @ (1 - Psi)) - Psi + alpha * node_importance) * dt
            else:
                tempVal = ((pGAdj @ (1 - Psi)) - Psi) * dt
            Psi += tempVal.real
            if i % checkStep == 0:
                if np.abs(tempVal).sum() < boundary:
                    break
                maxVals[j] = tempVal.max()
                if i == 0:
                    initialChange = maxVals[j]
                if j > 0:
                    if maxVals[j] > maxVals[j - 1] and maxVals[j - 1] > maxVals[j - 2]:
                        return False, Psi
                j += 1

        return True, Psi
    else:
        if sigma == -1:
            sigma = estimate_sigma_heuristic(G, method='degree_based')
        if use_semantic:
            Psi = sp.sparse.linalg.spsolve(
                sigma * G + sp.sparse.identity(G.shape[0]),
                sigma * G.sum(axis=-1) + alpha * node_importance
            )
        else:
            Psi = sp.sparse.linalg.spsolve(
                sigma * G + sp.sparse.identity(G.shape[0]), sigma * G.sum(axis=-1)
            )
        return True, Psi


def find_eigenvalue(
    G, minVal=0, maxVal=1, maxDepth=100, dt=0.1, epsilon=1e-5, maxIter=100, checkStep=10
):
    """
    G: is the input graph as a sparse array.
    Finds the largest negative eigenvalue of an adjacency matrix using the DomiRank algorithm.
    Currently this function is only single-threaded, as the bisection algorithm only allows for single-threaded
    exection. Note, that this algorithm is slightly different, as it uses the fact that DomiRank diverges
    at values larger than -1/lambN to its benefit, and thus, it is not exactly bisection theorem. I haven't
    tested in order to see which exact value is the fastest for execution, but that will be done soon!
    Some notes:
    Increase maxDepth for increased accuracy.
    Increase maxIter if DomiRank doesn't start diverging within 100 iterations -- i.e. increase at the expense of
    increased computational cost if you want potential increased accuracy.
    Decrease checkstep for increased error-finding for the values of sigma that are too large, but higher compcost
    if you are frequently less than the value (but negligible compcost).
    """
    eigval = sp.sparse.linalg.eigs(G, k=1, which="LR")[0][0]
    return -eigval.real


def estimate_sigma_heuristic(G, method='spectral_radius'):
    """启发式sigma估计，避免多进程搜索"""
    n = G.shape[0]

    if method == 'spectral_radius':
        # 幂迭代法快速估计最大特征值
        v = np.random.randn(n)
        for _ in range(10):  # 10次迭代足够
            v = G @ v
            v = v / np.linalg.norm(v)
        lambda_max = np.abs((G @ v) @ v) / (v @ v)
        return 0.9 / lambda_max  # 保守估计

    elif method == 'degree_based':
        # 基于度分布的简单估计（保守估计，避免发散）
        degrees = np.asarray(G.sum(axis=1)).flatten()
        max_degree = np.max(degrees)
        return 1.0 / (max_degree * 1.2)
    else:
        raise ValueError("方法必须是'spectral_radius'或'degree_based'")


def select_algorithm_method(G, memory_limit_gb=4):
    """自动选择解析法或数值法"""
    n = G.shape[0]

    if n < 50000:
        return True, 'analytical'  # 小网络用解析法
    elif n < 150000:
        # 检查内存是否充足
        m = G.nnz
        analytical_memory = m * 16 * 2  # 稀疏矩阵存储
        if analytical_memory < memory_limit_gb * 1024**3 * 0.7:
            return True, 'analytical'
        else:
            return False, 'numerical'  # 内存不足用数值法
    else:
        return False, 'numerical'  # 大网络用数值法


############## 最优sigma查找函数 #######################

def process_iteration(q, i, analytical, sigma, spArray, maxIter, checkStep, dt, epsilon, sampling):
    tf, domiDist = domirank(
        spArray,
        analytical=analytical,
        sigma=sigma,
        dt=dt,
        epsilon=epsilon,
        maxIter=maxIter,
        checkStep=checkStep,
    )
    domiAttack = generate_attack(domiDist)
    ourTempAttack, __ = network_attack_sampled(spArray, domiAttack, sampling=sampling)
    finalErrors = ourTempAttack.sum()
    q.put((i, finalErrors))


def optimal_sigma(
    spArray,
    analytical=True,
    endVal=0,
    startval=0.000001,
    iterationNo=100,
    dt=0.1,
    epsilon=1e-5,
    maxIter=100,
    checkStep=10,
    maxDepth=100,
    sampling=0,
):
    """This part finds the optimal sigma by searching the space, here are the novel parameters:
    spArray: is the input sparse array/matrix for the network.
    startVal: is the starting value of the space that you want to search.
    endVal: is the ending value of the space that you want to search (normally it should be the eigenvalue)
    iterationNo: the number of partitions of the space between lambN that you set

    return : the function returns the value of sigma - the numerator of the fraction of (\\sigma)/(-1*lambN)
    """
    if endVal == 0:
        endVal = find_eigenvalue(
            spArray, maxDepth=maxDepth, dt=dt, epsilon=epsilon, maxIter=maxIter, checkStep=checkStep
        )
    endval = -0.9999 / endVal
    tempRange = np.arange(
        startval, endval + (endval - startval) / iterationNo, (endval - startval) / iterationNo
    )
    results = []

    # 顺序搜索，避免多进程内存复制
    for i, sigma in enumerate(tempRange):
        success, domiDist = domirank(
            spArray,
            analytical=analytical,
            sigma=sigma,
            dt=dt,
            epsilon=epsilon,
            maxIter=maxIter,
            checkStep=checkStep,
        )
        if success:
            domiAttack = generate_attack(domiDist)
            ourTempAttack, _ = network_attack_sampled(spArray, domiAttack, sampling=sampling)
            finalError = ourTempAttack.sum()
        else:
            finalError = float('inf')  # 发散的情况给极大误差
        results.append(finalError)

    finalErrors = np.array(results)
    minEig = np.where(finalErrors == finalErrors.min())[0][-1]
    minEig = tempRange[minEig]
    return minEig, finalErrors


########## 网络工具函数 #############

def get_largest_component(G, strong=False):
    '''
    here we get the largest component of a graph, either from scipy.sparse or from networkX.Graph datatype.
    1. The argument changes whether or not you want to find the strong or weak - connected components of the graph'''
    if type(G) == nx.classes.graph.Graph:  # check if it is a networkx Graph
        if nx.is_directed(G) and strong == False:
            GMask = max(nx.weakly_connected_components(G), key=len)
        if nx.is_directed(G) and strong == True:
            GMask = max(nx.strongly_connected_components(G), key=len)
        else:
            GMask = max(nx.connected_components(G), key=len)
        G = G.subgraph(GMask)
    else:
        raise TypeError('You must input a networkx.Graph Data-Type')
    return G


def relabel_nodes(G, yield_map=False):
    '''relabels the nodes to be from 0, ... len(G).
    1. Yield_map returns an extra output as a dict. in case you want to save the hash-map to retrieve node-id'''
    if yield_map == True:
        nodes = dict(zip(range(len(G)), G.nodes()))
        G = nx.relabel_nodes(G, dict(zip(G.nodes(), range(len(G)))))
        return G, nodes
    else:
        G = nx.relabel_nodes(G, dict(zip(G.nodes(), range(len(G)))))
        return G


def get_component_size(G, strong=False):
    '''
    here we get the largest component of a graph, either from scipy.sparse or from networkX.Graph datatype.
    1. The argument changes whether or not you want to find the strong or weak - connected components of the graph'''
    if type(G) == nx.classes.graph.Graph:  # check if it is a networkx Graph
        if nx.is_directed(G) and strong == False:
            GMask = max(nx.weakly_connected_components(G), key=len)
        if nx.is_directed(G) and strong == True:
            GMask = max(nx.strongly_connected_components(G), key=len)
        else:
            GMask = max(nx.connected_components(G), key=len)
        G = G.subgraph(GMask)
        return len(GMask)
    elif type(G) == scipy.sparse.csr_array:
        if strong == False:
            connection_type = 'weak'
        else:
            connection_type = 'strong'
        noComponent, lenComponent = sp.sparse.csgraph.connected_components(
            G, directed=True, connection=connection_type, return_labels=True
        )
        return np.bincount(lenComponent).max()
    else:
        raise TypeError('You must input a networkx.Graph Data-Type or scipy.sparse.csr array')


def get_link_size(G):
    if type(G) == nx.classes.graph.Graph:  # check if it is a networkx Graph
        links = len(G.edges())  # convert to scipy sparse if it is a graph
    elif type(G) == scipy.sparse.csr_array:
        links = G.sum()
    else:
        raise TypeError('You must input a networkx.Graph Data-Type')
    return links


def remove_node(G, removedNode):
    '''
    removes the node from the graph by removing it from a networkx.Graph type, or zeroing the edges in array form.
    '''
    if type(G) == nx.classes.graph.Graph:  # check if it is a networkx Graph
        if type(removedNode) == int:
            G.remove_node(removedNode)
        else:
            for node in removedNode:
                G.remove_node(node)  # remove node in graph form
        return G
    elif type(G) == scipy.sparse.csr_array:
        diag = sp.sparse.csr_array(sp.sparse.eye(G.shape[0]))
        diag[removedNode, removedNode] = 0  # set the rows and columns that are equal to zero in the sparse array
        G = diag @ G
        return G @ diag


def generate_attack(centrality, node_map=False):
    '''we generate an attack based on a centrality measure -
    you can possibly input the node_map to convert the attack to have the correct nodeID'''
    if node_map == False:
        node_map = range(len(centrality))
    else:
        node_map = list(node_map.values())
    zipped = dict(zip(node_map, centrality))
    attackStrategy = sorted(zipped, reverse=True, key=zipped.get)
    return attackStrategy


def network_attack_sampled(G, attackStrategy, sampling=0):
    '''Attack a network in a sampled manner... recompute links and largest component after every xth node removal, according to some -
    G: is the input graph, preferably as a sparse array.
    inputed attack strategy
    Note: if sampling is not set, it defaults to sampling every 1%, otherwise, sampling is an integer
    that is equal to the number of nodes you want to skip every time you sample.
    So for example sampling = int(len(G)/100) would sample every 1% of the nodes removed'''
    if type(G) == nx.classes.graph.Graph:  # check if it is a networkx Graph
        GAdj = nx.to_scipy_sparse_array(G)  # convert to scipy sparse if it is a graph
    else:
        GAdj = G.copy()

    if sampling == 0:
        if GAdj.shape[0] < 100:
            sampling = 1
        else:
            sampling = int(GAdj.shape[0] / 100)
    N = GAdj.shape[0]
    initialComponent = get_component_size(GAdj)
    initialLinks = get_link_size(GAdj)
    m = GAdj.sum() / N
    componentEvolution = np.zeros((N // sampling + 1))
    linksEvolution = np.zeros((N // sampling) + 1)
    j = 0
    for i in range(N - 1):
        if i % sampling == 0:
            if i == 0:
                componentEvolution[j] = get_component_size(GAdj) / initialComponent
                linksEvolution[j] = get_link_size(GAdj) / initialLinks
                j += 1
            else:
                GAdj = remove_node(GAdj, attackStrategy[i - sampling:i])
                componentEvolution[j] = get_component_size(GAdj) / initialComponent
                linksEvolution[j] = get_link_size(GAdj) / initialLinks
                j += 1
    return componentEvolution, linksEvolution


########## 语义加权辅助函数 #############

# 节点类型评分映射
NODE_TYPE_SCORE_MAP = {
    "substation": 1.0,
    "power_plant": 0.9,
    "line_endpoint": 0.3,
    "unknown": 0.1,
}

# 线路类型评分映射
LINE_TYPE_SCORE_MAP = {
    "transmission": 1.0,
    "cable": 0.6,
    "distribution": 0.4,
    "unknown": 0.2,
}

# 默认语义权重参数
DEFAULT_SEMANTIC_CONFIG = {
    "voltage_weight": 0.7,       # 电压等级权重（主导因素）
    "type_weight_factor": 0.15,  # 节点类型权重
    "capacity_weight": 0.05,     # 发电容量权重
    "hub_weight": 0.1,           # 变压枢纽权重
    "edge_voltage_weight": 0.6,  # 边电压等级权重
    "edge_type_weight": 0.25,    # 边类型权重
    "edge_length_weight": 0.15,  # 边长度权重
    "alpha": 0.7,                # 固有重要性影响系数
}


def _voltage_score(voltage_kv) -> float:
    """基于电压等级的幂函数评分：score = (v/1000)^0.65，高压区分更明显"""
    if voltage_kv is None or voltage_kv <= 0:
        return 0.04
    return min((float(voltage_kv) / 1000.0) ** 0.65, 1.0)


def _node_type_score(node_type) -> float:
    """根据节点类型计算评分"""
    if node_type is None or node_type == "":
        return NODE_TYPE_SCORE_MAP["unknown"]
    return NODE_TYPE_SCORE_MAP.get(node_type.lower(), NODE_TYPE_SCORE_MAP["unknown"])


def _line_type_score(line_type) -> float:
    """根据线路类型计算评分"""
    if line_type is None or line_type == "":
        return LINE_TYPE_SCORE_MAP["unknown"]
    return LINE_TYPE_SCORE_MAP.get(line_type.lower(), LINE_TYPE_SCORE_MAP["unknown"])


def _capacity_score(capacity_mw, node_type) -> float:
    """计算发电容量评分，仅对发电厂有效"""
    if capacity_mw is None or capacity_mw <= 0:
        return 0.0
    if node_type and node_type.lower() != "power_plant":
        return 0.0
    return min(capacity_mw / 1000.0, 1.0)


def is_transformer_hub(G: nx.Graph, node_id: str) -> bool:
    """
    判断节点是否为变压枢纽（连接不同电压等级的节点）

    通过检查该节点所有邻接边上的 voltage_kv，
    如果存在两个及以上不同电压等级则视为变压枢纽。
    """
    voltages = set()
    for neighbor in G.neighbors(node_id):
        edge_data = G.get_edge_data(node_id, neighbor)
        if edge_data and "voltage_kv" in edge_data:
            ev = edge_data["voltage_kv"]
            if ev is not None and ev > 0:
                voltages.add(ev)
        # 也检查节点自身的 voltage_list
    node_voltage = G.nodes[node_id].get("voltage_kv")
    if node_voltage and node_voltage > 0:
        voltages.add(node_voltage)
    # 检查 voltage_list 属性
    voltage_list = G.nodes[node_id].get("voltage_list")
    if voltage_list:
        try:
            if isinstance(voltage_list, str):
                parts = [v.strip() for v in voltage_list.split(",")]
            else:
                parts = [str(voltage_list)]
            for v in parts:
                try:
                    voltages.add(float(v))
                except ValueError:
                    pass
        except Exception:
            pass
    return len([v for v in voltages if v > 0]) >= 2


def compute_node_intrinsic_importance(G: nx.Graph, config: dict = None) -> np.ndarray:
    """
    计算每个节点的固有重要性向量 v

    参数:
    G: NetworkX图（已有节点属性）
    config: 语义权重配置字典

    返回:
    ndarray: 归一化的节点重要性向量 [0,1]
    """
    if config is None:
        config = DEFAULT_SEMANTIC_CONFIG

    w_v = config.get("voltage_weight", 0.4)
    w_t = config.get("type_weight_factor", 0.3)
    w_c = config.get("capacity_weight", 0.2)
    w_h = config.get("hub_weight", 0.1)

    node_list = list(G.nodes())
    n = len(node_list)
    scores = np.zeros(n)

    # 预先计算每个节点是否为变压枢纽（缓存结果避免重复计算）
    hub_cache = {}

    for i, node_id in enumerate(node_list):
        nd = G.nodes[node_id]

        # 电压评分
        v_score = _voltage_score(nd.get("voltage_kv"))

        # 类型评分
        t_score = _node_type_score(nd.get("node_type"))

        # 容量评分
        c_score = _capacity_score(nd.get("capacity_mw"), nd.get("node_type"))

        # 变压枢纽评分
        if node_id not in hub_cache:
            hub_cache[node_id] = is_transformer_hub(G, node_id)
        h_score = 1.0 if hub_cache[node_id] else 0.0

        scores[i] = w_v * v_score + w_t * t_score + w_c * c_score + w_h * h_score

    # 归一化到 [0, 1]
    max_score = scores.max()
    if max_score > 0:
        scores = scores / max_score

    return scores


def build_weighted_adjacency(G: nx.Graph, config: dict = None) -> scipy.sparse.csr_array:
    """
    构建基于语义权重的加权邻接矩阵

    参数:
    G: NetworkX图
    config: 语义权重配置

    返回:
    csr_array: 加权邻接稀疏矩阵
    """
    if config is None:
        config = DEFAULT_SEMANTIC_CONFIG

    w_ev = config.get("edge_voltage_weight", 0.5)
    w_et = config.get("edge_type_weight", 0.3)
    w_el = config.get("edge_length_weight", 0.2)

    node_list = list(G.nodes())
    node_to_idx = {nid: i for i, nid in enumerate(node_list)}
    n = len(node_list)

    # 构建加权邻接矩阵（COO格式）
    rows, cols, data = [], [], []

    for u, v, ed in G.edges(data=True):
        i = node_to_idx[u]
        j = node_to_idx[v]

        # 边电压评分
        ev_score = _voltage_score(ed.get("voltage_kv"))

        # 边类型评分
        et_score = _line_type_score(ed.get("line_type"))

        # 边长评分
        length = ed.get("physical_length_m") or ed.get("length_m") or 0
        el_score = min(length / 100000.0, 1.0) if length > 0 else 0.1

        weight = w_ev * ev_score + w_et * et_score + w_el * el_score
        weight = max(weight, 0.01)  # 确保最小权重

        rows.append(i)
        cols.append(j)
        data.append(weight)
        # 无向图：对称
        rows.append(j)
        cols.append(i)
        data.append(weight)

    return scipy.sparse.csr_array(
        (data, (rows, cols)), shape=(n, n)
    )


########## 数据适配器函数 #############

def load_topology_from_db(dataset_id: str, db_path: str = None, load_semantic: bool = False) -> nx.Graph:
    """
    从数据库加载拓扑数据并构建networkx图

    参数:
    dataset_id: 数据集ID
    db_path: 数据库路径，默认为fastapi/data/gis.db

    返回:
    networkx.Graph: 拓扑网络图，包含节点和边的属性
    """
    if db_path is None:
        # 默认数据库路径
        db_path = os.path.join(os.path.dirname(__file__), "data", "gis.db")

    # 连接到数据库
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    # 创建无向图（电力网络通常是无向的）
    G = nx.Graph()

    # 1. 加载节点 — load_semantic 时查询更多字段
    if load_semantic:
        cursor = conn.execute(
            """SELECT node_id, name, node_type, type_weight, voltage_kv, voltage_list,
                      capacity_mw, rating_mva, frequency_hz, plant_meth, lng, lat
               FROM topology_nodes WHERE dataset_id = ?""",
            (dataset_id,)
        )
    else:
        cursor = conn.execute(
            "SELECT node_id, name, node_type, type_weight, voltage_kv, lng, lat FROM topology_nodes WHERE dataset_id = ?",
            (dataset_id,)
        )
    nodes = cursor.fetchall()

    node_id_map = {}  # 映射原始node_id到图节点ID（保持原始ID作为属性）

    for i, row in enumerate(nodes):
        node_data = dict(row)
        original_id = node_data["node_id"]

        # 添加节点，使用原始ID作为节点标识符
        G.add_node(original_id, **node_data)
        node_id_map[original_id] = i  # 映射到连续整数索引（可选）

    # 2. 加载边（已有足够字段）
    cursor = conn.execute(
        "SELECT source, target, line_type, physical_length_m, length_m, weight_factor, voltage_kv FROM topology_edges WHERE dataset_id = ?",
        (dataset_id,)
    )
    edges = cursor.fetchall()

    for row in edges:
        edge_data = dict(row)
        source = edge_data["source"]
        target = edge_data["target"]

        # 检查源节点和目标节点是否存在（如果不存在，仍然添加边）
        if source not in G:
            G.add_node(source, node_id=source, name=f"未知节点_{source}")
        if target not in G:
            G.add_node(target, node_id=target, name=f"未知节点_{target}")

        # 添加边，包含所有属性
        G.add_edge(source, target, **edge_data)

    conn.close()

    print(f"从数据集 {dataset_id} 加载网络: {G.number_of_nodes()} 个节点, {G.number_of_edges()} 条边")
    return G


def calculate_domirank_centrality(G, analytical=True, sigma=-1, use_semantic=False,
                                  alpha=0.3, semantic_config=None, **kwargs):
    """
    计算图的DomiRank中心性

    参数:
    G: networkx图
    analytical: 是否使用解析方法
    sigma: sigma参数，-1表示自动计算最优sigma
    use_semantic: 是否启用语义加权
    alpha: 节点固有重要性影响系数
    semantic_config: 语义权重配置字典（覆盖默认值）
    **kwargs: 传递给domirank函数的其他参数

    返回:
    dict: 节点ID到中心性值的映射
    """
    # 检查图是否为空
    if G.number_of_nodes() == 0:
        return {}

    if use_semantic:
        return calculate_domirank_semantic(G, analytical=analytical, sigma=sigma,
                                           alpha=alpha, semantic_config=semantic_config,
                                           **kwargs)

    # 自动选择算法：大规模网络用数值法
    if analytical is True and G.number_of_nodes() > 50000:
        analytical = False
        print(f"自动选择数值法（网络规模: {G.number_of_nodes()} 节点）")

    # 执行DomiRank算法
    success, centrality_values = domirank(G, analytical=analytical, sigma=sigma, **kwargs)

    if not success:
        print("警告: DomiRank算法未收敛")

    # 将中心性值映射回节点ID
    node_list = list(G.nodes())
    centrality_dict = {}

    for i, node_id in enumerate(node_list):
        centrality_dict[node_id] = float(centrality_values[i])

    return centrality_dict


def calculate_domirank_semantic(G, analytical=True, sigma=-1, alpha=0.3,
                                semantic_config=None, **kwargs):
    """
    融合语义信息的DomiRank中心性计算

    在原始DomiRank基础上：
    1. 使用语义加权邻接矩阵代替二值邻接矩阵
    2. 加入节点固有重要性项 alpha * v

    返回:
    dict: 节点ID到中心性值的映射
    """
    config = DEFAULT_SEMANTIC_CONFIG.copy()
    if semantic_config:
        config.update(semantic_config)

    # 使用 semantic_config 中的 alpha 覆盖（如果传入了 alpha 参数则优先）
    effective_alpha = alpha if alpha is not None else config.get("alpha", 0.3)
    config["alpha"] = effective_alpha

    print(f"启用语义加权DomiRank（alpha={effective_alpha}）")

    # 1. 计算节点固有重要性向量
    node_importance = compute_node_intrinsic_importance(G, config)

    # 2. 构建加权邻接矩阵
    edge_weight_matrix = build_weighted_adjacency(G, config)

    # 3. 自动选择算法
    n = G.number_of_nodes()
    if analytical is True and n > 50000:
        analytical = False
        print(f"自动选择数值法（网络规模: {n} 节点）")

    # 4. 对加权矩阵进行 sigma 估计
    if sigma == -1:
        # 使用加权矩阵估计 sigma
        sigma = estimate_sigma_heuristic(edge_weight_matrix, method='degree_based')
        print(f"语义模式 sigma 自动估计: {sigma:.6f}")

    # 5. 执行语义DomiRank
    success, centrality_values = domirank(
        G, analytical=analytical, sigma=sigma,
        edge_weight_matrix=edge_weight_matrix,
        node_importance=node_importance,
        alpha=effective_alpha,
        **kwargs
    )

    if not success:
        print("警告: 语义DomiRank算法未收敛，回退到纯拓扑结果")
        # 回退到原始算法
        return calculate_domirank_centrality(G, analytical=analytical, sigma=sigma,
                                             use_semantic=False, **kwargs)

    # 将中心性值映射回节点ID
    node_list = list(G.nodes())
    centrality_dict = {}
    # 同时返回语义信息，供API输出增强
    semantic_info = {}

    for i, node_id in enumerate(node_list):
        centrality_dict[node_id] = float(centrality_values[i])
        semantic_info[node_id] = {
            "intrinsic_importance": float(node_importance[i]),
        }

    # 将语义信息附加到图对象上，供后续使用
    G._semantic_info = semantic_info

    return centrality_dict


def analyze_network_robustness(G, centrality_dict, sampling=0):
    """
    分析网络鲁棒性（基于中心性的攻击模拟）

    参数:
    G: networkx图
    centrality_dict: 节点中心性值字典
    sampling: 采样参数，0表示自动采样

    返回:
    dict: 鲁棒性分析结果
    """
    # 创建节点ID到整数索引的映射
    node_list = list(G.nodes())
    node_id_to_idx = {node_id: i for i, node_id in enumerate(node_list)}

    # 按节点列表顺序获取中心性值
    centrality_values = [centrality_dict[node_id] for node_id in node_list]

    # 生成攻击策略（整数索引，按中心性降序）
    attack_strategy_indices = generate_attack(centrality_values, node_map=False)

    # 将索引转换回节点ID（用于结果展示）
    attack_strategy_node_ids = [node_list[idx] for idx in attack_strategy_indices]

    # 执行网络攻击模拟（使用整数索引）
    component_evolution, links_evolution = network_attack_sampled(
        G, attack_strategy_indices, sampling=sampling
    )

    # 计算鲁棒性指标
    robustness_metrics = {
        "attack_strategy": attack_strategy_node_ids,  # 攻击顺序（节点ID列表）
        "component_size_evolution": component_evolution.tolist(),
        "link_size_evolution": links_evolution.tolist(),
        "initial_nodes": G.number_of_nodes(),
        "initial_edges": G.number_of_edges(),
        "largest_component_size": get_component_size(G),
        "network_density": nx.density(G) if G.number_of_nodes() > 1 else 0,
    }

    return robustness_metrics


def benchmark_centrality_algorithms(G):
    """
    对比多种中心性算法

    参数:
    G: networkx图

    返回:
    dict: 各种中心性算法的结果
    """
    results = {}

    # 1. STFRank
    try:
        stfrank_centrality = calculate_domirank_centrality(G, analytical=True)
        results["stfrank"] = stfrank_centrality
    except Exception as e:
        results["stfrank"] = {"error": str(e)}

    # 2. 度中心性
    try:
        degree_centrality = nx.degree_centrality(G)
        results["degree"] = degree_centrality
    except Exception as e:
        results["degree"] = {"error": str(e)}

    # 3. 介数中心性（对于大图可能很慢）
    try:
        if G.number_of_nodes() < 1000:  # 只对小图计算介数中心性
            betweenness_centrality = nx.betweenness_centrality(G, k=min(100, G.number_of_nodes()))
            results["betweenness"] = betweenness_centrality
        else:
            results["betweenness"] = {"skipped": "图太大，跳过介数中心性计算"}
    except Exception as e:
        results["betweenness"] = {"error": str(e)}

    # 4. 接近中心性
    try:
        if nx.is_connected(G) and G.number_of_nodes() < 500:
            closeness_centrality = nx.closeness_centrality(G)
            results["closeness"] = closeness_centrality
        else:
            results["closeness"] = {"skipped": "图不连通或太大，跳过接近中心性计算"}
    except Exception as e:
        results["closeness"] = {"error": str(e)}

    return results


########## 结果缓存机制 #############

class AnalysisCache:
    """
    算法结果缓存管理器
    """

    def __init__(self, cache_dir: str = None):
        if cache_dir is None:
            cache_dir = os.path.join(os.path.dirname(__file__), "data", "analysis_cache")
        self.cache_dir = cache_dir
        os.makedirs(self.cache_dir, exist_ok=True)

    def _get_cache_key(self, dataset_id: str, algorithm: str, params: dict) -> str:
        """生成缓存键"""
        import hashlib
        param_str = json.dumps(params, sort_keys=True)
        key_str = f"{dataset_id}_{algorithm}_{param_str}"
        return hashlib.md5(key_str.encode()).hexdigest()

    def get_cache_path(self, dataset_id: str, algorithm: str, params: dict) -> str:
        """获取缓存文件路径"""
        cache_key = self._get_cache_key(dataset_id, algorithm, params)
        return os.path.join(self.cache_dir, f"{cache_key}.json")

    def get(self, dataset_id: str, algorithm: str, params: dict) -> Optional[dict]:
        """从缓存获取结果"""
        cache_file = self.get_cache_path(dataset_id, algorithm, params)
        if os.path.exists(cache_file):
            try:
                with open(cache_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"读取缓存失败: {e}")
        return None

    def set(self, dataset_id: str, algorithm: str, params: dict, result: dict):
        """保存结果到缓存"""
        cache_file = self.get_cache_path(dataset_id, algorithm, params)
        try:
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"保存缓存失败: {e}")
            return False

    def invalidate(self, dataset_id: str = None, algorithm: str = None):
        """使缓存失效"""
        import glob
        pattern = os.path.join(self.cache_dir, "*.json")
        cache_files = glob.glob(pattern)

        for cache_file in cache_files:
            try:
                if dataset_id is not None and dataset_id not in cache_file:
                    continue
                if algorithm is not None and algorithm not in cache_file:
                    continue
                os.remove(cache_file)
            except Exception as e:
                print(f"删除缓存文件失败: {cache_file}, 错误: {e}")

    def clear_all(self):
        """清空所有缓存"""
        import glob
        pattern = os.path.join(self.cache_dir, "*.json")
        cache_files = glob.glob(pattern)

        for cache_file in cache_files:
            try:
                os.remove(cache_file)
            except Exception as e:
                print(f"删除缓存文件失败: {cache_file}, 错误: {e}")


# 全局缓存实例
_cache_instance = None

def get_cache() -> AnalysisCache:
    """获取全局缓存实例"""
    global _cache_instance
    if _cache_instance is None:
        _cache_instance = AnalysisCache()
    return _cache_instance