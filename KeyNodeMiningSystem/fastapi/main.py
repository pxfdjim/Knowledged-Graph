from fastapi import FastAPI, UploadFile, File, HTTPException, Query, Body, WebSocket
from fastapi.middleware.cors import CORSMiddleware
import shapefile
import tempfile
import os
import re
import math
import time
import json
from typing import List, Optional, Tuple, Dict, Any, TYPE_CHECKING
import uuid
import asyncio
from datetime import datetime

if TYPE_CHECKING:
    from db import GISDatabase, TopologyDatabase
else:
    GISDatabase = None
    TopologyDatabase = None

# 数据库模块
try:
    from db import get_db as real_get_db, GISDatabase as RealGISDatabase, TopologyDatabase as RealTopologyDatabase
    get_db = real_get_db
    GISDatabase = RealGISDatabase
    TopologyDatabase = RealTopologyDatabase
except ImportError:
    # 开发环境下可能未安装依赖
    get_db = None
    # GISDatabase 和 TopologyDatabase 已设置为 None

# 算法模块
try:
    from algorithms import (
        load_topology_from_db,
        calculate_domirank_centrality,
        analyze_network_robustness,
        benchmark_centrality_algorithms,
        get_cache
    )
    ALGORITHMS_AVAILABLE = True
except ImportError as e:
    print(f"警告: 算法模块导入失败，关键节点识别功能将不可用: {e}")
    ALGORITHMS_AVAILABLE = False

# 多级缓存管理器
try:
    from cache_manager import get_cache_manager
    CACHE_MANAGER_AVAILABLE = True
except ImportError as e:
    print(f"警告: 缓存管理器导入失败，多级缓存功能将不可用: {e}")
    CACHE_MANAGER_AVAILABLE = False
    get_cache_manager = None

# 性能监控管理器
try:
    from monitoring import get_performance_monitor
    PERFORMANCE_MONITOR_AVAILABLE = True
except ImportError as e:
    print(f"警告: 性能监控模块导入失败，性能监控功能将不可用: {e}")
    PERFORMANCE_MONITOR_AVAILABLE = False
    get_performance_monitor = None

# Celery异步任务模块
try:
    from celery_app import (
        celery_app,
        analyze_domirank_async,
        benchmark_algorithms_async,
        get_task_progress,
        cleanup_task_progress
    )
    CELERY_AVAILABLE = True
except ImportError as e:
    print(f"警告: Celery模块导入失败，异步任务功能将不可用: {e}")
    celery_app = None
    analyze_domirank_async = None
    benchmark_algorithms_async = None
    get_task_progress = None
    cleanup_task_progress = None
    CELERY_AVAILABLE = False

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =============================================================================
# SHP 类型定义
# =============================================================================
POINT_TYPES = {1, 11, 21}       # Point / PointZ / PointM
LINE_TYPES = {3, 13, 23}        # PolyLine / PolyLineZ / PolyLineM
POLYGON_TYPES = {5, 15, 25}     # Polygon / PolygonZ / PolygonM

NAME_FIELDS = ["NAME", "name", "MC", "mc", "名称", "站名", "线路名", "设备名"]

# =============================================================================
# 拓扑缓存（单进程开发版）
# =============================================================================
TOPOLOGY_CACHE: Dict[str, Any] = {
    "loaded": False,
    "loaded_at": None,
    "nodes": [],
    "edges": [],
    "node_coord_map": {},
    "bbox": None,
    "summary": None,
    "meta": {},
}

# 拓扑数据库实例
_topology_db_instance = None

def get_topology_db():
    """获取拓扑数据库实例（单例模式）"""
    global _topology_db_instance
    if _topology_db_instance is None and TopologyDatabase is not None:
        _topology_db_instance = TopologyDatabase()
    return _topology_db_instance


def get_device_name(props: dict, layer_name: str, index: int) -> str:
    for key in NAME_FIELDS:
        if key in props and props[key] is not None:
            value = str(props[key]).strip()
            if value:
                return value
    return f"{layer_name}_{index + 1}"


def build_props(fields, record, layer_name: str, index: int) -> dict:
    props = dict(zip(fields, record))
    props["device_name"] = get_device_name(props, layer_name, index)
    props["layer_name"] = layer_name
    return props


def split_parts(points, parts):
    if not points:
        return []

    if not parts:
        return [points]

    result = []
    part_indexes = list(parts) + [len(points)]

    for i in range(len(part_indexes) - 1):
        start = part_indexes[i]
        end = part_indexes[i + 1]
        segment = points[start:end]
        if segment:
            result.append(segment)

    return result


def close_ring_if_needed(ring):
    if not ring or len(ring) < 3:
        return ring

    first = ring[0]
    last = ring[-1]
    if first[0] != last[0] or first[1] != last[1]:
        ring = ring + [first]
    return ring


# =============================================================================
# 坐标转换：EPSG:3857 (Web Mercator) → EPSG:4326 (WGS84 经纬度)
# =============================================================================
WEB_MERCATOR_LIMIT = 20037508.342789244


def is_lonlat(x: float, y: float) -> bool:
    return -180 <= x <= 180 and -90 <= y <= 90


def is_web_mercator(x: float, y: float) -> bool:
    return abs(x) <= WEB_MERCATOR_LIMIT and abs(y) <= WEB_MERCATOR_LIMIT


def epsg3857_to_wgs84(x: float, y: float) -> Tuple[float, float]:
    lng = (x / WEB_MERCATOR_LIMIT) * 180.0
    lat = (y / WEB_MERCATOR_LIMIT) * 180.0
    lat = 180.0 / math.pi * (2.0 * math.atan(math.exp(lat * math.pi / 180.0)) - math.pi / 2.0)
    return lng, lat


def normalize_coord(x: float, y: float) -> Optional[Tuple[float, float]]:
    # 已经是经纬度
    if is_lonlat(x, y):
        return (x, y)

    # 明确是 EPSG:3857，转换为经纬度
    if is_web_mercator(x, y):
        return epsg3857_to_wgs84(x, y)

    # 无法识别的坐标范围
    return None


def normalize_point_coord(x: float, y: float) -> Optional[Tuple[float, float]]:
    """转换点坐标到WGS84经纬度"""
    return normalize_coord(x, y)


def normalize_line_coords(coords: List[List[float]]) -> Optional[List[List[float]]]:
    """转换线坐标到WGS84经纬度"""
    if not coords:
        return None

    normalized = []
    for coord in coords:
        if len(coord) >= 2:
            result = normalize_coord(coord[0], coord[1])
            if result is None:
                # 如果单个点转换失败，跳过该点
                continue
            normalized.append([result[0], result[1]])

    return normalized if len(normalized) >= 2 else None


def normalize_polygon_coords(rings: List[List[List[float]]]) -> Optional[List[List[List[float]]]]:
    """转换多边形坐标到WGS84经纬度"""
    if not rings:
        return None

    normalized_rings = []
    for ring in rings:
        if not ring:
            continue

        normalized_ring = []
        for coord in ring:
            if len(coord) >= 2:
                result = normalize_coord(coord[0], coord[1])
                if result is None:
                    # 如果单个点转换失败，跳过该点
                    continue
                normalized_ring.append([result[0], result[1]])

        # 多边形环需要至少4个点（首尾相同）
        if len(normalized_ring) >= 4:
            # 确保首尾闭合
            if normalized_ring[0] != normalized_ring[-1]:
                normalized_ring.append(normalized_ring[0])
            normalized_rings.append(normalized_ring)

    return normalized_rings if normalized_rings else None


# =============================================================================
# WKT 解析函数（带坐标转换）
# =============================================================================
def parse_point_wkt(wkt: str) -> Optional[Tuple[float, float]]:
    if not wkt:
        return None

    text = str(wkt).strip()
    m = re.search(r"POINT\s*(?:Z|M|ZM)?\s*\(\s*([-\d\.eE]+)\s+([-\d\.eE]+)", text, re.IGNORECASE)
    if not m:
        return None

    try:
        x = float(m.group(1))
        y = float(m.group(2))
        return normalize_coord(x, y)
    except Exception:
        return None


def parse_linestring_wkt(wkt: str):
    if not wkt:
        return None

    text = str(wkt).strip()
    m = re.search(r"LINESTRING\s*(?:Z|M|ZM)?\s*\((.+)\)", text, re.IGNORECASE)
    if not m:
        return None

    body = m.group(1).strip()
    if not body:
        return None

    coords = []
    parts = body.split(",")

    for part in parts:
        nums = re.split(r"\s+", part.strip())
        if len(nums) < 2:
            continue
        try:
            x = float(nums[0])
            y = float(nums[1])
            lnglat = normalize_coord(x, y)
            if lnglat is not None:
                coords.append([lnglat[0], lnglat[1]])
        except Exception:
            continue

    return coords if len(coords) >= 2 else None


def safe_value(v):
    try:
        if v is None:
            return None
        if isinstance(v, float) and math.isnan(v):
            return None
        s = str(v)
        if s.lower() == "nan":
            return None
        return v
    except Exception:
        return v


def normalize_text(v) -> Optional[str]:
    v = safe_value(v)
    if v is None:
        return None
    s = str(v).strip()
    return s if s else None


def try_float(v) -> Optional[float]:
    v = safe_value(v)
    if v is None:
        return None
    try:
        return float(v)
    except Exception:
        return None


# =============================================================================
# GIS：解析所有 SHP
# =============================================================================
@app.post("/gis/parse-shp")
async def parse_shp(files: List[UploadFile] = File(...)):
    temp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    base_path = temp_dir.name
    result = []

    try:
        for file in files:
            filename = os.path.basename(file.filename)
            save_path = os.path.join(base_path, filename)
            with open(save_path, "wb") as f:
                f.write(await file.read())

        all_shp_files = [f for f in os.listdir(base_path) if f.lower().endswith(".shp")]
        if not all_shp_files:
            raise HTTPException(status_code=400, detail="文件夹内未找到任何 .shp 文件")

        for shp_name in all_shp_files:
            shp_path = os.path.join(base_path, shp_name)
            layer_name = os.path.splitext(shp_name)[0]

            try:
                sf = shapefile.Reader(shp_path, encoding="gbk", encodingErrors="ignore")
                shapes = sf.shapes()
                records = sf.records()
                fields = [f[0] for f in sf.fields[1:]]

                for i, geom in enumerate(shapes):
                    try:
                        rec = records[i]
                        props = build_props(fields, rec, layer_name, i)
                        shape_type = geom.shapeType

                        if shape_type in POINT_TYPES:
                            if geom.points:
                                pt = geom.points[0]
                                result.append({
                                    "type": "Point",
                                    "coord": [pt[0], pt[1]],
                                    "props": props
                                })

                        elif shape_type in LINE_TYPES:
                            if geom.points:
                                parts = split_parts(geom.points, getattr(geom, "parts", []))
                                for line_points in parts:
                                    if len(line_points) >= 2:
                                        result.append({
                                            "type": "LineString",
                                            "coords": line_points,
                                            "props": props
                                        })

                        elif shape_type in POLYGON_TYPES:
                            if geom.points:
                                parts = split_parts(geom.points, getattr(geom, "parts", []))
                                for ring in parts:
                                    ring = close_ring_if_needed(ring)
                                    if ring and len(ring) >= 4:
                                        result.append({
                                            "type": "Polygon",
                                            "coords": ring,
                                            "props": props
                                        })
                    except Exception:
                        continue

                sf.close()

            except Exception:
                continue

        return {"code": 200, "data": result}

    finally:
        temp_dir.cleanup()


