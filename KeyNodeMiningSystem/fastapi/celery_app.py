#!/usr/bin/env python3
"""
Celery异步任务配置
用于执行长时间运行的网络分析任务，支持进度反馈
"""

import os
import sys
import time
from typing import Dict, Any, Optional

# 确保可以导入本地模块
sys.path.append(os.path.dirname(__file__))

from celery import Celery
from celery.signals import task_prerun, task_postrun, task_failure
from kombu import Queue
import networkx as nx
import numpy as np

# 导入算法模块（可选）
try:
    from algorithms import (
        load_topology_from_db,
        calculate_domirank_centrality,
        analyze_network_robustness,
        estimate_sigma_heuristic,
        select_algorithm_method
    )
    ALGORITHMS_AVAILABLE = True
except ImportError as e:
    print(f"警告: 算法模块导入失败，异步任务功能受限: {e}")
    ALGORITHMS_AVAILABLE = False

# 创建Celery应用
celery_app = Celery(
    'network_analysis',
    broker='redis://localhost:6379/0',  # Redis作为消息代理
    backend='redis://localhost:6379/0'  # Redis作为结果后端
)

# Celery配置 - 支持优先级队列和分布式计算
celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='Asia/Shanghai',
    enable_utc=True,

    # Worker配置
    worker_pool='eventlet',  # Windows兼容
    worker_concurrency=2,    # 并发Worker数（可根据CPU核心数调整）
    worker_prefetch_multiplier=1,  # 避免预取导致内存问题
    worker_max_tasks_per_child=100,  # 每个子进程最大任务数，防止内存泄漏

    # 任务跟踪
    task_track_started=True,  # 启用任务开始跟踪
    task_acks_late=True,      # 任务完成后确认
    task_acks_on_failure_or_timeout=True,  # 失败或超时时确认

    # 队列和路由配置
    task_queues=(
        Queue('high_priority', routing_key='high_priority', queue_arguments={'x-max-priority': 10}),
        Queue('medium_priority', routing_key='medium_priority', queue_arguments={'x-max-priority': 10}),
        Queue('default', routing_key='default', queue_arguments={'x-max-priority': 10}),
    ),
    task_routes={
        'analyze_domirank_async': {
            'queue': 'high_priority',
            'routing_key': 'high_priority',
        },
        'benchmark_algorithms_async': {
            'queue': 'medium_priority',
            'routing_key': 'medium_priority',
        },
    },
    task_default_queue='default',
    task_default_exchange='tasks',
    task_default_exchange_type='direct',
    task_default_routing_key='default',

    # 优先级配置（Redis后端支持0-9，越高优先级越高）
    task_default_priority=5,  # 默认优先级
    task_queue_max_priority=10,  # 最大优先级

    # 时间限制
    task_soft_time_limit=3600,    # 软超时1小时
    task_time_limit=7200,         # 硬超时2小时
    worker_disable_rate_limits=True,  # 禁用速率限制

    # 结果存储
    result_expires=86400,         # 结果保留24小时
    result_backend_max_retries=3,  # 结果后端重试次数
    result_backend_retry_delay=5,  # 重试延迟（秒）

    # 分布式支持
    broker_connection_retry_on_startup=True,  # 启动时重试连接
    broker_connection_max_retries=None,  # 无限重试
    broker_connection_timeout=30,  # 连接超时（秒）

    # 监控和调试
    worker_send_task_events=True,  # 发送任务事件
    task_send_sent_event=True,  # 发送任务发送事件
    event_queue_ttl=60,  # 事件队列TTL
)

# 任务状态和进度追踪
task_progress = {}

