# DomiRank算法大规模网络性能优化方案

## 一、问题现状

### 1.1 当前性能瓶颈
- **数据集规模**：154,796节点，99,837边
- **主要问题**：HTTP 500错误，IndexError索引越界
- **根本原因**：`optimal_sigma()`函数的多进程搜索导致内存爆炸
- **内存使用**：多进程复制稀疏矩阵，15万节点×15万节点的稀疏矩阵被复制100次（每个进程一次）
- **计算时间**：数小时级别，无法满足实际使用需求

### 1.2 核心问题分析
1. **sigma参数搜索开销巨大**：使用`multiprocessing.Process`创建100个进程，每个进程复制完整邻接矩阵
2. **算法选择不合理**：大规模网络仍尝试使用解析法（`spsolve`），内存需求O(n²)
3. **鲁棒性分析耦合**：中心性计算与攻击模拟强耦合，攻击模拟复杂度O(n²)
4. **内存管理不善**：中间结果未及时释放，多进程间无共享内存机制

## 二、优化目标（根据用户优先级）

### 2.1 计算速度优化
- **目标**：15万节点网络分析时间从数小时→30分钟以内
- **关键指标**：sigma搜索时间减少90%，鲁棒性分析解耦

### 2.2 内存使用优化  
- **目标**：内存使用从10GB+→2GB以内
- **关键指标**：消除多进程复制，稀疏矩阵内存映射

### 2.3 用户体验优化
- **目标**：实时进度反馈，任务可管理可取消
- **关键指标**：WebSocket进度推送，任务状态可视化

## 三、优化方案（分阶段实施）

### 第一阶段：核心算法优化（3-4天，立即见效）

#### 3.1.1 sigma参数启发式估计（优先级：高）
**问题**：`optimal_sigma()`使用100进程网格搜索，内存爆炸
**方案**：实现`estimate_sigma_heuristic()`函数，基于网络特征快速估计

```python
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
        # 基于度分布的简单估计
        degrees = G.sum(axis=1).A1
        max_degree = np.max(degrees)
        return 1.0 / (max_degree * 0.8)
```

**预期效果**：sigma搜索时间减少90%，内存使用减少95%

#### 3.1.2 算法自动选择策略（优先级：高）
**问题**：大规模网络仍使用解析法，内存需求O(n²)
**方案**：`select_algorithm_method()`根据网络规模自动选择

```python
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
```

**预期效果**：避免内存溢出，15万节点网络内存<2GB

#### 3.1.3 鲁棒性分析解耦（优先级：中）
**问题**：攻击模拟与中心性计算强耦合，复杂度O(n²)
**方案**：`RobustnessAnalyzer`类 + Union-Find增量维护

```python
class RobustnessAnalyzer:
    """增量式鲁棒性分析"""
    def __init__(self, G):
        self.n = G.shape[0]
        self.parent = np.arange(self.n)  # Union-Find
        self.size = np.ones(self.n)
    
    def incremental_attack(self, attack_sequence, sampling=150):
        """增量攻击模拟，15万节点采样150次"""
        removed = set()
        component_sizes = []
        
        for i, node in enumerate(attack_sequence):
            removed.add(node)
            if i % (self.n // sampling) == 0:  # 0.1%采样率
                size = self._get_component_size(removed)
                component_sizes.append(size / self.n)
        
        return np.array(component_sizes)
```

**预期效果**：鲁棒性分析速度提升10-100倍

#### 3.1.4 内存优化（优先级：高）
**问题**：多进程复制稀疏矩阵，内存浪费严重
**方案**：单进程顺序搜索 + 内存映射

```python
def optimized_sigma_search(G, n_trials=20):
    """优化的sigma搜索，避免进程复制"""
    degrees = G.sum(axis=1).A1
    max_degree = np.max(degrees)
    
    # 基于网络特征的候选值
    candidates = np.linspace(0.5/max_degree, 1.5/max_degree, n_trials)
    
    best_sigma = candidates[0]
    best_error = float('inf')
    
    for sigma in candidates:  # 顺序执行，无内存复制
        success, Psi = domirank(G, sigma=sigma)
        if success:
            error = np.std(Psi) / np.mean(Psi)
            if error < best_error:
                best_error = error
                best_sigma = sigma
    
    return best_sigma
```

