#!/usr/bin/env python3
"""
多级缓存管理器
实现内存(LRU) + Redis + 文件系统三级缓存
"""

import os
import json
import time
import hashlib
from typing import Dict, Any, Optional, Union
from collections import OrderedDict
import pickle

try:
    import redis
    REDIS_AVAILABLE = True
except ImportError:
    print("警告: redis模块未安装，Redis缓存不可用")
    REDIS_AVAILABLE = False

try:
    from algorithms import AnalysisCache
    ANALYSIS_CACHE_AVAILABLE = True
except ImportError:
    print("警告: AnalysisCache不可用，文件系统缓存受限")
    ANALYSIS_CACHE_AVAILABLE = False


class LRUCache:
    """LRU内存缓存"""

    def __init__(self, maxsize: int = 100):
        """
        初始化LRU缓存

        Args:
            maxsize: 最大缓存项数
        """
        self.maxsize = maxsize
        self.cache = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Optional[Any]:
        """
        获取缓存项

        Args:
            key: 缓存键

        Returns:
            缓存值或None
        """
        if key in self.cache:
            # 移动到最后（最近使用）
            item = self.cache.pop(key)
            self.cache[key] = item
            self.hits += 1
            return item.get('value') if isinstance(item, dict) and 'value' in item else item
        self.misses += 1
        return None

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """
        设置缓存项

        Args:
            key: 缓存键
            value: 缓存值
            ttl: 过期时间（秒），内存缓存忽略

        Returns:
            是否成功
        """
        if key in self.cache:
            # 删除旧项
            del self.cache[key]

        self.cache[key] = {
            'value': value,
            'timestamp': time.time(),
            'ttl': ttl
        }

        # 如果超出大小，删除最旧的项
        while len(self.cache) > self.maxsize:
            self.cache.popitem(last=False)

        return True

    def delete(self, key: str) -> bool:
        """
        删除缓存项

        Args:
            key: 缓存键

        Returns:
            是否成功删除
        """
        if key in self.cache:
            del self.cache[key]
            return True
        return False

    def clear(self):
        """清空缓存"""
        self.cache.clear()
        self.hits = 0
        self.misses = 0

    def get_stats(self) -> Dict[str, Any]:
        """
        获取缓存统计信息

        Returns:
            统计信息字典
        """
        total = self.hits + self.misses
        hit_rate = self.hits / total if total > 0 else 0

        # 计算内存使用（估算）
        memory_usage = 0
        for key, item in self.cache.items():
            # 简单估算：键长 + 值pickle大小
            memory_usage += len(key.encode('utf-8'))
            memory_usage += len(pickle.dumps(item['value']))

        return {
            'size': len(self.cache),
            'maxsize': self.maxsize,
            'hits': self.hits,
            'misses': self.misses,
            'hit_rate': round(hit_rate, 4),
            'memory_usage_bytes': memory_usage,
            'type': 'memory_lru'
        }

    def _clean_expired(self):
        """清理过期项（内存缓存默认不过期）"""
        pass  # 内存缓存默认不过期


