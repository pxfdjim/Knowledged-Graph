"""
GIS数据存储模块 - SQLite + R-tree 空间索引
"""
import sqlite3
import json
import uuid
import os
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple

# 尝试导入shapely，如果失败则提供备用方案
try:
    from shapely.geometry import Point, LineString, Polygon
    from shapely import wkb as shapely_wkb, to_wkb
    SHAPELY_AVAILABLE = True
except ImportError:
    SHAPELY_AVAILABLE = False
    print("警告: shapely未安装，几何数据处理功能受限")
    # 定义空类作为占位符
    class Point:
        def __init__(self, coords):
            self.coords = coords
        @property
        def bounds(self):
            if not self.coords:
                return (0, 0, 0, 0)
            return (self.coords[0], self.coords[1], self.coords[0], self.coords[1])
    class LineString:
        def __init__(self, coords):
            self.coords = coords
        @property
        def bounds(self):
            if not self.coords:
                return (0, 0, 0, 0)
            xs = [c[0] for c in self.coords]
            ys = [c[1] for c in self.coords]
            return (min(xs), min(ys), max(xs), max(ys))
    class Polygon:
        def __init__(self, coords):
            self.coords = coords
        @property
        def bounds(self):
            if not self.coords:
                return (0, 0, 0, 0)
            xs = [c[0] for c in self.coords]
            ys = [c[1] for c in self.coords]
            return (min(xs), min(ys), max(xs), max(ys))
    shapely_wkb = None
    to_wkb = None