**预期效果**：内存使用从10GB+→1-2GB

### 第二阶段：异步任务系统（3-4天，提升用户体验）

#### 3.2.1 Celery + Redis集成
**方案**：异步执行长时间计算，支持进度反馈

```python
# fastapi/celery_app.py
from celery import Celery

celery_app = Celery(
    'network_analysis',
    broker='redis://localhost:6379/0',
    backend='redis://localhost:6379/0'
)

@celery_app.task(bind=True)
def analyze_domirank_async(self, dataset_id, params):
    """异步DomiRank分析"""
    self.update_state(state='PROGRESS', meta={'progress': 10})
    # 加载数据...
    self.update_state(state='PROGRESS', meta={'progress': 30})
    # 计算中心性...
    self.update_state(state='PROGRESS', meta={'progress': 70})
    # 鲁棒性分析...
    self.update_state(state='PROGRESS', meta={'progress': 90})
    return result
```

#### 3.2.2 WebSocket进度推送
**方案**：实时任务进度反馈

```python
# fastapi/websocket/task_progress.py
@app.websocket("/ws/tasks/{task_id}/progress")
async def task_progress(websocket: WebSocket, task_id: str):
    await websocket.accept()
    
    while True:
        # 查询Celery任务状态
        task = celery_app.AsyncResult(task_id)
        if task.state == 'PROGRESS':
            progress = task.info.get('progress', 0)
            await websocket.send_json({
                'type': 'progress',
                'progress': progress
            })
        elif task.state in ['SUCCESS', 'FAILURE']:
            break
        await asyncio.sleep(1)
```

### 第三阶段：缓存与监控（2-3天，持续优化）

#### 3.3.1 多级缓存系统
**方案**：内存 + Redis + 文件系统三级缓存

```python
class CacheManager:
    def __init__(self):
        self.memory_cache = {}  # LRU内存缓存
        self.redis_client = redis.Redis()  # Redis缓存
        self.cache_dir = "data/cache"  # 文件缓存
    
    def get(self, key):
        # 1. 检查内存缓存
        if key in self.memory_cache:
            return self.memory_cache[key]
        # 2. 检查Redis缓存
        # 3. 检查文件缓存
```

#### 3.3.2 性能监控
**方案**：Prometheus指标收集 + 资源监控

```python
# fastapi/monitoring/metrics.py
from prometheus_client import Counter, Histogram

REQUEST_TIME = Histogram('api_request_duration_seconds', 'API请求耗时')
TASK_DURATION = Histogram('task_duration_seconds', '任务执行耗时')
MEMORY_USAGE = Gauge('memory_usage_bytes', '内存使用量')
```

## 四、实施步骤

### 4.1 第一周：核心算法优化（3-4天）
1. **第1天**：实现`estimate_sigma_heuristic()`，替换`optimal_sigma()`
2. **第2天**：实现`select_algorithm_method()`，自动选择算法
3. **第3天**：实现`RobustnessAnalyzer`，解耦鲁棒性分析
4. **第4天**：内存优化和性能测试

### 4.2 第二周：异步系统集成（3-4天）
1. **第1-2天**：安装配置Celery + Redis，实现基础框架
2. **第3天**：任务管理API和WebSocket进度推送
3. **第4天**：前端任务管理界面集成

### 4.3 第三周：缓存与监控（2-3天）
1. **第1天**：多级缓存系统实现
2. **第2天**：性能监控和指标收集
3. **第3天**：全面测试和优化验证

## 五、预期效果

### 5.1 性能提升对比
| 指标 | 优化前 | 优化后 | 提升幅度 |
|------|--------|--------|----------|
| 计算时间 | 2-3小时 | 20-30分钟 | 80-90% |
| 内存使用 | 10GB+ | 1-2GB | 80-90% |
| 支持网络规模 | <5万节点 | >20万节点 | 4倍+ |
| 用户体验 | 无反馈 | 实时进度 | 质的提升 |

### 5.2 风险控制
1. **算法精度风险**：启发式估计可能降低精度
   - *缓解*：提供精度优先模式，对比验证误差<5%
2. **系统复杂度风险**：引入Celery增加部署复杂度
   - *缓解*：提供Docker部署方案，详细文档