class RedisCache:
    """Redis缓存"""

    def __init__(self, redis_url: str = 'redis://localhost:6379/0', default_ttl: int = 3600):
        """
        初始化Redis缓存

        Args:
            redis_url: Redis连接URL
            default_ttl: 默认过期时间（秒）
        """
        if not REDIS_AVAILABLE:
            raise ImportError("redis模块不可用")

        self.redis_url = redis_url
        self.default_ttl = default_ttl
        self._client = None
        self.hits = 0
        self.misses = 0

    @property
    def client(self):
        """获取Redis客户端（懒加载）"""
        if self._client is None:
            try:
                self._client = redis.from_url(self.redis_url, decode_responses=False)
                # 测试连接
                self._client.ping()
                print(f"[Cache] Redis连接成功: {self.redis_url}")
            except Exception as e:
                print(f"[Cache] Redis连接失败: {e}")
                self._client = None
                raise
        return self._client

    def is_available(self) -> bool:
        """检查Redis是否可用"""
        try:
            self.client.ping()
            return True
        except:
            return False

    def get(self, key: str) -> Optional[Any]:
        """
        从Redis获取缓存项

        Args:
            key: 缓存键

        Returns:
            缓存值或None
        """
        try:
            if not self.is_available():
                return None

            data = self.client.get(key)
            if data:
                self.hits += 1
                return pickle.loads(data)
            self.misses += 1
            return None
        except Exception as e:
            print(f"[Cache] Redis获取失败 {key}: {e}")
            return None

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """
        设置Redis缓存项

        Args:
            key: 缓存键
            value: 缓存值
            ttl: 过期时间（秒），None使用默认值

        Returns:
            是否成功
        """
        try:
            if not self.is_available():
                return False

            data = pickle.dumps(value)
            actual_ttl = ttl if ttl is not None else self.default_ttl
            self.client.setex(key, actual_ttl, data)
            return True
        except Exception as e:
            print(f"[Cache] Redis设置失败 {key}: {e}")
            return False

    def delete(self, key: str) -> bool:
        """
        删除Redis缓存项

        Args:
            key: 缓存键

        Returns:
            是否成功删除
        """
        try:
            if not self.is_available():
                return False

            result = self.client.delete(key)
            return result > 0
        except Exception as e:
            print(f"[Cache] Redis删除失败 {key}: {e}")
            return False

    def clear(self, pattern: str = None):
        """
        清空Redis缓存

        Args:
            pattern: 键模式，None清空所有
        """
        try:
            if not self.is_available():
                return

            if pattern:
                keys = self.client.keys(pattern)
                if keys:
                    self.client.delete(*keys)
            else:
                self.client.flushdb()
        except Exception as e:
            print(f"[Cache] Redis清空失败: {e}")

    def get_stats(self) -> Dict[str, Any]:
        """
        获取Redis缓存统计信息

        Returns:
            统计信息字典
        """
        try:
            if not self.is_available():
                return {'available': False, 'type': 'redis'}

            info = self.client.info()
            total = self.hits + self.misses
            hit_rate = self.hits / total if total > 0 else 0

            return {
                'available': True,
                'url': self.redis_url,
                'hits': self.hits,
                'misses': self.misses,
                'hit_rate': round(hit_rate, 4),
                'redis_stats': {
                    'used_memory': info.get('used_memory', 0),
                    'connected_clients': info.get('connected_clients', 0),
                    'total_commands_processed': info.get('total_commands_processed', 0),
                    'keyspace_hits': info.get('keyspace_hits', 0),
                    'keyspace_misses': info.get('keyspace_misses', 0),
                },
                'type': 'redis'
            }
        except Exception as e:
            print(f"[Cache] 获取Redis统计失败: {e}")
            return {'available': False, 'error': str(e), 'type': 'redis'}


