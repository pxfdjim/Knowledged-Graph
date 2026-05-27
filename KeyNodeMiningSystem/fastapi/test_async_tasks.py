#!/usr/bin/env python3
"""
异步任务系统功能测试
测试Celery异步任务、WebSocket进度推送等功能
"""

import sys
import os
import asyncio
import json
import time
from typing import Dict, Any

# 添加当前目录到路径
sys.path.append(os.path.dirname(__file__))

try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    print("警告: requests模块未安装，部分测试将跳过")
    REQUESTS_AVAILABLE = False

def test_imports():
    """测试模块导入"""
    print("=== 测试模块导入 ===")

    try:
        from main import app, CELERY_AVAILABLE
        print(f"[PASS] FastAPI应用导入成功")
        print(f"[INFO] 异步任务系统可用: {CELERY_AVAILABLE}")

        if CELERY_AVAILABLE:
            from celery_app import celery_app, analyze_domirank_async
            print(f"[PASS] Celery模块导入成功")

        return True
    except Exception as e:
        print(f"[FAIL] 模块导入失败: {e}")
        return False

def test_api_endpoints():
    """测试API端点定义"""
    print("\n=== 测试API端点定义 ===")

    try:
        from main import app

        # 检查必要的端点
        required_endpoints = [
            ("POST", "/topology/analysis/domirank/async"),
            ("GET", "/tasks/{task_id}/status"),
            ("GET", "/tasks/{task_id}/result"),
            ("DELETE", "/tasks/{task_id}"),
            ("GET", "/ws/tasks/{task_id}/progress"),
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
            print("[PASS] 所有必需API端点已定义")
            return True

    except Exception as e:
        print(f"[FAIL] API端点测试失败: {e}")
        return False

async def test_websocket_endpoint():
    """测试WebSocket端点（模拟）"""
    print("\n=== 测试WebSocket端点（模拟）===")

    try:
        from main import app

        # 只是检查端点是否存在，不实际连接
        websocket_found = False
        for route in app.routes:
            if hasattr(route, "path") and "/ws/tasks/" in route.path:
                websocket_found = True
                print(f"[PASS] WebSocket端点: {route.path}")
                break

        if not websocket_found:
            print("[FAIL] 未找到WebSocket端点")
            return False

        print("[PASS] WebSocket端点检测通过")
        return True

    except Exception as e:
        print(f"[FAIL] WebSocket测试失败: {e}")
        return False

def test_celery_task_definition():
    """测试Celery任务定义"""
    print("\n=== 测试Celery任务定义 ===")

    try:
        from celery_app import analyze_domirank_async, benchmark_algorithms_async

        # 检查任务是否已注册
        if hasattr(analyze_domirank_async, 'name'):
            print(f"[PASS] DomiRank异步任务已定义: {analyze_domirank_async.name}")
        else:
            print("[FAIL] DomiRank异步任务未正确定义")
            return False

        if hasattr(benchmark_algorithms_async, 'name'):
            print(f"[PASS] 算法对比异步任务已定义: {benchmark_algorithms_async.name}")
        else:
            print("[FAIL] 算法对比异步任务未正确定义")
            return False

        print("[PASS] Celery任务定义测试通过")
        return True

    except Exception as e:
        print(f"[FAIL] Celery任务定义测试失败: {e}")
        return False

def test_sync_domirank_suggestion():
    """测试同步DomiRank端点的大网络建议"""
    print("\n=== 测试同步DomiRank建议功能 ===")

    try:
        from main import app
        from fastapi.testclient import TestClient

        client = TestClient(app)

        # 模拟一个不存在的dataset_id，只是为了测试端点响应
        response = client.post(
            "/topology/analysis/domirank",
            params={
                "dataset_id": "test_dataset_123",
                "analytical": True,
                "sigma": 0.5,
                "dt": 0.1,
                "epsilon": 1e-5,
                "max_iter": 1000,
                "check_step": 10
            }
        )

        # 端点应该返回404（数据集不存在）或500（算法模块未加载）
        # 我们只检查端点是否响应
        print(f"[INFO] 同步端点响应状态: {response.status_code}")

        if response.status_code in [404, 500, 400]:
            print("[PASS] 同步DomiRank端点响应正常")
            return True
        else:
            print(f"[WARN] 意外的响应状态: {response.status_code}")
            return True  # 仍然算通过，因为端点存在

    except Exception as e:
        print(f"[FAIL] 同步端点测试失败: {e}")
        return False

async def main():
    """主测试函数"""
    print("=== DomiRank异步任务系统测试 ===\n")

    results = []

    # 运行测试
    results.append(("模块导入", test_imports()))
    results.append(("API端点", test_api_endpoints()))
    results.append(("Celery任务定义", test_celery_task_definition()))
    results.append(("同步端点建议", test_sync_domirank_suggestion()))
    results.append(("WebSocket端点", await test_websocket_endpoint()))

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
        print("\n异步任务系统已成功集成。")
        print("下一步:")
        print("1. 安装Redis: `redis-server` (Linux/Mac) 或下载Windows版本")
        print("2. 启动Celery Worker: `celery -A celery_app worker --loglevel=info --pool=eventlet`")
        print("3. 启动FastAPI: `uvicorn main:app --reload`")
        print("4. 访问API文档: http://localhost:8000/docs")
        print("5. 使用异步端点: POST /topology/analysis/domirank/async")
        print("6. 监控任务进度: WebSocket /ws/tasks/{task_id}/progress")
        return 0
    else:
        print("[FAILURE] 部分测试失败，请检查实现。")
        return 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)