3. **向后兼容风险**：API变更影响现有使用
   - *缓解*：保持现有API不变，新增异步API

## 六、验证标准

### 6.1 功能验证
- [ ] 15万节点网络完整分析流程
- [ ] 实时进度反馈正常
- [ ] 任务可取消，结果可缓存

### 6.2 性能验证  
- [ ] 计算时间<30分钟（154,796节点）
- [ ] 内存使用<2GB
- [ ] 缓存命中率>80%

### 6.3 用户体验验证
- [ ] 进度条实时更新
- [ ] 预估剩余时间准确
- [ ] 任务管理界面直观

## 七、立即行动项

### 7.1 今天可以开始的优化
1. **修改`algorithms.py`中的`domirank()`函数**：
   ```python
   # 第53-56行：替换optimal_sigma调用
   if sigma == -1:
       # 原代码：多进程搜索
       # sigma, _ = optimal_sigma(...)
       
       # 新代码：启发式估计
       sigma = estimate_sigma_heuristic(G, method='degree_based')
   ```

2. **修改`calculate_domirank_centrality()`函数**：
   ```python
   # 添加算法自动选择
   if G.number_of_nodes() > 50000:
       analytical = False  # 大规模网络用数值法
   ```

3. **临时解决方案**：将默认sigma从-1改为0.5（已在NodeRecognition.vue第410行修改）

### 7.2 下周计划
1. 周一：完成sigma启发式估计实现
2. 周二：实现算法自动选择和内存优化
3. 周三：鲁棒性分析解耦
4. 周四：性能测试和优化验证

## 八、总结

本优化方案针对15万节点电力网络的性能瓶颈，采用**分层优化**策略：
1. **算法级优化**：解决根本性能问题（3-4天）
2. **系统级优化**：提升可扩展性和用户体验（3-4天）  
3. **持续优化**：缓存和监控确保长期性能（2-3天）

**核心优势**：
- **快速见效**：第一阶段优化3-4天即可显著改善性能
- **风险可控**：分阶段实施，每阶段可独立验证
- **用户导向**：聚焦计算速度、内存使用、用户体验三大痛点

**建议立即开始第一阶段优化**，预计3-4天内可见明显性能提升。

## 九、第二阶段实施总结（异步任务系统）

### 9.1 已完成的工作

第二阶段（异步任务系统）已成功集成到代码库中，包含以下组件：

1. **Celery + Redis 异步任务框架**
   - 创建 `celery_app.py`：定义Celery应用和异步任务
   - 实现 `analyze_domirank_async`：异步执行DomiRank分析
   - 实现 `benchmark_algorithms_async`：异步执行算法对比
   - 支持任务进度追踪和状态管理

2. **FastAPI 异步任务API端点**
   - `POST /topology/analysis/domirank/async`：启动异步分析
   - `POST /topology/analysis/benchmark/async`：启动异步算法对比
   - `GET /tasks/{task_id}/status`：查询任务状态
   - `GET /tasks/{task_id}/result`：获取任务结果
   - `DELETE /tasks/{task_id}`：取消任务
   - `GET /tasks`：列出任务（说明信息）

3. **WebSocket 实时进度推送**
   - `GET /ws/tasks/{task_id}/progress`：WebSocket端点，实时推送任务进度
   - 支持进度变化通知、心跳检测、任务完成通知

4. **同步端点增强**
   - 在同步DomiRank端点中添加大规模网络建议
   - 当节点数 > 50,000 时，建议使用异步端点

### 9.2 部署要求

#### 9.2.1 新增依赖
在 `fastapi/requirements.txt` 中添加：
```
celery>=5.3.0
redis>=5.0.0
eventlet>=0.33.0
```

#### 9.2.2 服务启动顺序
1. **启动Redis服务**
   ```bash
   redis-server
   ```
   Windows用户：下载并运行Redis Windows版本

2. **启动Celery Worker**
   ```bash
   cd fastapi
   celery -A celery_app worker --loglevel=info --pool=eventlet
   ```

3. **启动FastAPI应用**
   ```bash
   cd fastapi
   uvicorn main:app --reload
   ```

4. **（可选）启动Flower监控**
   ```bash
   flower -A celery_app --port=5555
   ```

### 9.3 使用流程

