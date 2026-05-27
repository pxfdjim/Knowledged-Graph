#!/usr/bin/env python3
"""
测试GIS和拓扑API功能
"""
import requests
import json
import sys
import os

BASE_URL = "http://localhost:8000"

def test_api_endpoints():
    """测试API端点是否正常响应"""
    endpoints = [
        "/gis/datasets",
        "/topology/datasets",
        "/topology/summary",
        # 其他端点需要数据才能测试
    ]

    for endpoint in endpoints:
        try:
            response = requests.get(f"{BASE_URL}{endpoint}", timeout=5)
            print(f"GET {endpoint}: {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                print(f"  响应代码: {data.get('code', 'N/A')}")
                if endpoint == "/topology/datasets":
                    print(f"  数据集数量: {len(data.get('data', []))}")
            else:
                print(f"  错误: {response.text[:100]}")
        except Exception as e:
            print(f"GET {endpoint}: 失败 - {e}")

def test_database():
    """测试数据库模块"""
    try:
        from db import get_db, GISDatabase
        db = get_db()

        # 测试数据库连接
        datasets = db.list_datasets()
        print(f"数据库测试: 找到 {len(datasets)} 个数据集")

        # 测试R-tree表是否存在
        import sqlite3
        db_path = os.path.join(os.path.dirname(__file__), "data", "gis.db")
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # 检查表是否存在
        tables = ["datasets", "gis_features", "gis_features_rtree"]
        for table in tables:
            cursor.execute(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table}'")
            exists = cursor.fetchone() is not None
            print(f"表 {table}: {'存在' if exists else '不存在'}")

        # 检查拓扑表是否存在
        topology_tables = [
            "topology_nodes", "topology_edges",
            "topology_nodes_rtree", "topology_edges_rtree"
        ]
        print("\n拓扑表检查:")
        for table in topology_tables:
            cursor.execute(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table}'")
            exists = cursor.fetchone() is not None
            print(f"表 {table}: {'存在' if exists else '不存在'}")

        # 检查datasets表的data_type字段是否存在
        cursor.execute("PRAGMA table_info(datasets)")
        columns = [col[1] for col in cursor.fetchall()]
        print(f"\ndatasets表字段: {columns}")
        print(f"是否有data_type字段: {'data_type' in columns}")

        conn.close()

        return True
    except Exception as e:
        print(f"数据库测试失败: {e}")
        return False

def main():
    print("=== GIS和拓扑数据库优化测试 ===")

    # 测试数据库
    print("\n1. 测试数据库模块...")
    db_ok = test_database()

    if not db_ok:
        print("数据库测试失败，可能缺少依赖")
        print("请安装: pip install -r requirements.txt")

    # 测试API端点（需要后端运行）
    print("\n2. 测试API端点...")
    try:
        test_api_endpoints()
    except requests.exceptions.ConnectionError:
        print("后端未运行，请先启动: cd fastapi && python main.py")

    print("\n=== 测试完成 ===")
    print("\n下一步:")
    print("1. 启动后端: cd fastapi && python main.py")
    print("2. 访问前端: http://localhost:5173")
    print("3. 测试拓扑数据集管理功能:")
    print("   - 上传CSV文件创建拓扑数据集")
    print("   - 查看数据集列表")
    print("   - 选择数据集加载")
    print("   - 按范围查询拓扑数据")

if __name__ == "__main__":
    main()