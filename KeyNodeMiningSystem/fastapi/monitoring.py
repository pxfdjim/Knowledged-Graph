#!/usr/bin/env python3
"""
性能监控和指标收集模块
集成Prometheus指标，用于收集系统性能数据和缓存统计
"""

import time
import asyncio
from typing import Dict, Any, Optional, Callable
from datetime import datetime

# FastAPI异常类型
try:
    from fastapi import HTTPException
    FASTAPI_AVAILABLE = True
except ImportError:
    print("警告: fastapi模块未安装，HTTP异常处理功能受限")
    FASTAPI_AVAILABLE = False
    class HTTPException(Exception):
        """HTTP异常占位类"""
        pass

# Prometheus客户端（可选）
try:
    from prometheus_client import Counter, Histogram, Gauge, Summary, generate_latest, REGISTRY
    PROMETHEUS_AVAILABLE = True
except ImportError:
    print("警告: prometheus-client模块未安装，性能监控功能受限")
    PROMETHEUS_AVAILABLE = False

# 导入缓存管理器（可选）
try:
    from cache_manager import get_cache_manager, CacheManager
    CACHE_MANAGER_AVAILABLE = True
except ImportError:
    print("警告: 缓存管理器不可用，缓存监控功能受限")
    CACHE_MANAGER_AVAILABLE = False