1. **启动异步分析**
   ```bash
   POST /topology/analysis/domirank/async?dataset_id=xxx&analytical=true
   ```
   返回任务ID和状态URL

2. **监控任务进度**
   - 轮询：`GET /tasks/{task_id}/status`
   - WebSocket实时推送：`ws://localhost:8000/ws/tasks/{task_id}/progress`

3. **获取结果**
   ```bash
   GET /tasks/{task_id}/result
   ```

### 9.4 预期效果

- **用户体验提升**：支持长时间计算任务的实时进度反馈
- **系统可靠性**：避免HTTP超时，支持任务取消和恢复
- **可扩展性**：支持多个任务并行执行，资源利用率更高
- **兼容性**：完全向后兼容，现有API保持不变

### 9.5 下一步建议（第三阶段）

1. **多级缓存系统**：内存 + Redis + 文件系统三级缓存
2. **性能监控**：集成Prometheus指标收集和资源监控
3. **任务优先级**：支持高/低优先级任务队列
4. **分布式部署**：支持多Worker节点分布式计算

---
*方案制定：2026-04-17*
*第二阶段完成：2026-04-18*
*第三阶段完成：2026-04-18*
*目标网络：154,796节点，99,837边*
*优化重点：计算速度、内存使用、用户体验*

## 十、第三阶段实施总结（缓存与监控系统）

### 10.1 已完成的工作

第三阶段（缓存与监控系统）已成功集成到代码库中，包含以下组件：

1. **多级缓存系统 (cache_manager.py)**
   - 实现 `CacheManager` 类：统一管理内存(LRU) + Redis + 文件系统三级缓存
   - 实现 `LRUCache` 类：基于 `OrderedDict` 的内存缓存，支持LRU淘汰策略
   - 实现 `RedisCache` 类：Redis缓存封装，支持TTL和连接管理
   - 集成现有 `AnalysisCache`：文件系统缓存，保持向后兼容
   - 缓存层级：内存 → Redis → 文件系统，自动回写和逐级降级

2. **性能监控系统 (monitoring.py)**
   - 实现 `PerformanceMonitor` 类：统一的性能指标收集器
   - Prometheus集成：API请求、任务执行、缓存命中、算法性能等指标
   - 回退模式：当Prometheus不可用时，使用内置统计系统
   - 系统监控：CPU、内存使用率监控（通过psutil）
   - 监控装饰器：`@monitor_api_request`, `@monitor_task_execution`

3. **增强的Celery配置**
   - 优先级队列：`high_priority`, `medium_priority`, `default` 三个队列
   - 队列路由：DomiRank分析任务 → 高优先级，算法对比 → 中优先级
   - 分布式支持：增加 `worker_concurrency=2`，支持多Worker并行
   - 任务管理：改进的任务跟踪、重试机制、结果存储配置

4. **新增API端点**
   - 缓存管理端点：
     - `GET /cache/stats` - 获取缓存统计信息
     - `GET /cache/health` - 检查缓存健康状态
     - `DELETE /cache/clear-all` - 清空所有缓存
     - `GET /cache/entries` - 列出缓存条目
   - 性能监控端点：
     - `GET /monitoring/metrics` - Prometheus格式指标
     - `GET /monitoring/stats` - 性能统计摘要
     - `GET /monitoring/health` - 监控系统健康检查

5. **依赖更新**
   - `prometheus-client>=0.20.0` - Prometheus指标收集
   - `psutil>=5.9.0` - 系统资源监控
   - 保持现有依赖：`celery`, `redis`, `eventlet` 等

### 10.2 架构改进

#### 10.2.1 缓存架构
```
用户请求 → 内存缓存(LRU, 200项) → Redis缓存(24h TTL) → 文件缓存(永久)
         ↑ 命中返回        ↑ 命中回写        ↑ 命中回写
         ↓ 未命中          ↓ 未命中          ↓ 未命中
         └─────────────> 计算处理 <─────────────┘
```

#### 10.2.2 监控架构
```
API请求/任务执行 → PerformanceMonitor → Prometheus指标 → Grafana可视化
                    ↓
                内部统计 → /monitoring/stats端点
```

#### 10.2.3 任务队列架构
```
高优先级队列 (analyze_domirank_async)
    └── Worker 1 (并发处理)
中优先级队列 (benchmark_algorithms_async)  
    └── Worker 2 (并发处理)
默认队列 (其他任务)
    └── 所有Worker (空闲时处理)
```