# =============================================================================
# GIS 数据库存储与查询（优化版）
# =============================================================================

@app.post("/gis/upload-shp")
async def upload_shp(files: List[UploadFile] = File(...)):
    """上传SHP文件并存储到数据库，返回dataset_id用于后续查询"""
    if get_db is None:
        raise HTTPException(status_code=500, detail="数据库模块未正确加载")

    temp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    base_path = temp_dir.name
    result = []
    dataset_id = str(uuid.uuid4())

    try:
        # 保存上传的文件
        for file in files:
            filename = os.path.basename(file.filename)
            save_path = os.path.join(base_path, filename)
            with open(save_path, "wb") as f:
                f.write(await file.read())

        all_shp_files = [f for f in os.listdir(base_path) if f.lower().endswith(".shp")]
        if not all_shp_files:
            raise HTTPException(status_code=400, detail="文件夹内未找到任何 .shp 文件")

        # 初始化数据库
        db = get_db()
        db.create_dataset(dataset_id=dataset_id, name=f"SHP数据集_{datetime.now().strftime('%Y%m%d_%H%M%S')}")

        total_features = 0
        bbox_min_x, bbox_min_y = float('inf'), float('inf')
        bbox_max_x, bbox_max_y = float('-inf'), float('-inf')

        for shp_name in all_shp_files:
            shp_path = os.path.join(base_path, shp_name)
            layer_name = os.path.splitext(shp_name)[0]

            try:
                sf = shapefile.Reader(shp_path, encoding="gbk", encodingErrors="ignore")
                shapes = sf.shapes()
                records = sf.records()
                fields = [f[0] for f in sf.fields[1:]]

                layer_features = 0

                for i, geom in enumerate(shapes):
                    try:
                        rec = records[i]
                        props = build_props(fields, rec, layer_name, i)
                        shape_type = geom.shapeType

                        geom_data = None
                        geom_type = None

                        if shape_type in POINT_TYPES:
                            if geom.points:
                                pt = geom.points[0]
                                # 坐标转换
                                normalized = normalize_point_coord(pt[0], pt[1])
                                if normalized is None:
                                    continue  # 坐标转换失败，跳过该要素

                                lng, lat = normalized
                                geom_data = {"coordinates": [lng, lat]}
                                geom_type = "Point"
                                # 更新边界框（使用转换后的坐标）
                                bbox_min_x = min(bbox_min_x, lng)
                                bbox_min_y = min(bbox_min_y, lat)
                                bbox_max_x = max(bbox_max_x, lng)
                                bbox_max_y = max(bbox_max_y, lat)

                        elif shape_type in LINE_TYPES:
                            if geom.points:
                                parts = split_parts(geom.points, getattr(geom, "parts", []))
                                for line_points in parts:
                                    if len(line_points) >= 2:
                                        # 坐标转换
                                        normalized_line = normalize_line_coords(line_points)
                                        if normalized_line is None:
                                            continue  # 坐标转换失败，跳过该要素

                                        geom_data = {"coordinates": normalized_line}
                                        geom_type = "LineString"
                                        # 计算线的边界框（使用转换后的坐标）
                                        xs = [p[0] for p in normalized_line]
                                        ys = [p[1] for p in normalized_line]
                                        bbox_min_x = min(bbox_min_x, min(xs))
                                        bbox_min_y = min(bbox_min_y, min(ys))
                                        bbox_max_x = max(bbox_max_x, max(xs))
                                        bbox_max_y = max(bbox_max_y, max(ys))

                        elif shape_type in POLYGON_TYPES:
                            if geom.points:
                                parts = split_parts(geom.points, getattr(geom, "parts", []))
                                for ring in parts:
                                    ring = close_ring_if_needed(ring)
                                    if ring and len(ring) >= 4:
                                        # 坐标转换（Polygon坐标需要嵌套：[[[x,y],...]]）
                                        normalized_rings = normalize_polygon_coords([ring])
                                        if normalized_rings is None or not normalized_rings:
                                            continue  # 坐标转换失败，跳过该要素

                                        geom_data = {"coordinates": normalized_rings}
                                        geom_type = "Polygon"
                                        # 计算多边形的边界框（使用转换后的坐标）
                                        flat_coords = [coord for ring in normalized_rings for coord in ring]
                                        xs = [p[0] for p in flat_coords]
                                        ys = [p[1] for p in flat_coords]
                                        bbox_min_x = min(bbox_min_x, min(xs))
                                        bbox_min_y = min(bbox_min_y, min(ys))
                                        bbox_max_x = max(bbox_max_x, max(xs))
                                        bbox_max_y = max(bbox_max_y, max(ys))

                        if geom_data and geom_type:
                            # 存储到数据库
                            db.insert_feature(dataset_id, layer_name, geom_type, props, geom_data)
                            layer_features += 1
                            total_features += 1

                    except Exception as e:
                        print(f"处理要素 {i} 失败: {e}")
                        continue

                print(f"图层 {layer_name}: 导入 {layer_features} 个要素")
                sf.close()

            except Exception as e:
                print(f"处理SHP文件 {shp_name} 失败: {e}")
                continue

        # 更新数据集统计信息
        if total_features > 0:
            db.update_dataset_stats(dataset_id, len(all_shp_files), total_features,
                                   (bbox_min_x, bbox_min_y, bbox_max_x, bbox_max_y))
        else:
            raise HTTPException(status_code=400, detail="未成功导入任何要素")

        return {
            "code": 200,
            "message": "SHP文件已成功导入数据库",
            "dataset_id": dataset_id,
            "summary": {
                "file_count": len(all_shp_files),
                "feature_count": total_features,
                "bbox": {
                    "min_x": bbox_min_x,
                    "min_y": bbox_min_y,
                    "max_x": bbox_max_x,
                    "max_y": bbox_max_y
                }
            }
        }

    finally:
        temp_dir.cleanup()


@app.get("/gis/datasets")
async def list_datasets():
    """列出所有数据集"""
    if get_db is None:
        raise HTTPException(status_code=500, detail="数据库模块未正确加载")

    db = get_db()
    datasets = db.list_datasets()

    return {
        "code": 200,
        "data": datasets
    }


@app.get("/gis/layers/{dataset_id}")
async def get_dataset_layers(dataset_id: str):
    """获取数据集的图层统计信息"""
    if get_db is None:
        raise HTTPException(status_code=500, detail="数据库模块未正确加载")

    db = get_db()
    stats = db.get_dataset_stats(dataset_id)
    info = db.get_dataset_info(dataset_id)

    if not info:
        raise HTTPException(status_code=404, detail="数据集不存在")

    return {
        "code": 200,
        "dataset_info": info,
        "stats": stats
    }


@app.get("/gis/features")
async def query_features(
    dataset_id: str = Query(...),
    min_lng: float = Query(None),
    min_lat: float = Query(None),
    max_lng: float = Query(None),
    max_lat: float = Query(None),
    layer_name: str = Query(None),
    geom_type: str = Query(None),
    limit: int = Query(1000, ge=1, le=5000),
    offset: int = Query(0, ge=0)
):
    """查询GIS要素（支持空间范围过滤）"""
    if get_db is None:
        raise HTTPException(status_code=500, detail="数据库模块未正确加载")

    db = get_db()

    # 检查数据集是否存在
    info = db.get_dataset_info(dataset_id)
    if not info:
        raise HTTPException(status_code=404, detail="数据集不存在")

    # 如果提供了空间范围，使用空间查询
    if all(v is not None for v in [min_lng, min_lat, max_lng, max_lat]):
        if min_lng >= max_lng or min_lat >= max_lat:
            raise HTTPException(status_code=400, detail="空间范围参数无效")

        features = db.query_by_bbox(dataset_id, min_lng, min_lat, max_lng, max_lat, limit, offset)
    else:
        # 如果没有空间范围，按图层查询（用于图层预览）
        if layer_name:
            features = db.query_by_layer(dataset_id, layer_name, limit)
        else:
            # 默认返回前limit个要素（用于测试）
            # 实际应该要求必须提供过滤条件
            raise HTTPException(status_code=400, detail="请提供空间范围或图层名称")

    return {
        "code": 200,
        "data": features,
        "pagination": {
            "limit": limit,
            "offset": offset,
            "total": len(features)  # 注意：这里不是总数，只是当前返回的数量
        }
    }


@app.delete("/gis/dataset/{dataset_id}")
async def delete_dataset(dataset_id: str):
    """删除数据集及其所有要素"""
    if get_db is None:
        raise HTTPException(status_code=500, detail="数据库模块未正确加载")

    db = get_db()

    # 检查数据集是否存在
    info = db.get_dataset_info(dataset_id)
    if not info:
        raise HTTPException(status_code=404, detail="数据集不存在")

    db.delete_dataset(dataset_id)

    return {
        "code": 200,
        "message": f"数据集 {dataset_id} 已删除"
    }