class PerformanceMonitor:
    """
    性能监控器
    收集API调用、任务执行、缓存使用等性能指标
    """

    def __init__(self):
        """初始化性能监控器"""
        self.metrics = {}

        if PROMETHEUS_AVAILABLE:
            self._init_prometheus_metrics()
        else:
            self._init_fallback_metrics()

        self.start_time = time.time()

    def _init_prometheus_metrics(self):
        """初始化Prometheus指标"""
        # API请求指标
        self.metrics['api_requests_total'] = Counter(
            'network_analysis_api_requests_total',
            'API请求总数',
            ['method', 'endpoint', 'status']
        )

        self.metrics['api_request_duration_seconds'] = Histogram(
            'network_analysis_api_request_duration_seconds',
            'API请求耗时（秒）',
            ['method', 'endpoint'],
            buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0)
        )

        # 任务执行指标
        self.metrics['tasks_total'] = Counter(
            'network_analysis_tasks_total',
            '任务执行总数',
            ['task_type', 'status']
        )

        self.metrics['task_duration_seconds'] = Histogram(
            'network_analysis_task_duration_seconds',
            '任务执行耗时（秒）',
            ['task_type'],
            buckets=(10, 30, 60, 120, 300, 600, 1200, 1800, 3600)
        )

        # 缓存指标
        self.metrics['cache_hits_total'] = Counter(
            'network_analysis_cache_hits_total',
            '缓存命中总数',
            ['cache_level']
        )

        self.metrics['cache_misses_total'] = Counter(
            'network_analysis_cache_misses_total',
            '缓存未命中总数',
            ['cache_level']
        )

        self.metrics['cache_size'] = Gauge(
            'network_analysis_cache_size',
            '缓存大小',
            ['cache_level']
        )

        self.metrics['cache_memory_usage_bytes'] = Gauge(
            'network_analysis_cache_memory_usage_bytes',
            '缓存内存使用量（字节）',
            ['cache_level']
        )

        # 系统资源指标
        self.metrics['memory_usage_bytes'] = Gauge(
            'network_analysis_memory_usage_bytes',
            '内存使用量（字节）'
        )

        self.metrics['cpu_usage_percent'] = Gauge(
            'network_analysis_cpu_usage_percent',
            'CPU使用率（百分比）'
        )

        # 算法性能指标
        self.metrics['algorithm_execution_total'] = Counter(
            'network_analysis_algorithm_execution_total',
            '算法执行总数',
            ['algorithm', 'method']
        )

        self.metrics['algorithm_duration_seconds'] = Histogram(
            'network_analysis_algorithm_duration_seconds',
            '算法执行耗时（秒）',
            ['algorithm'],
            buckets=(0.1, 1.0, 5.0, 10.0, 30.0, 60.0, 120.0, 300.0)
        )

        print("[Monitor] Prometheus指标已初始化")

    def _init_fallback_metrics(self):
        """初始化回退指标（不使用Prometheus）"""
        self.metrics['api_requests'] = {
            'total': 0,
            'by_endpoint': {},
            'by_method': {},
            'by_status': {}
        }

        self.metrics['api_durations'] = {
            'total': 0,
            'count': 0,
            'average': 0,
            'by_endpoint': {}
        }

        self.metrics['tasks'] = {
            'total': 0,
            'by_type': {},
            'by_status': {}
        }

        self.metrics['cache'] = {
            'hits': 0,
            'misses': 0,
            'hit_rate': 0,
            'by_level': {}
        }

        self.metrics['algorithms'] = {
            'executions': 0,
            'by_algorithm': {},
            'durations': {}
        }

        print("[Monitor] 回退指标已初始化（Prometheus不可用）")

    def record_api_request(self, method: str, endpoint: str, duration: float, status: str = "200"):
        """
        记录API请求

        Args:
            method: HTTP方法
            endpoint: API端点
            duration: 请求耗时（秒）
            status: HTTP状态码
        """
        if PROMETHEUS_AVAILABLE:
            self.metrics['api_requests_total'].labels(
                method=method,
                endpoint=endpoint,
                status=status
            ).inc()

            self.metrics['api_request_duration_seconds'].labels(
                method=method,
                endpoint=endpoint
            ).observe(duration)
        else:
            self.metrics['api_requests']['total'] += 1
            self.metrics['api_requests']['by_endpoint'][endpoint] = \
                self.metrics['api_requests']['by_endpoint'].get(endpoint, 0) + 1
            self.metrics['api_requests']['by_method'][method] = \
                self.metrics['api_requests']['by_method'].get(method, 0) + 1
            self.metrics['api_requests']['by_status'][status] = \
                self.metrics['api_requests']['by_status'].get(status, 0) + 1

            self.metrics['api_durations']['total'] += duration
            self.metrics['api_durations']['count'] += 1
            self.metrics['api_durations']['average'] = \
                self.metrics['api_durations']['total'] / self.metrics['api_durations']['count']

            if endpoint not in self.metrics['api_durations']['by_endpoint']:
                self.metrics['api_durations']['by_endpoint'][endpoint] = {
                    'total': duration,
                    'count': 1,
                    'average': duration
                }
            else:
                endpoint_stats = self.metrics['api_durations']['by_endpoint'][endpoint]
                endpoint_stats['total'] += duration
                endpoint_stats['count'] += 1
                endpoint_stats['average'] = endpoint_stats['total'] / endpoint_stats['count']

    def record_task_execution(self, task_type: str, duration: float, status: str = "success"):
        """
        记录任务执行

        Args:
            task_type: 任务类型
            duration: 执行耗时（秒）
            status: 任务状态（success/failure）
        """
        if PROMETHEUS_AVAILABLE:
            self.metrics['tasks_total'].labels(
                task_type=task_type,
                status=status
            ).inc()

            if status == "success":
                self.metrics['task_duration_seconds'].labels(task_type=task_type).observe(duration)
        else:
            self.metrics['tasks']['total'] += 1
            self.metrics['tasks']['by_type'][task_type] = \
                self.metrics['tasks']['by_type'].get(task_type, 0) + 1
            self.metrics['tasks']['by_status'][status] = \
                self.metrics['tasks']['by_status'].get(status, 0) + 1

    def record_cache_hit(self, cache_level: str = "memory"):
        """
        记录缓存命中

        Args:
            cache_level: 缓存级别（memory/redis/file）
        """
        if PROMETHEUS_AVAILABLE:
            self.metrics['cache_hits_total'].labels(cache_level=cache_level).inc()
        else:
            self.metrics['cache']['hits'] += 1
            self.metrics['cache']['by_level'][cache_level] = \
                self.metrics['cache']['by_level'].get(cache_level, {'hits': 0, 'misses': 0})
            self.metrics['cache']['by_level'][cache_level]['hits'] += 1

            # 更新命中率
            total = self.metrics['cache']['hits'] + self.metrics['cache']['misses']
            if total > 0:
                self.metrics['cache']['hit_rate'] = self.metrics['cache']['hits'] / total

    def record_cache_miss(self, cache_level: str = "memory"):
        """
        记录缓存未命中

        Args:
            cache_level: 缓存级别（memory/redis/file）
        """
        if PROMETHEUS_AVAILABLE:
            self.metrics['cache_misses_total'].labels(cache_level=cache_level).inc()
        else:
            self.metrics['cache']['misses'] += 1
            self.metrics['cache']['by_level'][cache_level] = \
                self.metrics['cache']['by_level'].get(cache_level, {'hits': 0, 'misses': 0})
            self.metrics['cache']['by_level'][cache_level]['misses'] += 1

            # 更新命中率
            total = self.metrics['cache']['hits'] + self.metrics['cache']['misses']
            if total > 0:
                self.metrics['cache']['hit_rate'] = self.metrics['cache']['hits'] / total

    def record_algorithm_execution(self, algorithm: str, method: str, duration: float):
        """
        记录算法执行

        Args:
            algorithm: 算法名称
            method: 方法类型（analytical/numerical）
            duration: 执行耗时（秒）
        """
        if PROMETHEUS_AVAILABLE:
            self.metrics['algorithm_execution_total'].labels(
                algorithm=algorithm,
                method=method
            ).inc()

            self.metrics['algorithm_duration_seconds'].labels(
                algorithm=algorithm
            ).observe(duration)
        else:
            self.metrics['algorithms']['executions'] += 1
            self.metrics['algorithms']['by_algorithm'][algorithm] = \
                self.metrics['algorithms']['by_algorithm'].get(algorithm, 0) + 1

            if algorithm not in self.metrics['algorithms']['durations']:
                self.metrics['algorithms']['durations'][algorithm] = {
                    'total': duration,
                    'count': 1,
                    'average': duration,
                    'min': duration,
                    'max': duration
                }
            else:
                stats = self.metrics['algorithms']['durations'][algorithm]
                stats['total'] += duration
                stats['count'] += 1
                stats['average'] = stats['total'] / stats['count']
                stats['min'] = min(stats['min'], duration)
                stats['max'] = max(stats['max'], duration)

    def update_cache_metrics(self, cache_stats: Dict[str, Any]):
        """
        更新缓存指标

        Args:
            cache_stats: 缓存统计信息
        """
        if not PROMETHEUS_AVAILABLE:
            return

        # 更新内存缓存指标
        if 'memory' in cache_stats:
            memory_stats = cache_stats['memory']
            self.metrics['cache_size'].labels(cache_level='memory').set(memory_stats.get('size', 0))
            self.metrics['cache_memory_usage_bytes'].labels(cache_level='memory').set(
                memory_stats.get('memory_usage_bytes', 0)
            )

        # 更新Redis缓存指标
        if 'redis' in cache_stats and cache_stats['redis'].get('available'):
            redis_stats = cache_stats['redis']
            if 'redis_stats' in redis_stats:
                self.metrics['cache_size'].labels(cache_level='redis').set(
                    redis_stats['redis_stats'].get('keyspace_hits', 0)
                )
                self.metrics['cache_memory_usage_bytes'].labels(cache_level='redis').set(
                    redis_stats['redis_stats'].get('used_memory', 0)
                )

    def update_system_metrics(self):
        """更新系统资源指标"""
        if not PROMETHEUS_AVAILABLE:
            return

        try:
            import psutil
            process = psutil.Process()

            # 内存使用
            memory_info = process.memory_info()
            self.metrics['memory_usage_bytes'].set(memory_info.rss)

            # CPU使用率
            cpu_percent = process.cpu_percent(interval=0.1)
            self.metrics['cpu_usage_percent'].set(cpu_percent)

        except ImportError:
            print("[Monitor] psutil模块未安装，系统资源监控不可用")
        except Exception as e:
            print(f"[Monitor] 更新系统指标失败: {e}")

    def get_metrics_summary(self) -> Dict[str, Any]:
        """
        获取指标摘要

        Returns:
            指标摘要字典
        """
        uptime = time.time() - self.start_time

        if PROMETHEUS_AVAILABLE:
            # 对于Prometheus，返回基本摘要信息
            summary = {
                'uptime_seconds': round(uptime, 2),
                'prometheus_available': True,
                'cache_hits': sum(
                    metric._value.get() for metric in self.metrics.values()
                    if hasattr(metric, '_value') and metric._name == 'network_analysis_cache_hits_total'
                ) if any(hasattr(m, '_value') for m in self.metrics.values()) else 0,
                'cache_misses': sum(
                    metric._value.get() for metric in self.metrics.values()
                    if hasattr(metric, '_value') and metric._name == 'network_analysis_cache_misses_total'
                ) if any(hasattr(m, '_value') for m in self.metrics.values()) else 0,
            }
        else:
            summary = {
                'uptime_seconds': round(uptime, 2),
                'prometheus_available': False,
                'api_requests': self.metrics['api_requests'],
                'tasks': self.metrics['tasks'],
                'cache': self.metrics['cache'],
                'algorithms': self.metrics['algorithms']
            }

        # 添加时间戳
        summary['timestamp'] = datetime.now().isoformat()
        summary['monitor_start_time'] = datetime.fromtimestamp(self.start_time).isoformat()

        return summary

    def get_prometheus_metrics(self) -> Optional[bytes]:
        """
        获取Prometheus格式的指标数据

        Returns:
            Prometheus指标数据（字节串）或None
        """
        if not PROMETHEUS_AVAILABLE:
            return None

        try:
            return generate_latest(REGISTRY)
        except Exception as e:
            print(f"[Monitor] 生成Prometheus指标失败: {e}")
            return None