class CacheManager:
    """
    多级缓存管理器
    层级：内存(LRU) → Redis → 文件系统
    """

    def __init__(self,
                 memory_maxsize: int = 100,
                 redis_url: str = 'redis://localhost:6379/0',
                 redis_ttl: int = 3600,
                 cache_dir: str = None):
        """
        初始化缓存管理器

        Args:
            memory_maxsize: 内存缓存最大项数
            redis_url: Redis连接URL
            redis_ttl: Redis默认过期时间（秒）
            cache_dir: 文件缓存目录
        """
        # 初始化三级缓存
        self.memory_cache = LRUCache(maxsize=memory_maxsize)

        self.redis_cache = None
        if REDIS_AVAILABLE:
            try:
                self.redis_cache = RedisCache(redis_url=redis_url, default_ttl=redis_ttl)
                print(f"[Cache] Redis缓存已启用: {redis_url}")
            except Exception as e:
                print(f"[Cache] Redis缓存初始化失败: {e}")
                self.redis_cache = None

        self.file_cache = None
        if ANALYSIS_CACHE_AVAILABLE:
            try:
                if cache_dir is None:
                    cache_dir = os.path.join(os.path.dirname(__file__), "data", "analysis_cache")
                os.makedirs(cache_dir, exist_ok=True)
                from algorithms import AnalysisCache
                self.file_cache = AnalysisCache(cache_dir)
                print(f"[Cache] 文件缓存已启用: {cache_dir}")
            except Exception as e:
                print(f"[Cache] 文件缓存初始化失败: {e}")
                self.file_cache = None

        # 缓存键生成配置
        self.key_prefix = "network_analysis:"

        print(f"[Cache] 多级缓存初始化完成: 内存({memory_maxsize}) | Redis({self.redis_cache is not None}) | 文件({self.file_cache is not None})")

    def generate_key(self, dataset_id: str, algorithm: str, params: dict) -> str:
        """
        生成缓存键

        Args:
            dataset_id: 数据集ID
            algorithm: 算法名称
            params: 算法参数

        Returns:
            缓存键字符串
        """
        # 标准化参数
        param_str = json.dumps(params, sort_keys=True)
        key_str = f"{dataset_id}_{algorithm}_{param_str}"

        # 生成MD5哈希
        key_hash = hashlib.md5(key_str.encode()).hexdigest()

        # 添加前缀
        return f"{self.key_prefix}{key_hash}"

    def get(self, dataset_id: str, algorithm: str, params: dict) -> Optional[Dict[str, Any]]:
        """
        从多级缓存获取结果
        按顺序检查：内存 → Redis → 文件系统

        Args:
            dataset_id: 数据集ID
            algorithm: 算法名称
            params: 算法参数

        Returns:
            缓存结果或None
        """
        cache_key = self.generate_key(dataset_id, algorithm, params)

        # 1. 检查内存缓存
        result = self.memory_cache.get(cache_key)
        if result is not None:
            print(f"[Cache] 内存缓存命中: {cache_key}")
            return result

        # 2. 检查Redis缓存
        if self.redis_cache and self.redis_cache.is_available():
            result = self.redis_cache.get(cache_key)
            if result is not None:
                print(f"[Cache] Redis缓存命中: {cache_key}")
                # 回写到内存缓存
                self.memory_cache.set(cache_key, result)
                return result

        # 3. 检查文件缓存
        if self.file_cache:
            result = self.file_cache.get(dataset_id, algorithm, params)
            if result is not None:
                print(f"[Cache] 文件缓存命中: {cache_key}")
                # 回写到Redis和内存缓存
                if self.redis_cache and self.redis_cache.is_available():
                    self.redis_cache.set(cache_key, result)
                self.memory_cache.set(cache_key, result)
                return result

        print(f"[Cache] 缓存未命中: {cache_key}")
        return None

    def set(self, dataset_id: str, algorithm: str, params: dict, result: dict, ttl: Optional[int] = None) -> bool:
        """
        保存结果到多级缓存

        Args:
            dataset_id: 数据集ID
            algorithm: 算法名称
            params: 算法参数
            result: 结果数据
            ttl: 过期时间（秒），仅对Redis有效

        Returns:
            是否成功
        """
        cache_key = self.generate_key(dataset_id, algorithm, params)

        success = True

        # 1. 保存到内存缓存
        if not self.memory_cache.set(cache_key, result):
            print(f"[Cache] 内存缓存保存失败: {cache_key}")
            success = False

        # 2. 保存到Redis缓存
        if self.redis_cache and self.redis_cache.is_available():
            if not self.redis_cache.set(cache_key, result, ttl=ttl):
                print(f"[Cache] Redis缓存保存失败: {cache_key}")
                success = False

        # 3. 保存到文件缓存（永久存储）
        if self.file_cache:
            if not self.file_cache.set(dataset_id, algorithm, params, result):
                print(f"[Cache] 文件缓存保存失败: {cache_key}")
                success = False

        if success:
            print(f"[Cache] 缓存保存成功: {cache_key}")
        else:
            print(f"[Cache] 缓存保存部分失败: {cache_key}")

        return success

    def delete(self, dataset_id: str = None, algorithm: str = None, params: dict = None) -> bool:
        """
        删除缓存项

        Args:
            dataset_id: 数据集ID（可选）
            algorithm: 算法名称（可选）
            params: 算法参数（可选）

        Returns:
            是否成功
        """
        success = True

        # 如果有具体参数，删除特定项
        if dataset_id and algorithm and params:
            cache_key = self.generate_key(dataset_id, algorithm, params)

            # 从内存删除
            if not self.memory_cache.delete(cache_key):
                success = False

            # 从Redis删除
            if self.redis_cache and self.redis_cache.is_available():
                if not self.redis_cache.delete(cache_key):
                    success = False

            # 从文件系统删除
            if self.file_cache:
                self.file_cache.invalidate(dataset_id, algorithm)

        # 否则批量删除
        else:
            # 清空内存缓存
            self.memory_cache.clear()

            # 生成Redis键模式
            if self.redis_cache and self.redis_cache.is_available():
                pattern = f"{self.key_prefix}*"
                if dataset_id:
                    pattern = f"{self.key_prefix}{dataset_id}*"
                if algorithm:
                    pattern = f"{pattern}*{algorithm}*"
                self.redis_cache.clear(pattern=pattern)

            # 清空文件缓存
            if self.file_cache:
                self.file_cache.invalidate(dataset_id, algorithm)

        return success

    def clear_all(self) -> bool:
        """
        清空所有缓存

        Returns:
            是否成功
        """
        self.memory_cache.clear()

        if self.redis_cache and self.redis_cache.is_available():
            self.redis_cache.clear()

        if self.file_cache:
            self.file_cache.clear_all()

        print("[Cache] 所有缓存已清空")
        return True

    def get_stats(self) -> Dict[str, Any]:
        """
        获取缓存统计信息

        Returns:
            统计信息字典
        """
        stats = {
            'memory': self.memory_cache.get_stats(),
            'redis': self.redis_cache.get_stats() if self.redis_cache else {'available': False, 'type': 'redis'},
            'file': {'available': self.file_cache is not None, 'type': 'file'},
            'overall': {
                'levels': 3,
                'memory_enabled': True,
                'redis_enabled': self.redis_cache is not None and self.redis_cache.is_available(),
                'file_enabled': self.file_cache is not None,
            }
        }

        # 计算总体命中率
        memory_stats = stats['memory']
        redis_stats = stats['redis']

        total_hits = memory_stats['hits'] + (redis_stats.get('hits', 0) if redis_stats.get('available') else 0)
        total_misses = memory_stats['misses'] + (redis_stats.get('misses', 0) if redis_stats.get('available') else 0)
        total = total_hits + total_misses

        if total > 0:
            stats['overall']['total_hits'] = total_hits
            stats['overall']['total_misses'] = total_misses
            stats['overall']['hit_rate'] = round(total_hits / total, 4)
        else:
            stats['overall']['total_hits'] = 0
            stats['overall']['total_misses'] = 0
            stats['overall']['hit_rate'] = 0

        return stats

    def health_check(self) -> Dict[str, Any]:
        """
        缓存健康检查

        Returns:
            健康状态字典
        """
        status = {
            'memory': {
                'enabled': True,
                'status': 'healthy',
                'size': len(self.memory_cache.cache),
                'maxsize': self.memory_cache.maxsize
            },
            'redis': {
                'enabled': self.redis_cache is not None,
                'status': 'unknown'
            },
            'file': {
                'enabled': self.file_cache is not None,
                'status': 'unknown'
            }
        }

        # 检查Redis
        if self.redis_cache:
            try:
                if self.redis_cache.is_available():
                    status['redis']['status'] = 'healthy'
                    status['redis']['url'] = self.redis_cache.redis_url
                else:
                    status['redis']['status'] = 'unavailable'
            except Exception as e:
                status['redis']['status'] = 'error'
                status['redis']['error'] = str(e)

        # 检查文件缓存
        if self.file_cache:
            try:
                cache_dir = self.file_cache.cache_dir
                if os.path.exists(cache_dir) and os.path.isdir(cache_dir):
                    status['file']['status'] = 'healthy'
                    status['file']['cache_dir'] = cache_dir
                else:
                    status['file']['status'] = 'unavailable'
            except Exception as e:
                status['file']['status'] = 'error'
                status['file']['error'] = str(e)

        return status


# 全局缓存管理器实例
_cache_manager_instance = None


def get_cache_manager() -> CacheManager:
    """
    获取全局缓存管理器实例

    Returns:
        缓存管理器实例
    """
    global _cache_manager_instance
    if _cache_manager_instance is None:
        _cache_manager_instance = CacheManager(
            memory_maxsize=200,  # 增大内存缓存
            redis_url='redis://localhost:6379/0',
            redis_ttl=86400,  # 24小时
            cache_dir=os.path.join(os.path.dirname(__file__), "data", "analysis_cache")
        )
    return _cache_manager_instance


if __name__ == "__main__":
    # 测试缓存管理器
    print("=== 缓存管理器测试 ===")

    try:
        cm = get_cache_manager()
        print(f"缓存管理器初始化成功")

        # 测试健康检查
        health = cm.health_check()
        print(f"健康检查: {health}")

        # 测试统计信息
        stats = cm.get_stats()
        print(f"缓存统计: {stats}")

        print("[PASS] 缓存管理器测试完成")

    except Exception as e:
        print(f"[FAIL] 缓存管理器测试失败: {e}")
        import traceback
        traceback.print_exc()