@app.post("/gis/{dataset_id}/generate-topology")
async def generate_topology_from_gis(dataset_id: str, name: str = Query(None, description="生成的拓扑数据集名称")):
    """从GIS数据集生成拓扑数据（节点和边）"""
    if get_db is None:
        raise HTTPException(status_code=500, detail="数据库模块未正确加载")

    db = get_db()

    # 检查数据集是否存在
    info = db.get_dataset_info(dataset_id)
    if not info:
        raise HTTPException(status_code=404, detail="GIS数据集不存在")

    # 获取GIS要素
    features = db.get_all_features(dataset_id)
    if not features:
        raise HTTPException(status_code=400, detail="GIS数据集为空")

    # 分类要素：节点（点）和边（线）
    nodes = []      # 点要素
    lines = []      # 线要素
    for feat in features:
        geom_type = feat.get("geom_type")
        if geom_type == "Point":
            nodes.append(feat)
        elif geom_type == "LineString":
            lines.append(feat)
        # 忽略Polygon等其他类型

    if len(nodes) == 0 and len(lines) == 0:
        raise HTTPException(status_code=400, detail="数据集中没有点或线要素")

    # 生成拓扑节点
    topology_nodes = []
    node_id_map = {}  # 映射：要素ID -> 拓扑节点ID
    for i, node_feat in enumerate(nodes):
        props = json.loads(node_feat.get("properties", "{}"))
        layer_name = node_feat.get("layer_name", "")
        # 从WKB解析坐标（简化处理）
        geometry = node_feat.get("geometry")
        # 尝试解析坐标（实际应使用WKB解析，这里简化）
        # 从geometry字段提取坐标（如果是WKB格式，需要解析；这里假设是JSON）
        try:
            if isinstance(geometry, bytes):
                # 可能是WKB，尝试解码
                import struct
                # 简化：假设是点，直接读取double
                if len(geometry) >= 16:
                    # 尝试解析为两个double
                    lng, lat = struct.unpack('dd', geometry[:16])
                else:
                    # 回退到边界框中心
                    lng = (node_feat.get("bbox_min_x", 0) + node_feat.get("bbox_max_x", 0)) / 2
                    lat = (node_feat.get("bbox_min_y", 0) + node_feat.get("bbox_max_y", 0)) / 2
            else:
                # 可能是JSON字符串
                geom_data = json.loads(geometry.decode('utf-8') if isinstance(geometry, bytes) else geometry)
                coords = geom_data.get("coordinates", [0, 0])
                lng, lat = coords[0], coords[1]
        except Exception as e:
            print(f"解析节点坐标失败: {e}")
            # 使用边界框中心
            lng = (node_feat.get("bbox_min_x", 0) + node_feat.get("bbox_max_x", 0)) / 2
            lat = (node_feat.get("bbox_min_y", 0) + node_feat.get("bbox_max_y", 0)) / 2

        node_id = f"node_{i+1}"
        node_id_map[node_feat.get("id")] = node_id

        # 根据图层名称确定节点类型
        node_type = "unknown"
        if "变电" in layer_name:
            node_type = "substation"
        elif "电厂" in layer_name:
            node_type = "power_plant"
        elif "杆塔" in layer_name:
            node_type = "tower"
        elif "变压" in layer_name:
            node_type = "transformer"

        topology_nodes.append({
            "node_id": node_id,
            "name": props.get("device_name", f"{layer_name}_{i+1}"),
            "node_type": node_type,
            "lng": lng,
            "lat": lat,
            "layer_name": layer_name,
            "properties": props
        })

    # 生成拓扑边（连接最近的点）
    topology_edges = []
    for i, line_feat in enumerate(lines):
        props = json.loads(line_feat.get("properties", "{}"))
        layer_name = line_feat.get("layer_name", "")

        # 解析线坐标（简化）
        try:
            geometry = line_feat.get("geometry")
            if isinstance(geometry, bytes):
                # 尝试解析线坐标（复杂，这里简化）
                # 使用边界框中心作为线的起点和终点（实际应解析WKB）
                start_lng = line_feat.get("bbox_min_x", 0)
                start_lat = line_feat.get("bbox_min_y", 0)
                end_lng = line_feat.get("bbox_max_x", 0)
                end_lat = line_feat.get("bbox_max_y", 0)
                # 简单处理：取边界框的两个对角点
                coords = [[start_lng, start_lat], [end_lng, end_lat]]
            else:
                geom_data = json.loads(geometry.decode('utf-8') if isinstance(geometry, bytes) else geometry)
                coords = geom_data.get("coordinates", [])
        except Exception as e:
            print(f"解析线坐标失败: {e}")
            continue

        if len(coords) < 2:
            continue

        # 找到线的起点和终点最近的节点
        start_coord = coords[0]
        end_coord = coords[-1]

        def find_nearest_node(coord):
            min_dist = float('inf')
            nearest_node_id = None
            for node in topology_nodes:
                dist = (node["lng"] - coord[0])**2 + (node["lat"] - coord[1])**2
                if dist < min_dist:
                    min_dist = dist
                    nearest_node_id = node["node_id"]
            return nearest_node_id

        source_id = find_nearest_node(start_coord)
        target_id = find_nearest_node(end_coord)

        if source_id and target_id and source_id != target_id:
            # 根据图层名称确定线类型
            line_type = "unknown"
            if "输电" in layer_name:
                line_type = "transmission"
            elif "配电" in layer_name:
                line_type = "distribution"
            elif "电缆" in layer_name:
                line_type = "cable"

            topology_edges.append({
                "edge_id": f"edge_{i+1}",
                "source": source_id,
                "target": target_id,
                "line_type": line_type,
                "coords": coords,
                "layer_name": layer_name,
                "properties": props
            })

    # 创建拓扑数据集
    if get_topology_db() is None:
        raise HTTPException(status_code=500, detail="拓扑数据库模块未正确加载")

    topology_db = get_topology_db()

    # 生成数据集名称
    if name is None:
        name = f"拓扑生成_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    # 创建拓扑数据集
    new_dataset_id = topology_db.create_dataset(name=name, description=f"从GIS数据集 {dataset_id} 生成")

    # 插入节点
    node_count = 0
    for node in topology_nodes:
        try:
            # 构建节点记录（匹配拓扑数据库的期望格式）
            node_record = {
                "node_id": node["node_id"],
                "name": node["name"],
                "node_type": node["node_type"],
                "lng": node["lng"],
                "lat": node["lat"],
                "geometry_wkt": f"POINT({node['lng']} {node['lat']})"
            }
            topology_db.insert_node(new_dataset_id, node_record)
            node_count += 1
        except Exception as e:
            print(f"插入节点失败: {e}")
            continue

    # 插入边
    edge_count = 0
    for edge in topology_edges:
        try:
            # 构建边记录
            edge_record = {
                "edge_id": edge["edge_id"],
                "source": edge["source"],
                "target": edge["target"],
                "line_type": edge["line_type"],
                "coords": edge["coords"],
                "geometry_wkt": f"LINESTRING({', '.join([f'{c[0]} {c[1]}' for c in edge['coords']])})",
                "source_lng": edge["coords"][0][0],
                "source_lat": edge["coords"][0][1],
                "target_lng": edge["coords"][-1][0],
                "target_lat": edge["coords"][-1][1],
                "bbox_min_x": min(c[0] for c in edge["coords"]),
                "bbox_min_y": min(c[1] for c in edge["coords"]),
                "bbox_max_x": max(c[0] for c in edge["coords"]),
                "bbox_max_y": max(c[1] for c in edge["coords"])
            }
            topology_db.insert_edge(new_dataset_id, edge_record)
            edge_count += 1
        except Exception as e:
            print(f"插入边失败: {e}")
            continue

    # 更新数据集统计信息
    if node_count > 0 or edge_count > 0:
        # 计算边界框
        all_lngs = [node["lng"] for node in topology_nodes]
        all_lats = [node["lat"] for node in topology_nodes]
        for edge in topology_edges:
            for coord in edge["coords"]:
                all_lngs.append(coord[0])
                all_lats.append(coord[1])

        if all_lngs and all_lats:
            bbox_min_x = min(all_lngs)
            bbox_min_y = min(all_lats)
            bbox_max_x = max(all_lngs)
            bbox_max_y = max(all_lats)
            topology_db.update_dataset_stats(new_dataset_id, node_count, edge_count,
                                           (bbox_min_x, bbox_min_y, bbox_max_x, bbox_max_y))

    return {
        "code": 200,
        "message": "拓扑数据生成成功",
        "gis_dataset_id": dataset_id,
        "topology_dataset_id": new_dataset_id,
        "name": name,
        "summary": {
            "node_count": node_count,
            "edge_count": edge_count,
            "generated_from": f"{len(nodes)}个点要素，{len(lines)}个线要素"
        }
    }


# =============================================================================
# 拓扑图：CSV 解析与按范围返回
# =============================================================================
def read_csv_auto(path):
    import pandas as pd

    encodings = ["utf-8-sig", "utf-8", "gbk"]
    last_err = None

    for enc in encodings:
        try:
            return pd.read_csv(
                path,
                encoding=enc,
                dtype=str,
                low_memory=False,
                keep_default_na=False
            )
        except Exception as e:
            last_err = e

    raise last_err


def normalize_columns(df):
    df.columns = [str(c).strip().lower() for c in df.columns]
    return df


def ensure_required_columns(df, required_cols, table_name: str):
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"{table_name} 缺少必要字段: {', '.join(missing)}"
        )


def build_node_record(row, coord):
    lng, lat = coord
    return {
        "id": normalize_text(row.get("node_id")),
        "node_id": normalize_text(row.get("node_id")),
        "name": normalize_text(row.get("name")),
        "node_type": normalize_text(row.get("node_type")),
        "type_weight": try_float(row.get("type_weight")),
        "voltage_kv": try_float(row.get("voltage_kv")),
        "voltage_list": normalize_text(row.get("voltage_list")),
        "frequency_hz": try_float(row.get("frequency_hz")),
        "capacity_mw": try_float(row.get("capacity_mw")),
        "rating_mva": try_float(row.get("rating_mva")),
        "plant_outp": safe_value(row.get("plant_outp")),
        "aparea": safe_value(row.get("aparea")),
        "plant_meth": safe_value(row.get("plant_meth")),
        "intrinsic_score": try_float(row.get("intrinsic_score")),
        "raw_attrs": safe_value(row.get("raw_attrs")),
        "_endpoint_key": safe_value(row.get("_endpoint_key")),
        "geometry_wkt": safe_value(row.get("geometry_wkt")),
        "lng": lng,
        "lat": lat,
    }


def build_edge_record(row, coords, edge_index: int, source_coord, target_coord):
    xs = [pt[0] for pt in coords]
    ys = [pt[1] for pt in coords]

    edge_id = f"edge_{edge_index + 1}"
    return {
        "edge_id": edge_id,
        "source": normalize_text(row.get("source")),
        "target": normalize_text(row.get("target")),
        "line_type": normalize_text(row.get("line_type")),
        "physical_length_m": try_float(row.get("physical_length_m")),
        "length_m": try_float(row.get("length_m")),
        "weight_factor": try_float(row.get("weight_factor")),
        "voltage_kv": try_float(row.get("voltage_kv")),
        "frequency_hz": try_float(row.get("frequency_hz")),
        "raw_attrs": safe_value(row.get("raw_attrs")),
        "match_method": safe_value(row.get("match_method")),
        "endpoint_snap_m": try_float(row.get("endpoint_snap_m")),
        "start_distance_m": try_float(row.get("start_distance_m")),
        "end_distance_m": try_float(row.get("end_distance_m")),
        "attach_max_m": try_float(row.get("attach_max_m")),
        "radius_m": try_float(row.get("radius_m")),
        "compat": safe_value(row.get("compat")),
        "geometry_wkt": safe_value(row.get("geometry_wkt")),
        "coords": coords,
        "bbox": [min(xs), min(ys), max(xs), max(ys)],
        "source_coord": [source_coord[0], source_coord[1]],
        "target_coord": [target_coord[0], target_coord[1]],
    }


def compute_nodes_bbox(nodes):
    if not nodes:
        return None

    xs = [item["lng"] for item in nodes]
    ys = [item["lat"] for item in nodes]
    return {
        "min_lng": min(xs),
        "min_lat": min(ys),
        "max_lng": max(xs),
        "max_lat": max(ys),
    }


def build_topology_dataset(nodes_df, edges_df):
    ensure_required_columns(nodes_df, ["node_id", "node_type", "geometry_wkt"], "nodes.csv")
    ensure_required_columns(edges_df, ["source", "target", "line_type"], "edges.csv")

    nodes = []
    edges = []
    node_coord_map = {}
    skipped_nodes = 0
    skipped_edges = 0

    for _, row in nodes_df.iterrows():
        node_id = normalize_text(row.get("node_id"))
        geometry_wkt = normalize_text(row.get("geometry_wkt"))
        coord = parse_point_wkt(geometry_wkt)

        if not node_id or coord is None:
            skipped_nodes += 1
            continue

        node_coord_map[node_id] = coord
        nodes.append(build_node_record(row, coord))

    # 调试输出：打印前5个节点的坐标样本，确认转换为经纬度
    print("sample node coords:", [
        (n["node_id"], n["lng"], n["lat"])
        for n in nodes[:5]
    ])

    for idx, row in edges_df.iterrows():
        source = normalize_text(row.get("source"))
        target = normalize_text(row.get("target"))

        if not source or not target:
            skipped_edges += 1
            continue

        s_coord = node_coord_map.get(source)
        t_coord = node_coord_map.get(target)

        if not s_coord or not t_coord:
            skipped_edges += 1
            continue

        edge_wkt = normalize_text(row.get("geometry_wkt")) if "geometry_wkt" in row.index else None
        line_coords = parse_linestring_wkt(edge_wkt) if edge_wkt else None

        if not line_coords:
            line_coords = [
                [s_coord[0], s_coord[1]],
                [t_coord[0], t_coord[1]],
            ]

        edges.append(build_edge_record(row, line_coords, idx, s_coord, t_coord))

    summary = {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "skipped_nodes": skipped_nodes,
        "skipped_edges": skipped_edges,
    }

    return {
        "nodes": nodes,
        "edges": edges,
        "node_coord_map": node_coord_map,
        "bbox": compute_nodes_bbox(nodes),
        "summary": summary,
        "meta": {
            "nodes_columns": list(nodes_df.columns),
            "edges_columns": list(edges_df.columns),
        },
    }


