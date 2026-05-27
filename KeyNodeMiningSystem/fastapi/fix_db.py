#!/usr/bin/env python3
"""
修复数据库表结构
"""
import sqlite3
import os

def fix_database():
    db_path = os.path.join(os.path.dirname(__file__), "data", "gis.db")
    print(f"修复数据库: {db_path}")

    if not os.path.exists(db_path):
        print("数据库文件不存在")
        return False

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        # 1. 检查datasets表是否有data_type列
        cursor.execute("PRAGMA table_info(datasets)")
        columns = [col[1] for col in cursor.fetchall()]

        if 'data_type' not in columns:
            print("添加data_type列到datasets表")
            cursor.execute("ALTER TABLE datasets ADD COLUMN data_type TEXT DEFAULT 'gis'")
        else:
            print("datasets表已有data_type列")

        # 2. 检查拓扑表是否存在，如果不存在则创建
        topology_tables = [
            "topology_nodes",
            "topology_edges",
            "topology_nodes_rtree",
            "topology_edges_rtree"
        ]

        for table in topology_tables:
            cursor.execute(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table}'")
            exists = cursor.fetchone() is not None

            if not exists:
                print(f"创建表 {table}")
                # 这里需要完整的CREATE TABLE语句，但简化：直接导入db模块调用_init_db
                # 更简单：重新初始化数据库
                pass
            else:
                print(f"表 {table} 已存在")

        # 3. 重新初始化数据库（通过导入db模块）
        print("重新初始化数据库表结构...")
        from db import GISDatabase
        db = GISDatabase(db_path)
        print("数据库初始化完成")

        conn.commit()
        return True

    except Exception as e:
        print(f"修复失败: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        conn.close()

if __name__ == "__main__":
    fix_database()