class GISDatabase:
    """GIS数据库管理类"""

    def __init__(self, db_path: str = None):
        """初始化数据库连接"""
        if db_path is None:
            # 默认路径：当前目录下的 data/gis.db
            db_path = os.path.join(os.path.dirname(__file__), "data", "gis.db")

        self.db_path = db_path
        self.conn = None

        # 确保目录存在
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        print(f"数据库路径: {self.db_path}")

        self._init_db()

    def _init_db(self):
        """初始化数据库表结构"""
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row

        # 启用外键和WAL模式（提高并发性能）
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")

        # 创建数据集表
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS datasets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id TEXT UNIQUE NOT NULL,
                name TEXT,
                description TEXT,
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                file_count INTEGER DEFAULT 0,
                feature_count INTEGER DEFAULT 0,
                bbox_min_x REAL,
                bbox_min_y REAL,
                bbox_max_x REAL,
                bbox_max_y REAL,
                data_type TEXT DEFAULT 'gis'  -- 'gis' 或 'topology'
            )
        """)

        # 尝试添加data_type列（如果表已存在但缺少该列）
        try:
            self.conn.execute("ALTER TABLE datasets ADD COLUMN data_type TEXT DEFAULT 'gis'")
        except sqlite3.OperationalError:
            # 列已存在，忽略错误
            pass

        # 创建GIS要素表
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS gis_features (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id TEXT NOT NULL,
                layer_name TEXT NOT NULL,
                geom_type TEXT NOT NULL,  -- Point/LineString/Polygon
                properties TEXT NOT NULL,  -- JSON字符串
                geometry BLOB NOT NULL,   -- WKB格式
                bbox_min_x REAL NOT NULL,
                bbox_min_y REAL NOT NULL,
                bbox_max_x REAL NOT NULL,
                bbox_max_y REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (dataset_id) REFERENCES datasets(dataset_id) ON DELETE CASCADE
            )
        """)

        # 创建空间索引（R-tree虚拟表）
        # 注意：R-tree需要SQLite编译时启用RTREE模块，现代SQLite一般都支持
        self.conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS gis_features_rtree USING rtree(
                id,              -- 主键，对应gis_features.id
                bbox_min_x,      -- 最小X坐标
                bbox_max_x,      -- 最大X坐标
                bbox_min_y,      -- 最小Y坐标
                bbox_max_y       -- 最大Y坐标
            )
        """)

        # 创建索引加速查询
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_features_dataset ON gis_features(dataset_id)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_features_layer ON gis_features(layer_name)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_features_geom_type ON gis_features(geom_type)")

        # 拓扑节点表
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS topology_nodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id TEXT NOT NULL,
                node_id TEXT NOT NULL,
                name TEXT,
                node_type TEXT,
                type_weight REAL,
                voltage_kv REAL,
                voltage_list TEXT,
                frequency_hz REAL,
                capacity_mw REAL,
                rating_mva REAL,
                plant_outp TEXT,
                aparea TEXT,
                plant_meth TEXT,
                intrinsic_score REAL,
                raw_attrs TEXT,
                _endpoint_key TEXT,
                geometry_wkt TEXT,
                lng REAL NOT NULL,
                lat REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (dataset_id) REFERENCES datasets(dataset_id) ON DELETE CASCADE
            )
        """)

        # 拓扑边表
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS topology_edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id TEXT NOT NULL,
                edge_id TEXT NOT NULL,
                source TEXT NOT NULL,
                target TEXT NOT NULL,
                line_type TEXT,
                physical_length_m REAL,
                length_m REAL,
                weight_factor REAL,
                voltage_kv REAL,
                frequency_hz REAL,
                raw_attrs TEXT,
                match_method TEXT,
                endpoint_snap_m REAL,
                start_distance_m REAL,
                end_distance_m REAL,
                attach_max_m REAL,
                radius_m REAL,
                compat TEXT,
                geometry_wkt TEXT,
                coords TEXT NOT NULL,  -- JSON数组格式: [[lng,lat],...]
                bbox_min_x REAL NOT NULL,
                bbox_min_y REAL NOT NULL,
                bbox_max_x REAL NOT NULL,
                bbox_max_y REAL NOT NULL,
                source_lng REAL NOT NULL,
                source_lat REAL NOT NULL,
                target_lng REAL NOT NULL,
                target_lat REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (dataset_id) REFERENCES datasets(dataset_id) ON DELETE CASCADE
            )
        """)

        # 拓扑边空间索引表
        self.conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS topology_edges_rtree USING rtree(
                id,              -- 主键，对应topology_edges.id
                bbox_min_x,      -- 最小X坐标
                bbox_max_x,      -- 最大X坐标
                bbox_min_y,      -- 最小Y坐标
                bbox_max_y       -- 最大Y坐标
            )
        """)

        # 拓扑节点空间索引表（用于快速空间查询）
        self.conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS topology_nodes_rtree USING rtree(
                id,              -- 主键，对应topology_nodes.id
                bbox_min_x,      -- 最小X坐标
                bbox_max_x,      -- 最大X坐标
                bbox_min_y,      -- 最小Y坐标
                bbox_max_y       -- 最大Y坐标
            )
        """)

        # 创建拓扑表索引
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_topology_nodes_dataset ON topology_nodes(dataset_id)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_topology_nodes_node_id ON topology_nodes(node_id)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_topology_edges_dataset ON topology_edges(dataset_id)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_topology_edges_source ON topology_edges(source)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_topology_edges_target ON topology_edges(target)")

        self.conn.commit()

    def create_dataset(self, dataset_id: str = None, name: str = None, description: str = None) -> str:
        """创建新数据集，返回dataset_id"""
        if dataset_id is None:
            dataset_id = str(uuid.uuid4())

        self.conn.execute(
            "INSERT INTO datasets (dataset_id, name, description) VALUES (?, ?, ?)",
            (dataset_id, name, description)
        )
        self.conn.commit()

        return dataset_id

    def insert_feature(self, dataset_id: str, layer_name: str, geom_type: str,
                      properties: Dict[str, Any], geometry) -> int:
        """插入一个GIS要素，返回要素ID"""

        # 将几何对象转换为WKB
        if geom_type == "Point":
            coords = geometry["coordinates"]
            shapely_geom = Point(coords)
            # 计算边界框
            bbox = (coords[0], coords[1], coords[0], coords[1])
        elif geom_type == "LineString":
            coords = geometry["coordinates"]
            shapely_geom = LineString(coords)
            # 计算边界框
            xs = [c[0] for c in coords]
            ys = [c[1] for c in coords]
            bbox = (min(xs), min(ys), max(xs), max(ys))
        elif geom_type == "Polygon":
            # Polygon坐标需要特殊处理：[[[x,y],...]]
            coords = geometry["coordinates"]
            if coords and len(coords) > 0:
                ring = coords[0]  # 只取外环
                shapely_geom = Polygon(ring)
                # 计算边界框
                xs = [c[0] for c in ring]
                ys = [c[1] for c in ring]
                bbox = (min(xs), min(ys), max(xs), max(ys))
            else:
                raise ValueError("Polygon coordinates empty")
        else:
            raise ValueError(f"Unsupported geometry type: {geom_type}")

        # 转换WKB数据（如果有shapely）
        if SHAPELY_AVAILABLE and to_wkb:
            wkb_data = to_wkb(shapely_geom)
        else:
            # 简单替代：存储JSON格式的坐标
            wkb_data = json.dumps(geometry).encode('utf-8')

        # 插入要素表
        cursor = self.conn.execute(
            """
            INSERT INTO gis_features
            (dataset_id, layer_name, geom_type, properties, geometry,
             bbox_min_x, bbox_min_y, bbox_max_x, bbox_max_y)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (dataset_id, layer_name, geom_type, json.dumps(properties, ensure_ascii=False),
             wkb_data, bbox[0], bbox[1], bbox[2], bbox[3])
        )
        feature_id = cursor.lastrowid

        # 插入R-tree索引
        self.conn.execute(
            "INSERT INTO gis_features_rtree (id, bbox_min_x, bbox_max_x, bbox_min_y, bbox_max_y) VALUES (?, ?, ?, ?, ?)",
            (feature_id, bbox[0], bbox[2], bbox[1], bbox[3])
        )

        return feature_id

    def update_dataset_stats(self, dataset_id: str, file_count: int, feature_count: int, bbox: Tuple):
        """更新数据集的统计信息"""
        self.conn.execute(
            """
            UPDATE datasets
            SET file_count = ?, feature_count = ?,
                bbox_min_x = ?, bbox_min_y = ?, bbox_max_x = ?, bbox_max_y = ?
            WHERE dataset_id = ?
            """,
            (file_count, feature_count, bbox[0], bbox[1], bbox[2], bbox[3], dataset_id)
        )
        self.conn.commit()

    def query_by_bbox(self, dataset_id: str, min_lng: float, min_lat: float,
                     max_lng: float, max_lat: float, limit: int = 1000, offset: int = 0) -> List[Dict]:
        """按边界框查询要素（使用R-tree空间索引）"""
        query = """
            SELECT gf.*
            FROM gis_features gf
            JOIN gis_features_rtree rtree ON gf.id = rtree.id
            WHERE gf.dataset_id = ?
              AND rtree.bbox_min_x <= ? AND rtree.bbox_max_x >= ?
              AND rtree.bbox_min_y <= ? AND rtree.bbox_max_y >= ?
            ORDER BY gf.id
            LIMIT ? OFFSET ?
        """

        cursor = self.conn.execute(query, (dataset_id, max_lng, min_lng, max_lat, min_lat, limit, offset))
        rows = cursor.fetchall()

        return [self._row_to_feature(row) for row in rows]

    def query_by_layer(self, dataset_id: str, layer_name: str, limit: int = 1000) -> List[Dict]:
        """按图层查询要素"""
        cursor = self.conn.execute(
            "SELECT * FROM gis_features WHERE dataset_id = ? AND layer_name = ? LIMIT ?",
            (dataset_id, layer_name, limit)
        )
        rows = cursor.fetchall()

        return [self._row_to_feature(row) for row in rows]

    def get_all_features(self, dataset_id: str) -> List[Dict]:
        """获取数据集的所有要素（原始格式，包含数据库字段）"""
        cursor = self.conn.execute(
            "SELECT id, dataset_id, layer_name, geom_type, properties, geometry, bbox_min_x, bbox_min_y, bbox_max_x, bbox_max_y FROM gis_features WHERE dataset_id = ?",
            (dataset_id,)
        )
        rows = cursor.fetchall()
        features = []
        for row in rows:
            feat = dict(row)
            # 保留原始数据，不转换为GeoJSON特征
            features.append(feat)
        return features

    def get_dataset_info(self, dataset_id: str) -> Optional[Dict]:
        """获取数据集信息"""
        cursor = self.conn.execute(
            "SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id,)
        )
        row = cursor.fetchone()

        if row:
            return dict(row)
        return None

    def list_datasets(self) -> List[Dict]:
        """列出所有数据集"""
        cursor = self.conn.execute(
            "SELECT dataset_id, name, description, uploaded_at, file_count, feature_count FROM datasets ORDER BY uploaded_at DESC"
        )
        rows = cursor.fetchall()

        return [dict(row) for row in rows]

    def delete_dataset(self, dataset_id: str):
        """删除数据集及其所有要素（级联删除）"""
        self.conn.execute("DELETE FROM datasets WHERE dataset_id = ?", (dataset_id,))
        self.conn.commit()

    def get_dataset_stats(self, dataset_id: str) -> Dict:
        """获取数据集的统计信息"""
        # 要素总数
        cursor = self.conn.execute(
            "SELECT COUNT(*) as total FROM gis_features WHERE dataset_id = ?", (dataset_id,)
        )
        total_count = cursor.fetchone()[0]

        # 图层分布
        cursor = self.conn.execute(
            "SELECT layer_name, COUNT(*) as count FROM gis_features WHERE dataset_id = ? GROUP BY layer_name",
            (dataset_id,)
        )
        layer_stats = {row[0]: row[1] for row in cursor.fetchall()}

        # 几何类型分布
        cursor = self.conn.execute(
            "SELECT geom_type, COUNT(*) as count FROM gis_features WHERE dataset_id = ? GROUP BY geom_type",
            (dataset_id,)
        )
        geom_stats = {row[0]: row[1] for row in cursor.fetchall()}

        return {
            "total_features": total_count,
            "layer_distribution": layer_stats,
            "geometry_distribution": geom_stats
        }

    def _row_to_feature(self, row) -> Dict:
        """将数据库行转换为GeoJSON特征"""
        # 解析几何数据
        wkb_data = row["geometry"]

        if SHAPELY_AVAILABLE and shapely_wkb:
            # 使用shapely解析WKB
            shapely_geom = shapely_wkb.loads(wkb_data)

            # 转换为GeoJSON格式
            if shapely_geom.geom_type == "Point":
                coords = list(shapely_geom.coords[0])
                geom_type = "Point"
            elif shapely_geom.geom_type == "LineString":
                coords = list(shapely_geom.coords)
                geom_type = "LineString"
            elif shapely_geom.geom_type == "Polygon":
                # 转换为GeoJSON格式：[[[x,y],...]]
                coords = [list(shapely_geom.exterior.coords)]
                geom_type = "Polygon"
            else:
                # 其他几何类型暂不支持
                coords = []
                geom_type = shapely_geom.geom_type
        else:
            # 如果没有shapely，尝试解析为JSON
            try:
                geometry_data = json.loads(wkb_data.decode('utf-8'))
                geom_type = geometry_data.get("type", "Point")
                coords = geometry_data.get("coordinates", [])
            except:
                # 解析失败，返回空几何
                geom_type = "Point"
                coords = [0, 0]

        # 解析属性
        properties = json.loads(row["properties"])

        return {
            "type": "Feature",
            "id": row["id"],
            "properties": properties,
            "geometry": {
                "type": geom_type,
                "coordinates": coords
            }
        }

    def close(self):
        """关闭数据库连接"""
        if self.conn:
            self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