def bounds_intersects(
    bbox1_min_lng, bbox1_min_lat, bbox1_max_lng, bbox1_max_lat,
    bbox2_min_lng, bbox2_min_lat, bbox2_max_lng, bbox2_max_lat
):
    if bbox1_max_lng < bbox2_min_lng or bbox1_min_lng > bbox2_max_lng:
        return False
    if bbox1_max_lat < bbox2_min_lat or bbox1_min_lat > bbox2_max_lat:
        return False
    return True


def node_in_bounds(node, min_lng, min_lat, max_lng, max_lat):
    return min_lng <= node["lng"] <= max_lng and min_lat <= node["lat"] <= max_lat


def get_grid_size(zoom: int) -> float:
    if zoom <= 5:
        return 1.2
    if zoom <= 6:
        return 0.8
    if zoom <= 7:
        return 0.45
    if zoom <= 8:
        return 0.22
    if zoom <= 9:
        return 0.12
    return 0.0


def node_record_to_feature(node):
    return {
        "type": "Feature",
        "properties": {
            "id": node.get("id"),
            "node_id": node.get("node_id"),
            "name": node.get("name"),
            "nodeType": node.get("node_type"),
            "node_type": node.get("node_type"),
            "type_weight": node.get("type_weight"),
            "voltage": node.get("voltage_kv"),
            "voltage_kv": node.get("voltage_kv"),
            "voltage_list": node.get("voltage_list"),
            "frequency_hz": node.get("frequency_hz"),
            "capacity_mw": node.get("capacity_mw"),
            "rating_mva": node.get("rating_mva"),
            "plant_outp": node.get("plant_outp"),
            "aparea": node.get("aparea"),
            "plant_meth": node.get("plant_meth"),
            "intrinsic_score": node.get("intrinsic_score"),
            "raw_attrs": node.get("raw_attrs"),
            "_endpoint_key": node.get("_endpoint_key"),
            "geometry_wkt": node.get("geometry_wkt"),
            "is_cluster": False,
        },
        "geometry": {
            "type": "Point",
            "coordinates": [node["lng"], node["lat"]],
        }
    }


def cluster_nodes(nodes, zoom: int):
    grid_size = get_grid_size(zoom)
    if grid_size <= 0:
        return [node_record_to_feature(node) for node in nodes]

    buckets: Dict[Tuple[int, int], Dict[str, Any]] = {}

    for node in nodes:
        gx = int(math.floor(node["lng"] / grid_size))
        gy = int(math.floor(node["lat"] / grid_size))
        key = (gx, gy)

        if key not in buckets:
            buckets[key] = {
                "count": 0,
                "sum_lng": 0.0,
                "sum_lat": 0.0,
                "sample_name": node.get("name"),
                "sample_type": node.get("node_type"),
                "max_voltage_kv": node.get("voltage_kv"),
            }

        bucket = buckets[key]
        bucket["count"] += 1
        bucket["sum_lng"] += node["lng"]
        bucket["sum_lat"] += node["lat"]

        node_voltage = node.get("voltage_kv")
        max_voltage = bucket.get("max_voltage_kv")
        if node_voltage is not None and (max_voltage is None or node_voltage > max_voltage):
            bucket["max_voltage_kv"] = node_voltage

    features = []
    for key, bucket in buckets.items():
        count = bucket["count"]
        center_lng = bucket["sum_lng"] / count
        center_lat = bucket["sum_lat"] / count

        if count == 1:
            matched = None
            for node in nodes:
                if abs(node["lng"] - center_lng) < 1e-12 and abs(node["lat"] - center_lat) < 1e-12:
                    matched = node
                    break
            if matched:
                features.append(node_record_to_feature(matched))
                continue

        features.append({
            "type": "Feature",
            "properties": {
                "id": f"cluster_{key[0]}_{key[1]}",
                "node_id": None,
                "name": bucket.get("sample_name") or "聚合节点",
                "nodeType": bucket.get("sample_type"),
                "node_type": bucket.get("sample_type"),
                "count": count,
                "cluster_count": count,
                "is_cluster": True,
                "max_voltage_kv": bucket.get("max_voltage_kv"),
            },
            "geometry": {
                "type": "Point",
                "coordinates": [center_lng, center_lat],
            }
        })

    return features


def edge_record_to_feature(edge):
    return {
        "type": "Feature",
        "properties": {
            "edgeId": edge.get("edge_id"),
            "edge_id": edge.get("edge_id"),
            "source": edge.get("source"),
            "target": edge.get("target"),
            "lineType": edge.get("line_type"),
            "line_type": edge.get("line_type"),
            "physical_length_m": edge.get("physical_length_m"),
            "length": edge.get("length_m"),
            "length_m": edge.get("length_m"),
            "weight_factor": edge.get("weight_factor"),
            "voltage": edge.get("voltage_kv"),
            "voltage_kv": edge.get("voltage_kv"),
            "frequency_hz": edge.get("frequency_hz"),
            "raw_attrs": edge.get("raw_attrs"),
            "match_method": edge.get("match_method"),
            "endpoint_snap_m": edge.get("endpoint_snap_m"),
            "start_distance_m": edge.get("start_distance_m"),
            "end_distance_m": edge.get("end_distance_m"),
            "attach_max_m": edge.get("attach_max_m"),
            "radius_m": edge.get("radius_m"),
            "compat": edge.get("compat"),
            "is_cluster": False,
        },
        "geometry": {
            "type": "LineString",
            "coordinates": edge.get("coords", []),
        }
    }


def generate_dataset_name(nodes_filename: str, edges_filename: str, node_count: int, edge_count: int) -> str:
    """生成数据集默认名称"""
    # 提取基础文件名（去除路径和扩展名）
    import os
    base_name = os.path.basename(nodes_filename).replace('.csv', '')
    date_str = datetime.now().strftime('%Y%m%d')
    return f"{base_name}_{date_str}_{node_count}节点_{edge_count}边"