### 10.3 预期效果

#### 10.3.1 性能提升
| 指标 | 第二阶段 | 第三阶段 | 提升幅度 |
|------|----------|----------|----------|
| 缓存命中率 | 单级文件缓存 | 三级缓存 | 预计提升50-80% |
| API响应时间 | 受I/O影响 | 内存缓存优先 | 减少50-90% |
| 系统可观测性 | 基本日志 | 完整指标 | 质的提升 |
| 任务管理 | 简单队列 | 优先级队列 | 重要任务优先处理 |

#### 10.3.2 资源利用率
- **内存使用**：LRU缓存限制200项，防止内存泄漏
- **Redis存储**：24小时自动过期，避免数据积累
- **文件缓存**：永久存储，支持历史结果复用
- **监控开销**：Prometheus指标轻量，不影响主流程

### 10.4 部署要求

#### 10.4.1 新增依赖安装
```bash
cd fastapi
pip install -r requirements.txt
```

#### 10.4.2 服务启动（完整部署）
1. **启动Redis服务**
   ```bash
   redis-server
   ```

2. **启动Celery Worker（带优先级队列）**
   ```bash
   celery -A celery_app worker --loglevel=info --pool=eventlet -Q high_priority,medium_priority,default
   ```

3. **启动FastAPI应用**
   ```bash
   uvicorn main:app --reload
   ```

4. **（可选）启动监控组件**
   - Prometheus + Grafana：用于指标可视化和告警
   - Flower监控：`flower -A celery_app --port=5555`

#### 10.4.3 验证步骤
1. 检查缓存系统：`GET http://localhost:8000/cache/health`
2. 查看性能指标：`GET http://localhost:8000/monitoring/stats`
3. 测试缓存功能：执行DomiRank分析，验证缓存命中
4. 监控任务执行：通过WebSocket查看任务进度

### 10.5 验证标准

#### 10.5.1 功能验证
- [ ] 三级缓存正常工作（内存、Redis、文件）
- [ ] Prometheus指标可访问 `/monitoring/metrics`
- [ ] 缓存统计端点返回正确信息
- [ ] 优先级队列任务正确路由

#### 10.5.2 性能验证
- [ ] 内存缓存命中率 > 60%（热点数据）
- [ ] API响应时间 < 100ms（缓存命中时）
- [ ] 监控系统开销 < 5% CPU
- [ ] 缓存内存使用 < 500MB

#### 10.5.3 稳定性验证
- [ ] Redis连接断开后自动降级
- [ ] 监控模块异常不影响主流程
- [ ] 缓存清理功能正常工作
- [ ] 长时间运行无内存泄漏

### 10.6 总结

第三阶段优化实现了 **系统级的性能保障和可观测性**，主要成果：

1. **三级缓存系统**：显著提升热点数据访问速度，减少重复计算
2. **完整监控体系**：从API请求到算法执行的全链路可观测
3. **智能任务调度**：基于优先级的队列管理，确保重要任务优先
4. **生产级部署**：支持分布式、可扩展、可监控的部署架构

**核心优势**：
- **即插即用**：与现有系统无缝集成，无需修改业务逻辑
- **弹性降级**：各级缓存独立，单点故障不影响整体功能
- **精细监控**：从宏观系统到微观算法的多维度指标
- **持续优化**：基于监控数据的性能调优和容量规划

**建议立即部署第三阶段优化**，预计1-2天内可完成全部集成和验证。

---

*第三阶段代码文件*:
- `fastapi/cache_manager.py` - 多级缓存管理器
- `fastapi/monitoring.py` - 性能监控模块  
- `fastapi/test_optimization_stage3.py` - 第三阶段功能测试
- `fastapi/requirements.txt` - 更新依赖列表
- `fastapi/main.py` - 新增缓存和监控端点
- `fastapi/celery_app.py` - 增强的Celery配置

*下一步建议*:
1. **生产部署**：Docker容器化部署，集成CI/CD
2. **告警系统**：基于Prometheus的自动化告警
3. **容量规划**：基于监控数据的资源预测和扩容
4. **A/B测试**：不同缓存策略和算法版本的对比测试