class TopologyDatabase:
    """拓扑数据库管理类"""

    def __init__(self, db_path: str = None):
        """初始化数据库连接"""
        if db_path is None:
            # 默认路径：当前目录下的 data/gis.db (与GIS共享数据库)
            db_path = os.path.join(os.path.dirname(__file__), "data", "gis.db")

        self.db_path = db_path
        self.conn = None

        # 确保目录存在
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        print(f"拓扑数据库路径: {self.db_path}")

        self._init_db()

    def _init_db(self):
        """初始化数据库连接（表结构已在GISDatabase中创建）"""
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row

        # 启用外键和WAL模式
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")

        # 尝试添加data_type列（如果表已存在但缺少该列）
        try:
            self.conn.execute("ALTER TABLE datasets ADD COLUMN data_type TEXT DEFAULT 'gis'")
        except sqlite3.OperationalError:
            # 列已存在，忽略错误
            pass

    def create_dataset(self, dataset_id: str = None, name: str = None, description: str = None) -> str:
        """创建新拓扑数据集，返回dataset_id"""
        if dataset_id is None:
            dataset_id = str(uuid.uuid4())

        self.conn.execute(
            "INSERT INTO datasets (dataset_id, name, description, data_type) VALUES (?, ?, ?, ?)",
            (dataset_id, name, description, "topology")
        )
        self.conn.commit()

        return dataset_id

    def insert_node(self, dataset_id: str, node_data: Dict[str, Any]) -> int:
        """插入一个拓扑节点，返回节点ID"""
        cursor = self.conn.execute(
            """
            INSERT INTO topology_nodes
            (dataset_id, node_id, name, node_type, type_weight, voltage_kv, voltage_list,
             frequency_hz, capacity_mw, rating_mva, plant_outp, aparea, plant_meth,
             intrinsic_score, raw_attrs, _endpoint_key, geometry_wkt, lng, lat)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dataset_id,
                node_data.get("node_id"),
                node_data.get("name"),
                node_data.get("node_type"),
                node_data.get("type_weight"),
                node_data.get("voltage_kv"),
                node_data.get("voltage_list"),
                node_data.get("frequency_hz"),
                node_data.get("capacity_mw"),
                node_data.get("rating_mva"),
                node_data.get("plant_outp"),
                node_data.get("aparea"),
                node_data.get("plant_meth"),
                node_data.get("intrinsic_score"),
                node_data.get("raw_attrs"),
                node_data.get("_endpoint_key"),
                node_data.get("geometry_wkt"),
                node_data.get("lng"),
                node_data.get("lat"),
            )
        )
        node_id = cursor.lastrowid

        # 插入R-tree索引（节点视为点，边界框相同）
        lng = node_data.get("lng", 0)
        lat = node_data.get("lat", 0)
        self.conn.execute(
            "INSERT INTO topology_nodes_rtree (id, bbox_min_x, bbox_max_x, bbox_min_y, bbox_max_y) VALUES (?, ?, ?, ?, ?)",
            (node_id, lng, lng, lat, lat)
        )

        self.conn.commit()
        return node_id

    def insert_edge(self, dataset_id: str, edge_data: Dict[str, Any]) -> int:
        """插入一个拓扑边，返回边ID"""
        coords_json = json.dumps(edge_data.get("coords", []), ensure_ascii=False)
        bbox = edge_data.get("bbox", [0, 0, 0, 0])
        source_coord = edge_data.get("source_coord", [0, 0])
        target_coord = edge_data.get("target_coord", [0, 0])

        cursor = self.conn.execute(
            """
            INSERT INTO topology_edges
            (dataset_id, edge_id, source, target, line_type, physical_length_m, length_m,
             weight_factor, voltage_kv, frequency_hz, raw_attrs, match_method,
             endpoint_snap_m, start_distance_m, end_distance_m, attach_max_m, radius_m,
             compat, geometry_wkt, coords, bbox_min_x, bbox_min_y, bbox_max_x, bbox_max_y,
             source_lng, source_lat, target_lng, target_lat)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dataset_id,
                edge_data.get("edge_id"),
                edge_data.get("source"),
                edge_data.get("target"),
                edge_data.get("line_type"),
                edge_data.get("physical_length_m"),
                edge_data.get("length_m"),
                edge_data.get("weight_factor"),
                edge_data.get("voltage_kv"),
                edge_data.get("frequency_hz"),
                edge_data.get("raw_attrs"),
                edge_data.get("match_method"),
                edge_data.get("endpoint_snap_m"),
                edge_data.get("start_distance_m"),
                edge_data.get("end_distance_m"),
                edge_data.get("attach_max_m"),
                edge_data.get("radius_m"),
                edge_data.get("compat"),
                edge_data.get("geometry_wkt"),
                coords_json,
                bbox[0], bbox[1], bbox[2], bbox[3],
                source_coord[0], source_coord[1],
                target_coord[0], target_coord[1],
            )
        )
        edge_id = cursor.lastrowid

        # 插入R-tree索引
        self.conn.execute(
            "INSERT INTO topology_edges_rtree (id, bbox_min_x, bbox_max_x, bbox_min_y, bbox_max_y) VALUES (?, ?, ?, ?, ?)",
            (edge_id, bbox[0], bbox[2], bbox[1], bbox[3])
        )

        self.conn.commit()
        return edge_id

    def update_dataset_stats(self, dataset_id: str, node_count: int, edge_count: int, bbox: Tuple):
        """更新拓扑数据集的统计信息"""
        self.conn.execute(
            """
            UPDATE datasets
            SET file_count = 2, feature_count = ?,
                bbox_min_x = ?, bbox_min_y = ?, bbox_max_x = ?, bbox_max_y = ?
            WHERE dataset_id = ? AND data_type = 'topology'
            """,
            (node_count + edge_count, bbox[0], bbox[1], bbox[2], bbox[3], dataset_id)
        )
        self.conn.commit()

    def query_nodes_by_bbox(self, dataset_id: str, min_lng: float, min_lat: float,
                           max_lng: float, max_lat: float, limit: int = 1000, offset: int = 0) -> List[Dict]:
        """按边界框查询拓扑节点（使用R-tree空间索引）"""
        query = """
            SELECT tn.*
            FROM topology_nodes tn
            JOIN topology_nodes_rtree rtree ON tn.id = rtree.id
            WHERE tn.dataset_id = ?
              AND rtree.bbox_min_x <= ? AND rtree.bbox_max_x >= ?
              AND rtree.bbox_min_y <= ? AND rtree.bbox_max_y >= ?
            ORDER BY tn.id
            LIMIT ? OFFSET ?
        """

        cursor = self.conn.execute(query, (dataset_id, max_lng, min_lng, max_lat, min_lat, limit, offset))
        rows = cursor.fetchall()

        return [self._row_to_node(row) for row in rows]

    def query_edges_by_bbox(self, dataset_id: str, min_lng: float, min_lat: float,
                           max_lng: float, max_lat: float, limit: int = 1000, offset: int = 0) -> List[Dict]:
        """按边界框查询拓扑边（使用R-tree空间索引）"""
        query = """
            SELECT te.*
            FROM topology_edges te
            JOIN topology_edges_rtree rtree ON te.id = rtree.id
            WHERE te.dataset_id = ?
              AND rtree.bbox_min_x <= ? AND rtree.bbox_max_x >= ?
              AND rtree.bbox_min_y <= ? AND rtree.bbox_max_y >= ?
            ORDER BY te.id
            LIMIT ? OFFSET ?
        """

        cursor = self.conn.execute(query, (dataset_id, max_lng, min_lng, max_lat, min_lat, limit, offset))
        rows = cursor.fetchall()

        return [self._row_to_edge(row) for row in rows]

    def get_dataset_info(self, dataset_id: str) -> Optional[Dict]:
        """获取数据集信息"""
        cursor = self.conn.execute(
            "SELECT * FROM datasets WHERE dataset_id = ? AND data_type = 'topology'", (dataset_id,)
        )
        row = cursor.fetchone()

        if row:
            return dict(row)
        return None

    def list_datasets(self) -> List[Dict]:
        """列出所有拓扑数据集"""
        cursor = self.conn.execute(
            "SELECT dataset_id, name, description, uploaded_at, file_count, feature_count FROM datasets WHERE data_type = 'topology' ORDER BY uploaded_at DESC"
        )
        rows = cursor.fetchall()

        return [dict(row) for row in rows]

    def delete_dataset(self, dataset_id: str):
        """删除拓扑数据集及其所有节点和边（级联删除）"""
        self.conn.execute("DELETE FROM datasets WHERE dataset_id = ? AND data_type = 'topology'", (dataset_id,))
        self.conn.commit()

    def get_dataset_stats(self, dataset_id: str) -> Dict:
        """获取数据集的统计信息"""
        # 节点总数
        cursor = self.conn.execute(
            "SELECT COUNT(*) as node_count FROM topology_nodes WHERE dataset_id = ?", (dataset_id,)
        )
        node_count = cursor.fetchone()[0]

        # 边总数
        cursor = self.conn.execute(
            "SELECT COUNT(*) as edge_count FROM topology_edges WHERE dataset_id = ?", (dataset_id,)
        )
        edge_count = cursor.fetchone()[0]

        return {
            "node_count": node_count,
            "edge_count": edge_count,
            "total_features": node_count + edge_count
        }

    def get_node_by_id(self, dataset_id: str, node_id: str) -> Optional[Dict]:
        """根据节点ID获取节点数据（包括位置信息）"""
        cursor = self.conn.execute(
            "SELECT * FROM topology_nodes WHERE dataset_id = ? AND node_id = ?",
            (dataset_id, node_id)
        )
        row = cursor.fetchone()

        if row:
            return self._row_to_node(row)
        return None

    def get_nodes_by_ids(self, dataset_id: str, node_ids: List[str]) -> List[Dict]:
        """批量根据节点ID列表获取节点数据"""
        if not node_ids:
            return []

        # 构建IN查询参数
        placeholders = ', '.join('?' for _ in node_ids)
        query = f"""
            SELECT * FROM topology_nodes
            WHERE dataset_id = ? AND node_id IN ({placeholders})
        """

        params = [dataset_id] + node_ids
        cursor = self.conn.execute(query, params)
        rows = cursor.fetchall()

        return [self._row_to_node(row) for row in rows]

    def _row_to_node(self, row) -> Dict:
        """将数据库行转换为节点对象"""
        return {
            "id": row["id"],
            "node_id": row["node_id"],
            "name": row["name"],
            "node_type": row["node_type"],
            "type_weight": row["type_weight"],
            "voltage_kv": row["voltage_kv"],
            "voltage_list": row["voltage_list"],
            "frequency_hz": row["frequency_hz"],
            "capacity_mw": row["capacity_mw"],
            "rating_mva": row["rating_mva"],
            "plant_outp": row["plant_outp"],
            "aparea": row["aparea"],
            "plant_meth": row["plant_meth"],
            "intrinsic_score": row["intrinsic_score"],
            "raw_attrs": row["raw_attrs"],
            "_endpoint_key": row["_endpoint_key"],
            "geometry_wkt": row["geometry_wkt"],
            "lng": row["lng"],
            "lat": row["lat"],
            "created_at": row["created_at"]
        }

    def _row_to_edge(self, row) -> Dict:
        """将数据库行转换为边对象"""
        coords = json.loads(row["coords"]) if row["coords"] else []
        return {
            "id": row["id"],
            "edge_id": row["edge_id"],
            "source": row["source"],
            "target": row["target"],
            "line_type": row["line_type"],
            "physical_length_m": row["physical_length_m"],
            "length_m": row["length_m"],
            "weight_factor": row["weight_factor"],
            "voltage_kv": row["voltage_kv"],
            "frequency_hz": row["frequency_hz"],
            "raw_attrs": row["raw_attrs"],
            "match_method": row["match_method"],
            "endpoint_snap_m": row["endpoint_snap_m"],
            "start_distance_m": row["start_distance_m"],
            "end_distance_m": row["end_distance_m"],
            "attach_max_m": row["attach_max_m"],
            "radius_m": row["radius_m"],
            "compat": row["compat"],
            "geometry_wkt": row["geometry_wkt"],
            "coords": coords,
            "bbox": [row["bbox_min_x"], row["bbox_min_y"], row["bbox_max_x"], row["bbox_max_y"]],
            "source_coord": [row["source_lng"], row["source_lat"]],
            "target_coord": [row["target_lng"], row["target_lat"]],
            "created_at": row["created_at"]
        }

    def close(self):
        """关闭数据库连接"""
        if self.conn:
            self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# 全局数据库实例
_db_instance = None

def get_db() -> GISDatabase:
    """获取全局数据库实例（单例模式）"""
    global _db_instance
    if _db_instance is None:
        _db_instance = GISDatabase()
    return _db_instance