@app.post("/topology/upload-csv")
async def upload_csv(
    nodes_file: UploadFile = File(...),
    edges_file: UploadFile = File(...),
    name: str = Query(None, description="可选的数据集名称，不提供则自动生成")
):
    """上传CSV文件并存储到数据库，返回dataset_id用于后续查询"""
    if get_topology_db() is None:
        raise HTTPException(status_code=500, detail="拓扑数据库模块未正确加载")

    n_path = None
    e_path = None

    try:
        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
            f.write(await nodes_file.read())
            n_path = f.name

        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
            f.write(await edges_file.read())
            e_path = f.name

        nodes_df = normalize_columns(read_csv_auto(n_path))
        edges_df = normalize_columns(read_csv_auto(e_path))

        # 构建拓扑数据集（内存结构）
        dataset = build_topology_dataset(nodes_df, edges_df)

        # 生成数据集名称
        if name is None:
            name = generate_dataset_name(nodes_file.filename, edges_file.filename,
                                        dataset["summary"]["node_count"],
                                        dataset["summary"]["edge_count"])

        # 创建数据集
        db = get_topology_db()
        dataset_id = db.create_dataset(name=name, description=f"拓扑数据集: {nodes_file.filename}, {edges_file.filename}")

        # 批量插入节点
        node_count = 0
        for node in dataset["nodes"]:
            try:
                db.insert_node(dataset_id, node)
                node_count += 1
            except Exception as e:
                print(f"插入节点失败: {e}")
                continue

        # 批量插入边
        edge_count = 0
        for edge in dataset["edges"]:
            try:
                db.insert_edge(dataset_id, edge)
                edge_count += 1
            except Exception as e:
                print(f"插入边失败: {e}")
                continue

        # 更新数据集统计信息
        bbox = dataset["bbox"]
        if bbox:
            db.update_dataset_stats(dataset_id, node_count, edge_count,
                                  (bbox["min_lng"], bbox["min_lat"], bbox["max_lng"], bbox["max_lat"]))

        # 也更新内存缓存（向后兼容）
        TOPOLOGY_CACHE["loaded"] = True
        TOPOLOGY_CACHE["loaded_at"] = int(time.time())
        TOPOLOGY_CACHE["nodes"] = dataset["nodes"]
        TOPOLOGY_CACHE["edges"] = dataset["edges"]
        TOPOLOGY_CACHE["node_coord_map"] = dataset["node_coord_map"]
        TOPOLOGY_CACHE["bbox"] = dataset["bbox"]
        TOPOLOGY_CACHE["summary"] = dataset["summary"]
        TOPOLOGY_CACHE["meta"] = dataset["meta"]

        return {
            "code": 200,
            "message": "拓扑数据已成功导入数据库",
            "dataset_id": dataset_id,
            "name": name,
            "summary": {
                "node_count": node_count,
                "edge_count": edge_count,
                "total": node_count + edge_count
            },
            "bbox": dataset["bbox"] if dataset["bbox"] else None,
            "meta": {
                "loaded_at": TOPOLOGY_CACHE["loaded_at"],
                "nodes_columns": dataset["meta"]["nodes_columns"],
                "edges_columns": dataset["meta"]["edges_columns"],
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"拓扑构建失败: {str(e)}")
    finally:
        if n_path and os.path.exists(n_path):
            os.unlink(n_path)
        if e_path and os.path.exists(e_path):
            os.unlink(e_path)


@app.get("/topology/summary")
async def topology_summary(dataset_id: str = Query(None, description="数据集ID，不提供则返回内存缓存数据")):
    """获取拓扑数据集摘要信息"""
    if dataset_id:
        # 从数据库查询
        if get_topology_db() is None:
            raise HTTPException(status_code=500, detail="拓扑数据库模块未正确加载")

        db = get_topology_db()
        info = db.get_dataset_info(dataset_id)
        if not info:
            raise HTTPException(status_code=404, detail="数据集不存在")

        stats = db.get_dataset_stats(dataset_id)

        return {
            "code": 200,
            "dataset_id": dataset_id,
            "dataset_info": info,
            "summary": stats,
            "from_database": True
        }
    else:
        # 从内存缓存返回（向后兼容）
        if not TOPOLOGY_CACHE["loaded"]:
            raise HTTPException(status_code=400, detail="请先上传 nodes.csv 和 edges.csv")

        return {
            "code": 200,
            "summary": TOPOLOGY_CACHE["summary"],
            "bbox": TOPOLOGY_CACHE["bbox"],
            "meta": {
                "loaded_at": TOPOLOGY_CACHE["loaded_at"],
                **TOPOLOGY_CACHE["meta"],
            },
            "from_database": False
        }


@app.get("/topology/datasets")
async def list_topology_datasets():
    """列出所有拓扑数据集"""
    if get_topology_db() is None:
        raise HTTPException(status_code=500, detail="拓扑数据库模块未正确加载")

    db = get_topology_db()
    datasets = db.list_datasets()

    return {
        "code": 200,
        "data": datasets
    }


def query_topology_from_database(dataset_id: str, min_lng: float, min_lat: float,
                                 max_lng: float, max_lat: float, zoom: int,
                                 include_edges: bool, edge_limit: int):
    """从数据库查询拓扑数据"""
    if get_topology_db() is None:
        raise HTTPException(status_code=500, detail="拓扑数据库模块未正确加载")

    db = get_topology_db()

    # 查询节点
    db_nodes = db.query_nodes_by_bbox(dataset_id, min_lng, min_lat, max_lng, max_lat, limit=10000)
    # 转换为前端需要的格式
    nodes = []
    for db_node in db_nodes:
        nodes.append({
            "id": db_node.get("node_id"),
            "node_id": db_node.get("node_id"),
            "name": db_node.get("name"),
            "node_type": db_node.get("node_type"),
            "type_weight": db_node.get("type_weight"),
            "voltage_kv": db_node.get("voltage_kv"),
            "voltage_list": db_node.get("voltage_list"),
            "frequency_hz": db_node.get("frequency_hz"),
            "capacity_mw": db_node.get("capacity_mw"),
            "rating_mva": db_node.get("rating_mva"),
            "plant_outp": db_node.get("plant_outp"),
            "aparea": db_node.get("aparea"),
            "plant_meth": db_node.get("plant_meth"),
            "intrinsic_score": db_node.get("intrinsic_score"),
            "raw_attrs": db_node.get("raw_attrs"),
            "_endpoint_key": db_node.get("_endpoint_key"),
            "geometry_wkt": db_node.get("geometry_wkt"),
            "lng": db_node.get("lng"),
            "lat": db_node.get("lat"),
        })

    visible_nodes = [
        node for node in nodes
        if node_in_bounds(node, min_lng, min_lat, max_lng, max_lat)
    ]

    node_features = cluster_nodes(visible_nodes, zoom)

    edge_features = []
    skipped_edges_by_limit = 0

    if include_edges and zoom >= 8:
        # 查询边
        db_edges = db.query_edges_by_bbox(dataset_id, min_lng, min_lat, max_lng, max_lat, limit=edge_limit)
        for db_edge in db_edges:
            edge_features.append(edge_record_to_feature({
                "edge_id": db_edge.get("edge_id"),
                "source": db_edge.get("source"),
                "target": db_edge.get("target"),
                "line_type": db_edge.get("line_type"),
                "physical_length_m": db_edge.get("physical_length_m"),
                "length_m": db_edge.get("length_m"),
                "weight_factor": db_edge.get("weight_factor"),
                "voltage_kv": db_edge.get("voltage_kv"),
                "frequency_hz": db_edge.get("frequency_hz"),
                "raw_attrs": db_edge.get("raw_attrs"),
                "match_method": db_edge.get("match_method"),
                "endpoint_snap_m": db_edge.get("endpoint_snap_m"),
                "start_distance_m": db_edge.get("start_distance_m"),
                "end_distance_m": db_edge.get("end_distance_m"),
                "attach_max_m": db_edge.get("attach_max_m"),
                "radius_m": db_edge.get("radius_m"),
                "compat": db_edge.get("compat"),
                "geometry_wkt": db_edge.get("geometry_wkt"),
                "coords": db_edge.get("coords", []),
                "bbox": db_edge.get("bbox", [0, 0, 0, 0]),
            }))
            if len(edge_features) >= edge_limit:
                skipped_edges_by_limit += 1
                break

    # 获取数据集统计信息
    stats = db.get_dataset_stats(dataset_id)

    return {
        "nodes": node_features,
        "edges": edge_features,
        "skipped_edges_by_limit": skipped_edges_by_limit,
        "raw_node_count": len(visible_nodes),
        "render_node_count": len(node_features),
        "render_edge_count": len(edge_features),
        "clustered": zoom <= 9,
        "dataset_stats": stats
    }


@app.get("/topology/range")
async def topology_range(
    dataset_id: str = Query(None, description="数据集ID，不提供则使用内存缓存"),
    min_lng: float = Query(...),
    min_lat: float = Query(...),
    max_lng: float = Query(...),
    max_lat: float = Query(...),
    zoom: int = Query(10),
    include_edges: bool = Query(True),
    edge_limit: int = Query(3000, ge=100, le=20000),
):
    if min_lng >= max_lng or min_lat >= max_lat:
        raise HTTPException(status_code=400, detail="范围参数无效")

    if dataset_id:
        # 从数据库查询
        try:
            result = query_topology_from_database(dataset_id, min_lng, min_lat, max_lng, max_lat,
                                                 zoom, include_edges, edge_limit)

            return {
                "code": 200,
                "data": {
                    "nodes": result["nodes"],
                    "edges": result["edges"],
                },
                "range": {
                    "min_lng": min_lng,
                    "min_lat": min_lat,
                    "max_lng": max_lng,
                    "max_lat": max_lat,
                    "zoom": zoom,
                },
                "summary": result["dataset_stats"],
                "viewport_stats": {
                    "raw_node_count": result["raw_node_count"],
                    "render_node_count": result["render_node_count"],
                    "render_edge_count": result["render_edge_count"],
                    "clustered": result["clustered"],
                    "skipped_edges_by_limit": result["skipped_edges_by_limit"],
                },
                "from_database": True
            }
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"数据库查询失败: {str(e)}")
    else:
        # 从内存缓存查询（向后兼容）
        if not TOPOLOGY_CACHE["loaded"]:
            raise HTTPException(status_code=400, detail="请先上传 nodes.csv 和 edges.csv")

        visible_nodes = [
            node for node in TOPOLOGY_CACHE["nodes"]
            if node_in_bounds(node, min_lng, min_lat, max_lng, max_lat)
        ]

        node_features = cluster_nodes(visible_nodes, zoom)

        edge_features = []
        skipped_edges_by_limit = 0

        if include_edges and zoom >= 8:
            for edge in TOPOLOGY_CACHE["edges"]:
                bbox = edge["bbox"]
                if not bounds_intersects(
                    bbox[0], bbox[1], bbox[2], bbox[3],
                    min_lng, min_lat, max_lng, max_lat
                ):
                    continue

                edge_features.append(edge_record_to_feature(edge))
                if len(edge_features) >= edge_limit:
                    skipped_edges_by_limit += 1
                    break

        return {
            "code": 200,
            "data": {
                "nodes": node_features,
                "edges": edge_features,
            },
            "range": {
                "min_lng": min_lng,
                "min_lat": min_lat,
                "max_lng": max_lng,
                "max_lat": max_lat,
                "zoom": zoom,
            },
            "summary": TOPOLOGY_CACHE["summary"],
            "viewport_stats": {
                "raw_node_count": len(visible_nodes),
                "render_node_count": len(node_features),
                "render_edge_count": len(edge_features),
                "clustered": zoom <= 9,
                "skipped_edges_by_limit": skipped_edges_by_limit,
            },
            "from_database": False
        }


@app.delete("/topology/dataset/{dataset_id}")
async def delete_topology_dataset(dataset_id: str):
    """删除拓扑数据集及其所有节点和边"""
    if get_topology_db() is None:
        raise HTTPException(status_code=500, detail="拓扑数据库模块未正确加载")

    db = get_topology_db()

    # 检查数据集是否存在
    info = db.get_dataset_info(dataset_id)
    if not info:
        raise HTTPException(status_code=404, detail="数据集不存在")

    db.delete_dataset(dataset_id)

    return {
        "code": 200,
        "message": f"拓扑数据集 {dataset_id} 已删除"
    }


@app.put("/topology/dataset/{dataset_id}")
async def update_topology_dataset(
    dataset_id: str,
    name: str = Query(None, description="新的数据集名称"),
    description: str = Query(None, description="新的数据集描述")
):
    """更新拓扑数据集的元数据"""
    if get_topology_db() is None:
        raise HTTPException(status_code=500, detail="拓扑数据库模块未正确加载")

    db = get_topology_db()

    # 检查数据集是否存在
    info = db.get_dataset_info(dataset_id)
    if not info:
        raise HTTPException(status_code=404, detail="数据集不存在")

    # 构建更新语句
    updates = []
    params = []
    if name is not None:
        updates.append("name = ?")
        params.append(name)
    if description is not None:
        updates.append("description = ?")
        params.append(description)

    if not updates:
        raise HTTPException(status_code=400, detail="至少提供一个更新字段（name或description）")

    params.append(dataset_id)
    query = f"UPDATE datasets SET {', '.join(updates)} WHERE dataset_id = ? AND data_type = 'topology'"

    db.conn.execute(query, params)
    db.conn.commit()

    return {
        "code": 200,
        "message": f"数据集 {dataset_id} 已更新",
        "updated_fields": [update.split()[0] for update in updates]
    }