@celery_app.task(bind=True, name='analyze_domirank_async')
def analyze_domirank_async(self, dataset_id: str, params: Dict[str, Any]):
    """异步执行DomiRank分析任务

    Args:
        dataset_id: 数据集ID
        params: 算法参数

    Returns:
        分析结果字典
    """
    task_id = self.request.id
    task_progress[task_id] = {
        'state': 'PROGRESS',
        'progress': 0,
        'message': '任务开始'
    }

    try:
        # 检查算法模块是否可用
        if not ALGORITHMS_AVAILABLE:
            raise ImportError("算法模块不可用")

        # 更新进度：加载数据
        self.update_state(
            state='PROGRESS',
            meta={'progress': 10, 'message': '正在加载拓扑数据...'}
        )
        task_progress[task_id] = {'progress': 10, 'message': '正在加载拓扑数据...'}

        # 加载拓扑数据
        from db import TopologyDatabase
        db = TopologyDatabase()

        # 检查数据集是否存在
        dataset_info = db.get_dataset_info(dataset_id)
        if not dataset_info:
            raise ValueError(f"数据集 {dataset_id} 不存在")

        # 获取数据集统计
        stats = db.get_dataset_stats(dataset_id)
        node_count = stats.get('node_count', 0)
        edge_count = stats.get('edge_count', 0)

        if node_count == 0:
            raise ValueError("数据集为空或没有节点数据")

        # 加载网络图
        self.update_state(
            state='PROGRESS',
            meta={'progress': 20, 'message': f'正在构建网络图 ({node_count}节点, {edge_count}边)...'}
        )
        task_progress[task_id] = {'progress': 20, 'message': f'正在构建网络图...'}

        G = load_topology_from_db(dataset_id, load_semantic=params.get('use_semantic', False))

        if G.number_of_nodes() == 0:
            raise ValueError("加载的网络图为空")

        # 提取算法参数
        analytical = params.get('analytical', True)
        sigma = params.get('sigma', -1.0)
        dt = params.get('dt', 0.1)
        epsilon = params.get('epsilon', 1e-5)
        max_iter = params.get('max_iter', 1000)
        check_step = params.get('check_step', 10)
        use_semantic = params.get('use_semantic', False)
        alpha = params.get('alpha', 0.3)

        # 自动选择算法（如果启用）
        if params.get('auto_select', True):
            from scipy.sparse import csr_matrix
            G_sparse = nx.to_scipy_sparse_array(G, format='csr')
            analytical, method = select_algorithm_method(G_sparse, memory_limit_gb=4)
            self.update_state(
                state='PROGRESS',
                meta={'progress': 30, 'message': f'自动选择算法: {method} (解析法: {analytical})'}
            )
            task_progress[task_id] = {'progress': 30, 'message': f'自动选择算法: {method}'}

        # 启发式sigma估计（如果sigma=-1）
        if sigma < 0:
            from scipy.sparse import csr_matrix
            G_sparse = nx.to_scipy_sparse_array(G, format='csr')
            sigma = estimate_sigma_heuristic(G_sparse, method='degree_based')
            self.update_state(
                state='PROGRESS',
                meta={'progress': 40, 'message': f'启发式sigma估计: {sigma:.6f}'}
            )
            task_progress[task_id] = {'progress': 40, 'message': f'sigma估计: {sigma:.6f}'}

        # 计算DomiRank中心性
        self.update_state(
            state='PROGRESS',
            meta={'progress': 50, 'message': '正在计算DomiRank中心性...'}
        )
        task_progress[task_id] = {'progress': 50, 'message': '正在计算DomiRank中心性...'}

        start_time = time.time()

        centrality_dict = calculate_domirank_centrality(
            G,
            analytical=analytical,
            sigma=sigma,
            dt=dt,
            epsilon=epsilon,
            maxIter=max_iter,
            checkStep=check_step,
            use_semantic=use_semantic,
            alpha=alpha
        )

        # 分析网络鲁棒性
        self.update_state(
            state='PROGRESS',
            meta={'progress': 70, 'message': '正在分析网络鲁棒性...'}
        )
        task_progress[task_id] = {'progress': 70, 'message': '正在分析网络鲁棒性...'}

        robustness_metrics = analyze_network_robustness(G, centrality_dict)

        # 排序节点
        sorted_nodes = sorted(centrality_dict.items(), key=lambda x: x[1], reverse=True)

        # 准备结果
        result = {
            'dataset_id': dataset_id,
            'dataset_info': dataset_info,
            'statistics': {
                'node_count': G.number_of_nodes(),
                'edge_count': G.number_of_edges(),
                'largest_component_size': robustness_metrics.get('largest_component_size', 0),
                'network_density': robustness_metrics.get('network_density', 0),
                'computation_time': round(time.time() - start_time, 2)
            },
            'centrality_results': [
                {
                    'node_id': node_id,
                    'node_name': G.nodes[node_id].get('name', f'节点_{node_id}'),
                    'centrality_value': round(value, 6),
                    'rank': i + 1,
                    **({
                        'intrinsic_importance': G._semantic_info.get(node_id, {}).get('intrinsic_importance'),
                        'voltage_kv': G.nodes[node_id].get('voltage_kv'),
                        'node_type': G.nodes[node_id].get('node_type'),
                    } if use_semantic and hasattr(G, '_semantic_info') else {})
                }
                for i, (node_id, value) in enumerate(sorted_nodes[:1000])  # 限制返回前1000个节点
            ],
            'robustness_analysis': {
                'attack_strategy': robustness_metrics.get('attack_strategy', []),
                'component_size_evolution': robustness_metrics.get('component_size_evolution', []),
                'link_size_evolution': robustness_metrics.get('link_size_evolution', []),
                'initial_nodes': robustness_metrics.get('initial_nodes', 0),
                'initial_edges': robustness_metrics.get('initial_edges', 0)
            },
            'algorithm_parameters': {
                'analytical': analytical,
                'sigma': sigma,
                'dt': dt,
                'epsilon': epsilon,
                'max_iter': max_iter,
                'check_step': check_step,
                'auto_select': params.get('auto_select', True),
                'use_semantic': use_semantic,
                'alpha': alpha if use_semantic else 0.0
            },
            'timestamp': time.strftime('%Y-%m-%d %H:%M:%S')
        }

        # 清理进度信息
        if task_id in task_progress:
            del task_progress[task_id]

        return result

    except Exception as e:
        # 任务失败，记录错误
        error_msg = f"异步任务执行失败: {str(e)}"
        self.update_state(
            state='FAILURE',
            meta={'progress': 100, 'message': error_msg}
        )
        if task_id in task_progress:
            del task_progress[task_id]
        raise