# 全局性能监控器实例
_performance_monitor_instance = None


def get_performance_monitor() -> PerformanceMonitor:
    """
    获取全局性能监控器实例

    Returns:
        性能监控器实例
    """
    global _performance_monitor_instance
    if _performance_monitor_instance is None:
        _performance_monitor_instance = PerformanceMonitor()
    return _performance_monitor_instance


def monitor_api_request(method: str, endpoint: str):
    """
    API请求监控装饰器

    Args:
        method: HTTP方法
        endpoint: API端点

    Returns:
        装饰器函数
    """
    def decorator(func):
        if not asyncio.iscoroutinefunction(func):
            raise TypeError("monitor_api_request只能用于异步函数")

        async def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = await func(*args, **kwargs)
                status = "200"
                return result
            except Exception as e:
                status = "500" if isinstance(e, HTTPException) else "400"
                raise
            finally:
                duration = time.time() - start_time
                monitor = get_performance_monitor()
                monitor.record_api_request(method, endpoint, duration, status)

        return wrapper
    return decorator


def monitor_task_execution(task_type: str):
    """
    任务执行监控装饰器

    Args:
        task_type: 任务类型

    Returns:
        装饰器函数
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                status = "success"
                return result
            except Exception:
                status = "failure"
                raise
            finally:
                duration = time.time() - start_time
                monitor = get_performance_monitor()
                monitor.record_task_execution(task_type, duration, status)

        return wrapper
    return decorator


if __name__ == "__main__":
    # 测试性能监控器
    print("=== 性能监控器测试 ===")

    try:
        monitor = get_performance_monitor()
        print(f"性能监控器初始化成功")

        # 测试API请求记录
        monitor.record_api_request("GET", "/api/test", 0.15, "200")
        monitor.record_api_request("POST", "/api/analyze", 1.25, "200")

        # 测试缓存记录
        monitor.record_cache_hit("memory")
        monitor.record_cache_miss("redis")
        monitor.record_cache_hit("file")

        # 测试算法记录
        monitor.record_algorithm_execution("domirank", "analytical", 12.5)
        monitor.record_algorithm_execution("degree", "numerical", 0.25)

        # 获取摘要
        summary = monitor.get_metrics_summary()
        print(f"指标摘要: {summary}")

        if PROMETHEUS_AVAILABLE:
            metrics = monitor.get_prometheus_metrics()
            if metrics:
                print(f"Prometheus指标长度: {len(metrics)} 字节")

        print("[PASS] 性能监控器测试完成")

    except Exception as e:
        print(f"[FAIL] 性能监控器测试失败: {e}")
        import traceback
        traceback.print_exc()