@app.post("/topology/migrate-cache")
async def migrate_cache_to_db(name: str = Query("迁移的数据集", description="迁移后的数据集名称")):
    """将当前内存中的TOPOLOGY_CACHE数据保存到数据库"""
    if not TOPOLOGY_CACHE["loaded"]:
        raise HTTPException(status_code=400, detail="内存中没有拓扑数据")

    if get_topology_db() is None:
        raise HTTPException(status_code=500, detail="拓扑数据库模块未正确加载")

    try:
        db = get_topology_db()

        # 创建新数据集
        dataset_id = db.create_dataset(name=name, description="从内存缓存迁移")

        # 插入节点
        node_count = 0
        for node in TOPOLOGY_CACHE["nodes"]:
            try:
                db.insert_node(dataset_id, node)
                node_count += 1
            except Exception as e:
                print(f"迁移节点失败: {e}")
                continue

        # 插入边
        edge_count = 0
        for edge in TOPOLOGY_CACHE["edges"]:
            try:
                db.insert_edge(dataset_id, edge)
                edge_count += 1
            except Exception as e:
                print(f"迁移边失败: {e}")
                continue

        # 更新数据集统计信息
        bbox = TOPOLOGY_CACHE["bbox"]
        if bbox:
            db.update_dataset_stats(dataset_id, node_count, edge_count,
                                  (bbox["min_lng"], bbox["min_lat"], bbox["max_lng"], bbox["max_lat"]))

        return {
            "code": 200,
            "message": "内存缓存数据已成功迁移到数据库",
            "dataset_id": dataset_id,
            "name": name,
            "summary": {
                "node_count": node_count,
                "edge_count": edge_count,
                "total": node_count + edge_count
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"迁移失败: {str(e)}")


# =============================================================================
# 算法分析端点
# =============================================================================

@app.post("/topology/analysis/stfrank")
async def analyze_domirank(
    dataset_id: str = Query(..., description="拓扑数据集ID"),
    analytical: bool = Query(True, description="是否使用解析方法"),
    sigma: float = Query(-1.0, description="sigma参数，-1表示自动计算最优值"),
    dt: float = Query(0.1, description="步长（非解析方法用）"),
    epsilon: float = Query(1e-5, description="收敛精度"),
    max_iter: int = Query(1000, description="最大迭代次数"),
    check_step: int = Query(10, description="检查收敛的步长间隔"),
    use_semantic: bool = Query(False, description="是否启用语义加权融合（电压等级、设备类型等）"),
    alpha: float = Query(0.3, description="语义影响系数（0-1，仅use_semantic=true时生效）")
):
    """执行DomiRank关键节点识别算法"""
    if not ALGORITHMS_AVAILABLE:
        raise HTTPException(status_code=500, detail="算法模块未正确加载")

    if get_topology_db() is None:
        raise HTTPException(status_code=500, detail="拓扑数据库模块未正确加载")

    try:
        # 检查缓存（加入语义参数）
        cache_params = {
            "analytical": analytical,
            "sigma": sigma,
            "dt": dt,
            "epsilon": epsilon,
            "max_iter": max_iter,
            "check_step": check_step,
            "use_semantic": use_semantic,
            "alpha": alpha if use_semantic else 0.0
        }

        # 尝试从缓存获取结果（优先使用多级缓存）
        cached_result = None

        if CACHE_MANAGER_AVAILABLE and get_cache_manager is not None:
            try:
                cache_manager = get_cache_manager()
                cached_result = cache_manager.get(dataset_id, "stfrank", cache_params)
                if cached_result:
                    print(f"[Cache] 多级缓存命中: {dataset_id}")
            except Exception as e:
                print(f"[Cache] 多级缓存获取失败，回退到旧缓存: {e}")

        # 如果多级缓存未命中，尝试旧缓存
        if not cached_result and ALGORITHMS_AVAILABLE:
            try:
                cache = get_cache()
                cached_result = cache.get(dataset_id, "stfrank", cache_params)
                if cached_result:
                    print(f"[Cache] 旧缓存命中: {dataset_id}")
            except Exception as e:
                print(f"[Cache] 旧缓存获取失败: {e}")
        if cached_result:
            # 构建响应
            response = {
                "code": 200,
                "message": "DomiRank分析结果（来自缓存）",
                "data": cached_result
            }

            # 如果网络规模较大且异步任务可用，添加使用建议
            if CELERY_AVAILABLE and cached_result.get("statistics", {}).get("node_count", 0) > 50000:
                response["suggestion"] = {
                    "message": "检测到大规模网络，建议使用异步分析以避免超时",
                    "async_endpoint": "/topology/analysis/stfrank/async",
                    "websocket_progress": f"/ws/tasks/{{task_id}}/progress",
                    "documentation": "异步任务支持实时进度追踪和更长计算时间"
                }

            return response

        # 从数据库加载拓扑数据
        print(f"正在从数据集 {dataset_id} 加载拓扑数据...")
        db = get_topology_db()

        # 检查数据集是否存在
        dataset_info = db.get_dataset_info(dataset_id)
        if not dataset_info:
            raise HTTPException(status_code=404, detail=f"数据集 {dataset_id} 不存在")

        # 获取数据集统计
        stats = db.get_dataset_stats(dataset_id)
        node_count = stats.get("node_count", 0)
        edge_count = stats.get("edge_count", 0)

        if node_count == 0:
            raise HTTPException(status_code=400, detail="数据集为空或没有节点数据")

        # 加载网络图（语义模式加载更多字段）
        G = load_topology_from_db(dataset_id, load_semantic=use_semantic)

        if G.number_of_nodes() == 0:
            raise HTTPException(status_code=400, detail="加载的网络图为空")

        # 计算DomiRank中心性
        method_str = "语义加权" if use_semantic else "纯拓扑"
        print(f"开始计算{method_str}DomiRank中心性（节点数: {G.number_of_nodes()}, 边数: {G.number_of_edges()}）...")
        start_time = time.time()

        centrality_dict = calculate_domirank_centrality(
            G,
            analytical=analytical,
            sigma=sigma if sigma >= 0 else -1,
            dt=dt,
            epsilon=epsilon,
            maxIter=max_iter,
            checkStep=check_step,
            use_semantic=use_semantic,
            alpha=alpha
        )

        # 分析网络鲁棒性
        robustness_metrics = analyze_network_robustness(G, centrality_dict)

        # 排序节点
        sorted_nodes = sorted(centrality_dict.items(), key=lambda x: x[1], reverse=True)

        # 准备结果
        result = {
            "dataset_id": dataset_id,
            "dataset_info": dataset_info,
            "statistics": {
                "node_count": G.number_of_nodes(),
                "edge_count": G.number_of_edges(),
                "largest_component_size": robustness_metrics.get("largest_component_size", 0),
                "network_density": robustness_metrics.get("network_density", 0),
                "computation_time": round(time.time() - start_time, 2)
            },
            "centrality_results": [
                {
                    "node_id": node_id,
                    "node_name": G.nodes[node_id].get("name", f"节点_{node_id}"),
                    "centrality_value": round(value, 6),
                    "rank": i + 1,
                    **({
                        "intrinsic_importance": G._semantic_info.get(node_id, {}).get("intrinsic_importance"),
                        "voltage_kv": G.nodes[node_id].get("voltage_kv"),
                        "node_type": G.nodes[node_id].get("node_type"),
                    } if use_semantic and hasattr(G, '_semantic_info') else {})
                }
                for i, (node_id, value) in enumerate(sorted_nodes[:200])  # 限制返回前200个节点（含位置信息）
            ],
            "robustness_analysis": {
                "attack_strategy": robustness_metrics.get("attack_strategy", []),
                "component_size_evolution": robustness_metrics.get("component_size_evolution", []),
                "link_size_evolution": robustness_metrics.get("link_size_evolution", []),
                "initial_nodes": robustness_metrics.get("initial_nodes", 0),
                "initial_edges": robustness_metrics.get("initial_edges", 0)
            },
            "algorithm_parameters": cache_params,
            "timestamp": datetime.now().isoformat()
        }

        # 添加节点位置信息到centrality_results
        try:
            # 提取前200个节点ID
            top_node_ids = [node["node_id"] for node in result["centrality_results"]]
            print(f"[位置查询] 准备查询 {len(top_node_ids)} 个节点的位置信息")
            print(f"[位置查询] 前5个节点ID: {top_node_ids[:5] if len(top_node_ids) > 5 else top_node_ids}")

            if top_node_ids and db:
                # 批量查询节点位置
                nodes_with_locations = db.get_nodes_by_ids(dataset_id, top_node_ids)
                print(f"[位置查询] 数据库返回 {len(nodes_with_locations)} 个节点的位置信息")

                if nodes_with_locations:
                    # 显示前3个节点的位置数据示例
                    for i, node in enumerate(nodes_with_locations[:3]):
                        print(f"[位置查询] 节点 {i}: id={node.get('node_id')}, lat={node.get('lat')}, lng={node.get('lng')}, has_geometry={'geometry_wkt' in node}")

                # 创建节点ID到位置的映射
                location_map = {node["node_id"]: node for node in nodes_with_locations}
                print(f"[位置查询] 位置映射包含 {len(location_map)} 个节点")

                # 更新centrality_results中的节点位置和属性
                updated_count = 0
                for node_result in result["centrality_results"]:
                    node_id = node_result["node_id"]
                    if node_id in location_map:
                        node_location = location_map[node_id]
                        node_result["latitude"] = node_location.get("lat")
                        node_result["longitude"] = node_location.get("lng")
                        node_result["geometry_wkt"] = node_location.get("geometry_wkt")
                        # 添加电压等级、省份、城市字段（从数据库直接获取或从raw_attrs解析）
                        node_result["voltage_kv"] = node_location.get("voltage_kv")
                        raw_attrs = node_location.get("raw_attrs")
                        if raw_attrs:
                            try:
                                attrs = json.loads(raw_attrs) if isinstance(raw_attrs, str) else raw_attrs
                                node_result["province"] = attrs.get("adprovince")
                                node_result["city"] = attrs.get("adcity")
                            except (json.JSONDecodeError, TypeError, ValueError):
                                pass
                        updated_count += 1

                print(f"[位置查询] 成功更新 {updated_count}/{len(top_node_ids)} 个节点的位置信息")
            else:
                if not db:
                    print("[位置查询] 警告: 数据库连接不可用")
                if not top_node_ids:
                    print("[位置查询] 警告: 没有节点ID可查询")
        except Exception as e:
            print(f"[Warning] 无法获取节点位置信息: {e}")
            import traceback
            traceback.print_exc()
            # 继续执行，位置信息不是必需的

        # 保存到缓存（优先使用多级缓存）
        cache_saved = False

        if CACHE_MANAGER_AVAILABLE and get_cache_manager is not None:
            try:
                cache_manager = get_cache_manager()
                cache_saved = cache_manager.set(dataset_id, "stfrank", cache_params, result, ttl=86400)
                if cache_saved:
                    print(f"[Cache] 结果保存到多级缓存: {dataset_id}")
            except Exception as e:
                print(f"[Cache] 多级缓存保存失败: {e}")

        # 如果多级缓存失败或不可用，尝试旧缓存
        if not cache_saved and ALGORITHMS_AVAILABLE:
            try:
                cache = get_cache()
                cache_saved = cache.set(dataset_id, "stfrank", cache_params, result)
                if cache_saved:
                    print(f"[Cache] 结果保存到旧缓存: {dataset_id}")
            except Exception as e:
                print(f"[Cache] 旧缓存保存失败: {e}")

        # 构建响应
        response = {
            "code": 200,
            "message": "DomiRank分析完成",
            "data": result
        }

        # 如果网络规模较大且异步任务可用，添加使用建议
        if CELERY_AVAILABLE and result["statistics"]["node_count"] > 50000:
            response["suggestion"] = {
                "message": "检测到大规模网络，建议使用异步分析以避免超时",
                "async_endpoint": "/topology/analysis/stfrank/async",
                "websocket_progress": f"/ws/tasks/{{task_id}}/progress",
                "documentation": "异步任务支持实时进度追踪和更长计算时间"
            }

        return response

    except HTTPException:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"DomiRank分析失败: {str(e)}")


