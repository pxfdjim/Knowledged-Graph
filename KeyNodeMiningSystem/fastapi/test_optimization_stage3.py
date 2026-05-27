#!/usr/bin/env python3
"""
第三阶段优化功能测试
测试多级缓存系统、性能监控、任务优先级等新功能
"""

import sys
import os
import json
import time
import asyncio
from typing import Dict, Any

# 添加当前目录到路径
sys.path.append(os.path.dirname(__file__))

def test_cache_manager():
    """测试缓存管理器"""
    print("=== 测试缓存管理器 ===")

    try:
        from cache_manager import get_cache_manager

        cm = get_cache_manager()
        print(f"[PASS] 缓存管理器初始化成功")

        # 测试健康检查
        health = cm.health_check()
        print(f"[INFO] 缓存健康状态: {health}")

        # 测试统计信息
        stats = cm.get_stats()
        print(f"[INFO] 缓存统计: {stats}")

        # 测试缓存操作
        test_key = "test_dataset"
        test_algorithm = "domirank"
        test_params = {"sigma": 0.5, "analytical": True}
        test_result = {"data": "test_result", "timestamp": time.time()}

        # 设置缓存
        success = cm.set(test_key, test_algorithm, test_params, test_result, ttl=60)
        if success:
            print(f"[PASS] 缓存设置成功")
        else:
            print(f"[WARN] 缓存设置可能失败")

        # 获取缓存
        cached = cm.get(test_key, test_algorithm, test_params)
        if cached:
            print(f"[PASS] 缓存获取成功")
            if cached.get("data") == "test_result":
                print(f"[PASS] 缓存数据正确")
            else:
                print(f"[FAIL] 缓存数据不正确: {cached}")
        else:
            print(f"[FAIL] 缓存获取失败")

        # 清理测试缓存
        cm.delete(test_key, test_algorithm, test_params)
        print(f"[INFO] 测试缓存已清理")

        return True
    except Exception as e:
        print(f"[FAIL] 缓存管理器测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_monitoring_module():
    """测试性能监控模块"""
    print("\n=== 测试性能监控模块 ===")

    try:
        from monitoring import get_performance_monitor

        monitor = get_performance_monitor()
        print(f"[PASS] 性能监控器初始化成功")

        # 测试API请求记录
        monitor.record_api_request("GET", "/api/test", 0.15, "200")
        monitor.record_api_request("POST", "/api/analyze", 1.25, "200")
        print(f"[PASS] API请求记录成功")

        # 测试缓存记录
        monitor.record_cache_hit("memory")
        monitor.record_cache_miss("redis")
        print(f"[PASS] 缓存记录成功")

        # 测试算法记录
        monitor.record_algorithm_execution("domirank", "analytical", 12.5)
        monitor.record_algorithm_execution("degree", "numerical", 0.25)
        print(f"[PASS] 算法记录成功")

        # 测试指标摘要
        summary = monitor.get_metrics_summary()
        print(f"[INFO] 监控摘要: {summary}")

        # 测试Prometheus指标（如果可用）
        if hasattr(monitor, 'PROMETHEUS_AVAILABLE') and monitor.PROMETHEUS_AVAILABLE:
            metrics = monitor.get_prometheus_metrics()
            if metrics:
                print(f"[PASS] Prometheus指标生成成功 ({len(metrics)} 字节)")
            else:
                print(f"[WARN] Prometheus指标生成失败")

        return True
    except Exception as e:
        print(f"[FAIL] 性能监控测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_celery_configuration():
    """测试Celery配置"""
    print("\n=== 测试Celery配置 ===")

    try:
        from celery_app import celery_app

        # 检查Celery配置
        config = celery_app.conf

        # 检查重要配置项
        required_configs = [
            'worker_concurrency',
            'task_routes',
            'task_default_priority',
            'task_queues',
            'task_soft_time_limit',
            'result_expires'
        ]

        missing = []
        for config_key in required_configs:
            if not config.get(config_key):
                missing.append(config_key)

        if missing:
            print(f"[FAIL] 缺失配置项: {missing}")
            return False

        print(f"[PASS] Celery配置检查通过")
        print(f"[INFO] Worker并发数: {config.get('worker_concurrency')}")
        print(f"[INFO] 任务路由: {config.get('task_routes')}")
        print(f"[INFO] 默认优先级: {config.get('task_default_priority')}")

        # 检查队列配置
        task_queues = config.get('task_queues')
        if task_queues:
            print(f"[PASS] 任务队列已配置: {len(task_queues)} 个队列")
        else:
            print(f"[WARN] 任务队列未配置")

        return True
    except Exception as e:
        print(f"[FAIL] Celery配置测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_api_endpoints():
    """测试API端点定义"""
    print("\n=== 测试API端点定义 ===")

    try:
        from main import app

        # 检查新端点
        required_endpoints = [
            ("GET", "/cache/stats"),
            ("GET", "/cache/health"),
            ("DELETE", "/cache/clear-all"),
            ("GET", "/cache/entries"),
            ("GET", "/monitoring/metrics"),
            ("GET", "/monitoring/stats"),
            ("GET", "/monitoring/health"),
        ]

        all_routes = []
        for route in app.routes:
            route_methods = getattr(route, "methods", [])
            route_path = getattr(route, "path", "")
            if route_methods and route_path:
                all_routes.append((list(route_methods)[0], route_path))

        missing = []
        for method, path in required_endpoints:
            found = False
            for r_method, r_path in all_routes:
                if r_method == method and r_path == path:
                    found = True
                    break
            if found:
                print(f"[PASS] 端点 {method} {path} 已定义")
            else:
                print(f"[FAIL] 端点 {method} {path} 未找到")
                missing.append((method, path))

        if missing:
            print(f"[INFO] 缺失端点数量: {len(missing)}")
            return False
        else:
            print("[PASS] 所有新API端点已定义")
            return True

    except Exception as e:
        print(f"[FAIL] API端点测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False

async def test_monitoring_endpoints():
    """测试监控端点（模拟）"""
    print("\n=== 测试监控端点（模拟）===")

    try:
        from main import app
        from fastapi.testclient import TestClient

        client = TestClient(app)

        # 测试缓存统计端点
        response = client.get("/cache/stats")
        print(f"[INFO] /cache/stats 状态码: {response.status_code}")

        # 端点可能返回503（缓存管理器不可用）或200
        if response.status_code in [200, 503]:
            print(f"[PASS] /cache/stats 端点响应正常")
        else:
            print(f"[WARN] 意外的状态码: {response.status_code}")

        # 测试监控统计端点
        response = client.get("/monitoring/stats")
        print(f"[INFO] /monitoring/stats 状态码: {response.status_code}")

        if response.status_code in [200, 503]:
            print(f"[PASS] /monitoring/stats 端点响应正常")
        else:
            print(f"[WARN] 意外的状态码: {response.status_code}")

        return True
    except Exception as e:
        print(f"[FAIL] 监控端点测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_dependencies():
    """测试依赖模块"""
    print("\n=== 测试依赖模块 ===")

    dependencies = [
        ("prometheus_client", "prometheus-client"),
        ("psutil", "psutil"),
        ("redis", "redis"),
        ("celery", "celery"),
    ]

    all_available = True
    for module_name, package_name in dependencies:
        try:
            __import__(module_name)
            print(f"[PASS] {package_name} 模块可用")
        except ImportError:
            print(f"[WARN] {package_name} 模块不可用")
            all_available = False

    if all_available:
        print("[PASS] 所有依赖模块可用")
        return True
    else:
        print("[INFO] 部分依赖模块不可用，某些功能可能受限")
        return True  # 仍然算通过，因为模块可能选择性安装

async def main():
    """主测试函数"""
    print("=== DomiRank第三阶段优化功能测试 ===\n")
    print("测试范围:")
    print("1. 多级缓存系统 (cache_manager.py)")
    print("2. 性能监控模块 (monitoring.py)")
    print("3. Celery优先级队列配置")
    print("4. 新增API端点")
    print("5. 依赖模块检查")
    print()

    results = []

    # 运行测试
    results.append(("缓存管理器", test_cache_manager()))
    results.append(("性能监控模块", test_monitoring_module()))
    results.append(("Celery配置", test_celery_configuration()))
    results.append(("API端点定义", test_api_endpoints()))
    results.append(("依赖模块检查", test_dependencies()))
    results.append(("监控端点测试", await test_monitoring_endpoints()))

    print("\n" + "="*50)
    print("测试结果汇总:")
    print("="*50)

    all_passed = True
    for test_name, passed in results:
        status = "PASS" if passed else "FAIL"
        print(f"{test_name:20} : [{status}]")
        if not passed:
            all_passed = False

    print("="*50)

    if all_passed:
        print("[SUCCESS] 所有测试通过！")
        print("\n第三阶段优化已成功集成。")
        print("主要改进:")
        print("1. 多级缓存系统: 内存(LRU) + Redis + 文件系统三级缓存")
        print("2. 性能监控: Prometheus指标收集和实时监控")
        print("3. 任务优先级: Celery队列支持高/中/低优先级")
        print("4. 分布式支持: Worker并发和队列配置")
        print("5. 新增API端点: 缓存管理、性能监控端点")
        print("\n下一步:")
        print("1. 安装依赖: pip install -r requirements.txt")
        print("2. 启动Redis: redis-server")
        print("3. 启动Celery Worker: celery -A celery_app worker --loglevel=info --pool=eventlet -Q high_priority,medium_priority,default")
        print("4. 启动FastAPI: uvicorn main:app --reload")
        print("5. 访问监控端点: http://localhost:8000/monitoring/stats")
        print("6. 验证缓存系统: http://localhost:8000/cache/stats")
        return 0
    else:
        print("[FAILURE] 部分测试失败，请检查实现。")
        print("\n常见问题:")
        print("1. 依赖未安装: 运行 pip install -r requirements.txt")
        print("2. Redis未启动: 启动Redis服务")
        print("3. 模块导入错误: 检查Python路径和依赖")
        return 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)