@celery_app.task(bind=True, name='benchmark_algorithms_async')
def benchmark_algorithms_async(self, dataset_id: str):
    """异步执行算法对比任务"""
    task_id = self.request.id
    task_progress[task_id] = {
        'state': 'PROGRESS',
        'progress': 0,
        'message': '算法对比任务开始'
    }

    try:
        if not ALGORITHMS_AVAILABLE:
            raise ImportError("算法模块不可用")

        # 更新进度
        self.update_state(
            state='PROGRESS',
            meta={'progress': 20, 'message': '正在加载网络数据...'}
        )

        # 加载数据
        from db import TopologyDatabase
        db = TopologyDatabase()

        dataset_info = db.get_dataset_info(dataset_id)
        if not dataset_info:
            raise ValueError(f"数据集 {dataset_id} 不存在")

        G = load_topology_from_db(dataset_id)

        # 执行算法对比（简化版，实际应调用benchmark_centrality_algorithms）
        self.update_state(
            state='PROGRESS',
            meta={'progress': 60, 'message': '正在执行算法对比...'}
        )

        # TODO: 调用实际的算法对比函数
        result = {
            'dataset_id': dataset_id,
            'dataset_info': dataset_info,
            'statistics': {
                'node_count': G.number_of_nodes(),
                'edge_count': G.number_of_edges(),
            },
            'timestamp': time.strftime('%Y-%m-%d %H:%M:%S')
        }

        if task_id in task_progress:
            del task_progress[task_id]

        return result

    except Exception as e:
        error_msg = f"算法对比任务失败: {str(e)}"
        self.update_state(
            state='FAILURE',
            meta={'progress': 100, 'message': error_msg}
        )
        if task_id in task_id in task_progress:
            del task_progress[task_id]
        raise

# Celery信号处理
@task_prerun.connect
def task_prerun_handler(sender=None, task_id=None, task=None, args=None, kwargs=None, **extras):
    """任务开始前处理"""
    print(f"任务 {task_id} 开始执行: {task.name}")

@task_postrun.connect
def task_postrun_handler(sender=None, task_id=None, task=None, args=None, kwargs=None, retval=None, state=None, **extras):
    """任务结束后处理"""
    print(f"任务 {task_id} 执行完成: {state}")

@task_failure.connect
def task_failure_handler(sender=None, task_id=None, exception=None, args=None, kwargs=None, traceback=None, einfo=None, **extras):
    """任务失败处理"""
    print(f"任务 {task_id} 执行失败: {exception}")

def get_task_progress(task_id: str) -> Optional[Dict[str, Any]]:
    """获取任务进度信息"""
    return task_progress.get(task_id)

def cleanup_task_progress(task_id: str):
    """清理任务进度信息"""
    if task_id in task_progress:
        del task_progress[task_id]

# 方便导入的模块变量
__all__ = ['celery_app', 'analyze_domirank_async', 'benchmark_algorithms_async',
           'get_task_progress', 'cleanup_task_progress']