@app.get("/topology/analysis/{dataset_id}/results")
async def get_analysis_results(
    dataset_id: str,
    algorithm: str = Query("stfrank", description="算法名称，如stfrank, degree, betweenness等")
):
    """获取指定数据集的算法分析结果（从缓存）"""
    if not ALGORITHMS_AVAILABLE:
        raise HTTPException(status_code=500, detail="算法模块未正确加载")

    try:
        cache = get_cache()

        # 尝试获取缓存结果（只检查，不重新计算）
        # 注意：这里假设结果已缓存，如果没有缓存则返回空
        results = []

        # 查找该数据集的所有缓存结果
        import glob
        import json
        import os

        cache_dir = os.path.join(os.path.dirname(__file__), "data", "analysis_cache")
        if os.path.exists(cache_dir):
            pattern = os.path.join(cache_dir, "*.json")
            cache_files = glob.glob(pattern)

            for cache_file in cache_files:
                try:
                    with open(cache_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)

                    # 检查是否属于该数据集
                    if data.get("dataset_id") == dataset_id and algorithm in cache_file:
                        results.append({
                            "cache_file": os.path.basename(cache_file),
                            "algorithm": algorithm,
                            "timestamp": data.get("timestamp"),
                            "parameters": data.get("algorithm_parameters", {}),
                            "statistics": data.get("statistics", {})
                        })
                except Exception as e:
                    print(f"读取缓存文件失败 {cache_file}: {e}")
                    continue

        return {
            "code": 200,
            "message": "获取分析结果成功",
            "dataset_id": dataset_id,
            "algorithm": algorithm,
            "results": results
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取分析结果失败: {str(e)}")


@app.post("/topology/analysis/benchmark")
async def benchmark_algorithms(
    dataset_id: str = Query(..., description="拓扑数据集ID")
):
    """对比多种中心性算法"""
    if not ALGORITHMS_AVAILABLE:
        raise HTTPException(status_code=500, detail="算法模块未正确加载")

    if get_topology_db() is None:
        raise HTTPException(status_code=500, detail="拓扑数据库模块未正确加载")

    try:
        # 从数据库加载拓扑数据
        print(f"正在从数据集 {dataset_id} 加载拓扑数据进行算法对比...")
        db = get_topology_db()

        # 检查数据集是否存在
        dataset_info = db.get_dataset_info(dataset_id)
        if not dataset_info:
            raise HTTPException(status_code=404, detail=f"数据集 {dataset_id} 不存在")

        # 获取数据集统计
        stats = db.get_dataset_stats(dataset_id)
        node_count = stats.get("node_count", 0)
        edge_count = stats.get("edge_count", 0)

        if node_count == 0:
            raise HTTPException(status_code=400, detail="数据集为空或没有节点数据")

        # 加载网络图
        G = load_topology_from_db(dataset_id)

        if G.number_of_nodes() == 0:
            raise HTTPException(status_code=400, detail="加载的网络图为空")

        print(f"开始算法对比分析（节点数: {G.number_of_nodes()}, 边数: {G.number_of_edges()}）...")
        start_time = time.time()

        # 执行算法对比
        benchmark_results = benchmark_centrality_algorithms(G)

        # 整理结果
        comparison_results = {}
        for algorithm, result in benchmark_results.items():
            if isinstance(result, dict) and "error" in result:
                comparison_results[algorithm] = {
                    "status": "error",
                    "error": result["error"]
                }
            elif isinstance(result, dict) and "skipped" in result:
                comparison_results[algorithm] = {
                    "status": "skipped",
                    "reason": result["skipped"]
                }
            elif isinstance(result, dict):
                # 成功计算的中心性结果
                sorted_items = sorted(result.items(), key=lambda x: x[1], reverse=True)
                top_nodes = [
                    {
                        "node_id": node_id,
                        "centrality_value": round(value, 6),
                        "rank": i + 1
                    }
                    for i, (node_id, value) in enumerate(sorted_items[:100])  # 取前100个
                ]

                comparison_results[algorithm] = {
                    "status": "success",
                    "top_nodes": top_nodes,
                    "node_count": len(result)
                }
            else:
                comparison_results[algorithm] = {
                    "status": "error",
                    "error": "未知结果格式"
                }

        result = {
            "dataset_id": dataset_id,
            "dataset_info": dataset_info,
            "statistics": {
                "node_count": G.number_of_nodes(),
                "edge_count": G.number_of_edges(),
                "computation_time": round(time.time() - start_time, 2)
            },
            "algorithm_comparison": comparison_results,
            "timestamp": datetime.now().isoformat()
        }

        return {
            "code": 200,
            "message": "算法对比分析完成",
            "data": result
        }

    except HTTPException:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"算法对比分析失败: {str(e)}")


@app.delete("/topology/analysis/cache")
async def clear_analysis_cache(
    dataset_id: str = Query(None, description="数据集ID，不提供则清空所有缓存"),
    algorithm: str = Query(None, description="算法名称，不提供则清空所有算法缓存")
):
    """清空算法分析缓存"""
    if not ALGORITHMS_AVAILABLE:
        raise HTTPException(status_code=500, detail="算法模块未正确加载")

    try:
        cleared_levels = []

        # 清空多级缓存
        if CACHE_MANAGER_AVAILABLE and get_cache_manager is not None:
            try:
                cache_manager = get_cache_manager()
                # 构建参数字典用于删除
                params = {}  # 清空所有参数
                cache_manager.delete(dataset_id, algorithm, params)
                cleared_levels.append("multi_level")
                print(f"[Cache] 多级缓存已清空: dataset={dataset_id}, algorithm={algorithm}")
            except Exception as e:
                print(f"[Cache] 多级缓存清空失败: {e}")

        # 清空旧缓存（保持向后兼容）
        if ALGORITHMS_AVAILABLE:
            try:
                cache = get_cache()
                cache.invalidate(dataset_id, algorithm)
                cleared_levels.append("legacy")
                print(f"[Cache] 旧缓存已清空: dataset={dataset_id}, algorithm={algorithm}")
            except Exception as e:
                print(f"[Cache] 旧缓存清空失败: {e}")

        return {
            "code": 200,
            "message": "缓存已清空",
            "cleared_dataset": dataset_id,
            "cleared_algorithm": algorithm,
            "cleared_levels": cleared_levels,
            "cache_system_available": {
                "multi_level": CACHE_MANAGER_AVAILABLE and get_cache_manager is not None,
                "legacy": ALGORITHMS_AVAILABLE
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"清空缓存失败: {str(e)}")


# =============================================================================
# 多级缓存管理端点（第三阶段优化）
# =============================================================================

@app.get("/cache/stats")
async def get_cache_stats():
    """获取多级缓存统计信息"""
    if not CACHE_MANAGER_AVAILABLE or get_cache_manager is None:
        raise HTTPException(
            status_code=503,
            detail="多级缓存管理器不可用"
        )

    try:
        cache_manager = get_cache_manager()
        stats = cache_manager.get_stats()

        return {
            "code": 200,
            "message": "缓存统计获取成功",
            "data": stats,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取缓存统计失败: {str(e)}")


@app.get("/cache/health")
async def get_cache_health():
    """检查多级缓存健康状态"""
    if not CACHE_MANAGER_AVAILABLE or get_cache_manager is None:
        raise HTTPException(
            status_code=503,
            detail="多级缓存管理器不可用"
        )

    try:
        cache_manager = get_cache_manager()
        health = cache_manager.health_check()

        # 评估整体健康状态
        all_healthy = True
        for level, status in health.items():
            if status['enabled'] and status['status'] not in ['healthy', 'unknown']:
                all_healthy = False
                break

        overall_status = "healthy" if all_healthy else "degraded"

        return {
            "code": 200,
            "message": "缓存健康检查完成",
            "status": overall_status,
            "data": health,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"缓存健康检查失败: {str(e)}")


@app.delete("/cache/clear-all")
async def clear_all_caches():
    """清空所有缓存（多级缓存 + 旧缓存）"""
    cleared_levels = []

    # 清空多级缓存
    if CACHE_MANAGER_AVAILABLE and get_cache_manager is not None:
        try:
            cache_manager = get_cache_manager()
            cache_manager.clear_all()
            cleared_levels.append("multi_level")
            print("[Cache] 多级缓存已全部清空")
        except Exception as e:
            print(f"[Cache] 多级缓存清空失败: {e}")

    # 清空旧缓存
    if ALGORITHMS_AVAILABLE:
        try:
            cache = get_cache()
            cache.clear_all()
            cleared_levels.append("legacy")
            print("[Cache] 旧缓存已全部清空")
        except Exception as e:
            print(f"[Cache] 旧缓存清空失败: {e}")

    if not cleared_levels:
        raise HTTPException(
            status_code=503,
            detail="没有可用的缓存系统"
        )

    return {
        "code": 200,
        "message": "所有缓存已清空",
        "cleared_levels": cleared_levels,
        "timestamp": datetime.now().isoformat()
    }


@app.get("/cache/entries")
async def list_cache_entries(
    dataset_id: str = Query(None, description="数据集ID筛选"),
    algorithm: str = Query(None, description="算法名称筛选"),
    limit: int = Query(50, description="返回条目数限制")
):
    """列出缓存条目"""
    if not CACHE_MANAGER_AVAILABLE or get_cache_manager is None:
        raise HTTPException(
            status_code=503,
            detail="多级缓存管理器不可用"
        )

    try:
        cache_manager = get_cache_manager()

        # 注意：缓存管理器目前不支持列举条目，这里返回基本信息
        # 在实际实现中，可能需要扩展缓存管理器支持条目列举

        entries = []

        # 尝试从文件缓存获取条目信息
        if ALGORITHMS_AVAILABLE:
            try:
                from algorithms import AnalysisCache
                file_cache = AnalysisCache()
                cache_dir = file_cache.cache_dir

                import glob, json, os
                pattern = os.path.join(cache_dir, "*.json")
                cache_files = glob.glob(pattern)

                for cache_file in cache_files[:limit]:  # 限制数量
                    try:
                        with open(cache_file, 'r', encoding='utf-8') as f:
                            data = json.load(f)

                        file_dataset_id = data.get("dataset_id")
                        file_algorithm = "stfrank" if "stfrank" in cache_file else "unknown"

                        # 应用筛选
                        if dataset_id and dataset_id != file_dataset_id:
                            continue
                        if algorithm and algorithm not in cache_file:
                            continue

                        entries.append({
                            "cache_file": os.path.basename(cache_file),
                            "dataset_id": file_dataset_id,
                            "algorithm": file_algorithm,
                            "size_bytes": os.path.getsize(cache_file),
                            "modified_time": os.path.getmtime(cache_file),
                            "cache_level": "file"
                        })
                    except Exception as e:
                        print(f"[Cache] 读取缓存文件失败 {cache_file}: {e}")
            except Exception as e:
                print(f"[Cache] 获取文件缓存条目失败: {e}")

        return {
            "code": 200,
            "message": "缓存条目列表获取成功",
            "data": {
                "entries": entries,
                "total_count": len(entries),
                "filters": {
                    "dataset_id": dataset_id,
                    "algorithm": algorithm,
                    "limit": limit
                }
            },
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取缓存条目列表失败: {str(e)}")


# =============================================================================
# 性能监控管理端点（第三阶段优化）
# =============================================================================

@app.get("/monitoring/metrics")
async def get_prometheus_metrics():
    """获取Prometheus格式的性能指标"""
    if not PERFORMANCE_MONITOR_AVAILABLE or get_performance_monitor is None:
        raise HTTPException(
            status_code=503,
            detail="性能监控系统不可用"
        )

    try:
        monitor = get_performance_monitor()
        metrics_data = monitor.get_prometheus_metrics()

        if metrics_data is None:
            raise HTTPException(
                status_code=503,
                detail="Prometheus指标生成失败"
            )

        from fastapi.responses import Response
        return Response(
            content=metrics_data,
            media_type="text/plain; version=0.0.4"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取监控指标失败: {str(e)}")


@app.get("/monitoring/stats")
async def get_performance_stats():
    """获取性能统计摘要"""
    if not PERFORMANCE_MONITOR_AVAILABLE or get_performance_monitor is None:
        raise HTTPException(
            status_code=503,
            detail="性能监控系统不可用"
        )

    try:
        monitor = get_performance_monitor()
        stats = monitor.get_metrics_summary()

        # 更新系统指标（如果可用）
        try:
            monitor.update_system_metrics()
        except Exception as e:
            print(f"[Monitor] 更新系统指标失败: {e}")

        # 尝试更新缓存指标
        if CACHE_MANAGER_AVAILABLE and get_cache_manager is not None:
            try:
                cache_manager = get_cache_manager()
                cache_stats = cache_manager.get_stats()
                monitor.update_cache_metrics(cache_stats)
            except Exception as e:
                print(f"[Monitor] 更新缓存指标失败: {e}")

        return {
            "code": 200,
            "message": "性能统计获取成功",
            "data": stats,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取性能统计失败: {str(e)}")


@app.get("/monitoring/health")
async def get_monitoring_health():
    """检查监控系统健康状态"""
    if not PERFORMANCE_MONITOR_AVAILABLE or get_performance_monitor is None:
        raise HTTPException(
            status_code=503,
            detail="性能监控系统不可用"
        )

    try:
        monitor = get_performance_monitor()
        uptime = time.time() - monitor.start_time

        health_status = {
            "monitoring_system": {
                "status": "healthy",
                "uptime_seconds": round(uptime, 2),
                "prometheus_available": monitor.PROMETHEUS_AVAILABLE,
                "cache_manager_available": CACHE_MANAGER_AVAILABLE and get_cache_manager is not None,
                "performance_monitor_available": True
            },
            "timestamp": datetime.now().isoformat()
        }

        return {
            "code": 200,
            "message": "监控系统健康检查完成",
            "data": health_status,
            "status": "healthy"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"监控健康检查失败: {str(e)}")


# =============================================================================
# 异步任务管理端点
# =============================================================================

@app.post("/topology/analysis/stfrank/async")
async def start_async_domirank(
    dataset_id: str = Query(..., description="拓扑数据集ID"),
    analytical: bool = Query(True, description="是否使用解析方法"),
    sigma: float = Query(-1.0, description="sigma参数，-1表示自动计算最优值"),
    dt: float = Query(0.1, description="步长（非解析方法用）"),
    epsilon: float = Query(1e-5, description="收敛精度"),
    max_iter: int = Query(1000, description="最大迭代次数"),
    check_step: int = Query(10, description="检查收敛的步长间隔"),
    auto_select: bool = Query(True, description="是否自动选择算法"),
    use_semantic: bool = Query(False, description="是否启用语义加权融合"),
    alpha: float = Query(0.3, description="语义影响系数")
):
    """启动异步DomiRank分析任务"""
    if not CELERY_AVAILABLE:
        raise HTTPException(status_code=500, detail="异步任务系统未正确加载")

    try:
        # 准备任务参数
        task_params = {
            "analytical": analytical,
            "sigma": sigma,
            "dt": dt,
            "epsilon": epsilon,
            "max_iter": max_iter,
            "check_step": check_step,
            "auto_select": auto_select,
            "use_semantic": use_semantic,
            "alpha": alpha
        }

        # 提交异步任务
        task = analyze_domirank_async.delay(dataset_id, task_params)

        return {
            "code": 200,
            "message": "异步分析任务已启动",
            "task_id": task.id,
            "status_url": f"/tasks/{task.id}/status",
            "result_url": f"/tasks/{task.id}/result"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"启动异步任务失败: {str(e)}")


@app.post("/topology/analysis/benchmark/async")
async def start_async_benchmark(
    dataset_id: str = Query(..., description="拓扑数据集ID")
):
    """启动异步算法对比任务"""
    if not CELERY_AVAILABLE:
        raise HTTPException(status_code=500, detail="异步任务系统未正确加载")

    try:
        # 提交异步任务
        task = benchmark_algorithms_async.delay(dataset_id)

        return {
            "code": 200,
            "message": "异步算法对比任务已启动",
            "task_id": task.id,
            "status_url": f"/tasks/{task.id}/status",
            "result_url": f"/tasks/{task.id}/result"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"启动异步任务失败: {str(e)}")


@app.get("/tasks/{task_id}/status")
async def get_task_status(task_id: str):
    """获取异步任务状态"""
    if not CELERY_AVAILABLE or celery_app is None:
        raise HTTPException(status_code=500, detail="异步任务系统未正确加载")

    try:
        # 获取Celery任务结果
        task_result = celery_app.AsyncResult(task_id)

        # 构建状态响应
        status_info = {
            "task_id": task_id,
            "state": task_result.state,
            "status": task_result.status,
            "ready": task_result.ready(),
            "successful": task_result.successful(),
            "failed": task_result.failed()
        }

        # 添加进度信息（如果可用）
        if get_task_progress is not None:
            progress_info = get_task_progress(task_id)
            if progress_info:
                status_info["progress"] = progress_info.get("progress", 0)
                status_info["message"] = progress_info.get("message", "")

        # 添加结果信息（如果任务已完成）
        if task_result.ready():
            if task_result.successful():
                status_info["result_available"] = True
                status_info["result_size"] = len(str(task_result.result)) if task_result.result else 0
            else:
                status_info["error"] = str(task_result.result) if task_result.result else "任务执行失败"

        return {
            "code": 200,
            "message": "任务状态查询成功",
            "data": status_info
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"查询任务状态失败: {str(e)}")


@app.get("/tasks/{task_id}/result")
async def get_task_result(task_id: str, wait: bool = Query(False, description="是否等待任务完成")):
    """获取异步任务结果"""
    if not CELERY_AVAILABLE or celery_app is None:
        raise HTTPException(status_code=500, detail="异步任务系统未正确加载")

    try:
        task_result = celery_app.AsyncResult(task_id)

        # 如果要求等待且任务未完成
        if wait and not task_result.ready():
            # 设置超时时间（秒）
            timeout = 300  # 5分钟
            start_time = time.time()

            while not task_result.ready() and (time.time() - start_time) < timeout:
                await asyncio.sleep(1)

            if not task_result.ready():
                raise HTTPException(status_code=408, detail="等待任务完成超时")

        if task_result.successful():
            return {
                "code": 200,
                "message": "任务结果获取成功",
                "task_id": task_id,
                "state": task_result.state,
                "result": task_result.result
            }
        elif task_result.failed():
            error_msg = str(task_result.result) if task_result.result else "任务执行失败"
            raise HTTPException(status_code=500, detail=f"任务执行失败: {error_msg}")
        else:
            raise HTTPException(status_code=400, detail=f"任务尚未完成，当前状态: {task_result.state}")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取任务结果失败: {str(e)}")


@app.delete("/tasks/{task_id}")
async def cancel_task(task_id: str):
    """取消异步任务"""
    if not CELERY_AVAILABLE or celery_app is None:
        raise HTTPException(status_code=500, detail="异步任务系统未正确加载")

    try:
        task_result = celery_app.AsyncResult(task_id)

        # 尝试撤销任务
        celery_app.control.revoke(task_id, terminate=True, signal='SIGTERM')

        # 清理进度信息
        if cleanup_task_progress is not None:
            cleanup_task_progress(task_id)

        return {
            "code": 200,
            "message": "任务已取消",
            "task_id": task_id,
            "state": task_result.state if task_result else "unknown"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"取消任务失败: {str(e)}")


@app.get("/tasks")
async def list_tasks():
    """列出所有异步任务（简化版）"""
    if not CELERY_AVAILABLE:
        raise HTTPException(status_code=500, detail="异步任务系统未正确加载")

    try:
        # 注意：Celery本身不提供列出所有任务的API
        # 这里返回一个说明信息
        return {
            "code": 200,
            "message": "Celery任务列表需要通过Celery监控工具查看",
            "suggestions": [
                "使用Flower监控工具: flower -A celery_app --port=5555",
                "使用Redis命令行查看: redis-cli KEYS 'celery-*'",
                "任务状态可通过 /tasks/{task_id}/status 接口查询"
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取任务列表失败: {str(e)}")


# =============================================================================
# WebSocket进度推送端点
# =============================================================================

@app.websocket("/ws/tasks/{task_id}/progress")
async def task_progress(websocket: WebSocket, task_id: str):
    """WebSocket端点，推送异步任务进度"""
    if not CELERY_AVAILABLE or celery_app is None:
        # 发送错误信息并关闭连接
        await websocket.accept()
        await websocket.send_json({
            "type": "error",
            "message": "异步任务系统未正确加载"
        })
        await websocket.close()
        return

    await websocket.accept()

    try:
        print(f"WebSocket连接已建立: task_id={task_id}")

        # 发送初始连接确认
        await websocket.send_json({
            "type": "connected",
            "task_id": task_id,
            "timestamp": time.time()
        })

        last_progress = -1
        consecutive_errors = 0
        max_consecutive_errors = 10

        while True:
            try:
                # 查询任务状态
                task_result = celery_app.AsyncResult(task_id)

                # 构建状态消息
                status_info = {
                    "type": "progress",
                    "task_id": task_id,
                    "state": task_result.state,
                    "ready": task_result.ready(),
                    "successful": task_result.successful(),
                    "failed": task_result.failed(),
                    "timestamp": time.time()
                }

                # 添加进度信息（如果可用）
                if get_task_progress is not None:
                    progress_info = get_task_progress(task_id)
                    if progress_info:
                        current_progress = progress_info.get("progress", 0)
                        status_info["progress"] = current_progress
                        status_info["message"] = progress_info.get("message", "")

                        # 只有在进度变化或状态变化时才发送
                        if current_progress != last_progress or task_result.state != "PROGRESS":
                            await websocket.send_json(status_info)
                            last_progress = current_progress
                        else:
                            # 进度未变化，发送心跳
                            await websocket.send_json({
                                "type": "heartbeat",
                                "task_id": task_id,
                                "timestamp": time.time()
                            })
                    else:
                        # 无进度信息，发送基础状态
                        await websocket.send_json(status_info)
                else:
                    # 无进度跟踪，发送基础状态
                    await websocket.send_json(status_info)

                # 如果任务已完成，发送最终状态并关闭连接
                if task_result.ready():
                    if task_result.successful():
                        final_message = {
                            "type": "completed",
                            "task_id": task_id,
                            "state": task_result.state,
                            "result_available": True,
                            "timestamp": time.time()
                        }
                    else:
                        error_msg = str(task_result.result) if task_result.result else "任务执行失败"
                        final_message = {
                            "type": "failed",
                            "task_id": task_id,
                            "state": task_result.state,
                            "error": error_msg,
                            "timestamp": time.time()
                        }

                    await websocket.send_json(final_message)
                    await asyncio.sleep(1)  # 给客户端时间接收最终消息
                    break

                # 重置连续错误计数
                consecutive_errors = 0

                # 等待一段时间再查询（根据任务状态调整间隔）
                if task_result.state == "PROGRESS":
                    await asyncio.sleep(2)  # 进行中任务，2秒查询一次
                else:
                    await asyncio.sleep(5)  # 其他状态，5秒查询一次

            except Exception as e:
                consecutive_errors += 1
                print(f"WebSocket查询任务状态时出错 (task_id={task_id}): {e}")

                if consecutive_errors >= max_consecutive_errors:
                    await websocket.send_json({
                        "type": "error",
                        "task_id": task_id,
                        "message": f"连续错误过多，关闭连接: {str(e)}",
                        "timestamp": time.time()
                    })
                    break

                # 发送错误通知
                await websocket.send_json({
                    "type": "warning",
                    "task_id": task_id,
                    "message": f"查询状态时出错: {str(e)}",
                    "timestamp": time.time()
                })

                await asyncio.sleep(5)  # 出错后等待更长时间

    except Exception as e:
        print(f"WebSocket处理过程中发生异常 (task_id={task_id}): {e}")
    finally:
        try:
            await websocket.close()
            print(f"WebSocket连接已关闭: task_id={task_id}")
        except Exception:
            pass


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)