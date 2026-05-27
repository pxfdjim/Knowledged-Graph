<template>

  <div class="page">
    <div class="page-header">
      <h2>关键节点算法分析</h2>
      <div class="dataset-section">
        <label for="dataset-select">选择拓扑数据集:</label>
        <select
          id="dataset-select"
          v-model="selectedDatasetId"
          class="dataset-select"
          @change="onDatasetChange"
        >
          <option value="">-- 请选择数据集 --</option>
          <option
            v-for="dataset in datasets"
            :key="dataset.dataset_id"
            :value="dataset.dataset_id"
          >
            {{ dataset.name || '未命名数据集' }} ({{ dataset.feature_count || 0 }}个要素)
          </option>
        </select>
        <button
          v-if="selectedDatasetId"
          class="btn-load-dataset"
          @click="loadSelectedDataset"
          :disabled="loadingDataset"
        >
          加载数据集
        </button>
      </div>
    </div>

    <div v-if="loadingAnalysis || loadingBenchmark" class="loading-overlay">
      <div class="loading-spinner-large"></div>
      <p>正在分析中，请稍候...</p>
      <p class="loading-details" v-if="analysisProgress">{{ analysisProgress }}</p>
    </div>

    <div v-if="errorMessage" class="error-message">
      <h4>错误信息</h4>
      <p>{{ errorMessage }}</p>
      <button @click="errorMessage = ''" class="btn-dismiss-error">关闭</button>
    </div>

    <div class="layout-container">
      <!-- 左侧：控制和配置面板 -->
      <div class="left-panel">
        <div v-if="currentDatasetInfo" class="panel-section">
          <h3>当前数据集信息</h3>
          <div class="dataset-details">
            <div class="dataset-row">
              <span class="dataset-label">名称:</span>
              <span class="dataset-value">{{ currentDatasetInfo.dataset_info?.name || '未命名' }}</span>
            </div>
            <div class="dataset-row">
              <span class="dataset-label">节点数:</span>
              <span class="dataset-value">{{ currentDatasetInfo.summary?.node_count || 0 }}</span>
            </div>
            <div class="dataset-row">
              <span class="dataset-label">边数:</span>
              <span class="dataset-value">{{ currentDatasetInfo.summary?.edge_count || 0 }}</span>
            </div>
            <div class="dataset-row">
              <span class="dataset-label">总要素数:</span>
              <span class="dataset-value">{{ currentDatasetInfo.summary?.total_features || 0 }}</span>
            </div>
          </div>
        </div>

        <div v-if="currentDatasetInfo" class="panel-section">
          <h3>算法参数配置</h3>
          <div class="algorithm-form">
            <div class="form-row">
              <label for="analytical">分析方法:</label>
              <select id="analytical" v-model="algorithmParams.analytical">
                <option :value="true">解析方法（快速）</option>
                <option :value="false">数值方法（精确）</option>
              </select>
            </div>

            <div class="form-row">
              <label for="sigma">Sigma参数:</label>
              <input
                id="sigma"
                v-model.number="algorithmParams.sigma"
                type="number"
                step="any"
                placeholder="自动计算（-1）"
              />
            </div>

            <div v-if="!algorithmParams.analytical" class="form-row">
              <label for="dt">步长（dt）:</label>
              <input id="dt" v-model.number="algorithmParams.dt" type="number" step="0.01" min="0.01" max="1" />
            </div>

            <div class="form-row">
              <label for="epsilon">收敛精度:</label>
              <input id="epsilon" v-model.number="algorithmParams.epsilon" type="number" step="1e-7" min="1e-10" max="0.001" />
            </div>

            <div class="form-row">
              <label for="max_iter">最大迭代:</label>
              <input id="max_iter" v-model.number="algorithmParams.max_iter" type="number" min="100" max="10000" />
            </div>

            <!-- 语义参数配置折叠面板 -->
            <div class="semantic-section">
              <div class="semantic-header" @click="showSemanticConfig = !showSemanticConfig">
                <span class="semantic-toggle-icon">{{ showSemanticConfig ? '▼' : '▶' }}</span>
                <span class="semantic-title">语义参数配置</span>
                <span class="semantic-badge" v-if="algorithmParams.use_semantic">已启用</span>
              </div>
              <div v-if="showSemanticConfig" class="semantic-body">
                <div class="form-row">
                  <label class="switch-label">
                    <span>启用语义加权</span>
                  </label>
                  <label class="switch">
                    <input type="checkbox" v-model="algorithmParams.use_semantic" />
                    <span class="switch-slider"></span>
                  </label>
                </div>
                <div v-if="algorithmParams.use_semantic" class="semantic-params">
                  <div class="form-row">
                    <label for="alpha">语义系数 (α):</label>
                    <div class="slider-group">
                      <input id="alpha" v-model.number="algorithmParams.alpha" type="range" min="0" max="1" step="0.05" />
                      <span class="slider-value">{{ algorithmParams.alpha.toFixed(2) }}</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <div class="form-actions">
              <button class="btn-run-analysis" @click="runAnalysis" :disabled="loadingAnalysis || !selectedDatasetId">
                <span v-if="loadingAnalysis">分析中...</span><span v-else>执行STFRank分析</span>
              </button>
              <button class="btn-benchmark" @click="runBenchmark" :disabled="loadingBenchmark || !selectedDatasetId">
                <span v-if="loadingBenchmark">对比中...</span><span v-else>算法对比分析</span>
              </button>
              <button v-if="analysisResults" class="btn-clear-cache" @click="clearCache" :disabled="clearingCache">
                <span v-if="clearingCache">清理中...</span><span v-else>清空缓存</span>
              </button>
            </div>
          </div>
        </div>

        <div v-if="benchmarkResults" class="panel-section">
          <h3>算法对比结果</h3>
          <div class="benchmark-summary-small">
            <div>耗时: {{ benchmarkResults.statistics?.computation_time || 0 }}秒</div>
          </div>
          <div class="benchmark-table-wrapper-small">
            <table class="benchmark-table">
              <thead>
                <tr>
                  <th>算法</th>
                  <th>前10匹配</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(result, algorithm) in benchmarkResults.algorithm_comparison || {}" :key="algorithm">
                  <td>{{ algorithm }}</td>
                  <td>
                    <span v-if="result.status === 'success' && result.top_nodes">
                      {{ getTopNodesMatch(algorithm) }}
                    </span>
                    <span v-else>-</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <!-- 右侧：地图与分析结果 -->
      <div class="right-panel">
        <div class="map-container-wrapper">
          <div v-if="!analysisResults" class="map-placeholder">
            <p>请先加载数据集并执行STFRank分析以查看关键节点分布</p>
          </div>
          <TopologyMap
            v-else
            :datasetId="analysisResults?.dataset_id"
            :highlightNodeIds="highlightedNodeIds"
            :autoFitBounds="false"
            :includeEdges="true"
            :showControls="true"
            @node-click="handleMapNodeClick"
            @viewport-change="handleMapViewportChange"
            @map-initialized="handleMapInitialized"
            ref="topologyMapRef"
            class="map-container"
          />
          
          <div class="map-overlay-tools" v-if="analysisResults">
            <div class="map-legend">
              <div class="legend-item"><span class="legend-color" style="background:#ffff00"></span> Top 10</div>
              <div class="legend-item"><span class="legend-color" style="background:#9c27b0"></span> Top 11-50</div>
              <div class="legend-item"><span class="legend-color" style="background:#2196f3"></span> Top 51-200</div>
              <div class="legend-item"><span class="legend-color" style="background:#1677ff"></span> 普通</div>
            </div>
            <button @click="resetMapView" class="control-btn secondary overlay-btn">
              <span class="control-icon">↺</span> 重置视图
            </button>
          </div>

          <!-- 浮动的节点详情面板 -->
          <div v-if="selectedNodeDetails" class="floating-node-details">
            <div class="node-details-header">
              <h4>节点详情: {{ selectedNodeDetails.node_name || '未命名节点' }}</h4>
              <button @click="clearSelectedNode" class="close-details-btn">×</button>
            </div>
            <div class="node-details-content">
              <div class="node-detail-row">
                <span class="detail-label">排名:</span>
                <span class="detail-value" :class="{ 'top-rank': selectedNodeDetails.rank <= 10 }">
                  {{ selectedNodeDetails.rank }}
                  <span v-if="selectedNodeDetails.rank <= 10" class="rank-badge">Top {{ selectedNodeDetails.rank }}</span>
                </span>
              </div>
              <div v-if="selectedNodeDetails.centrality_value !== undefined && selectedNodeDetails.centrality_value !== null" class="node-detail-row">
                <span class="detail-label">STFRank:</span>
                <span class="detail-value">{{ selectedNodeDetails.centrality_value?.toFixed(6) }}</span>
              </div>
              <div v-if="selectedNodeDetails.voltage_kv" class="node-detail-row">
                <span class="detail-label">电压(kV):</span>
                <span class="detail-value">{{ selectedNodeDetails.voltage_kv }}</span>
              </div>
              <div v-if="selectedNodeDetails.node_type" class="node-detail-row">
                <span class="detail-label">类型:</span>
                <span class="detail-value">{{ selectedNodeDetails.node_type }}</span>
              </div>
              <div class="node-detail-row actions-row">
                <button v-if="selectedNodeDetails.rank" @click="scrollToRank(selectedNodeDetails.rank)" class="btn-jump-to-rank">
                  查看排名
                </button>
              </div>
            </div>
          </div>
        </div>

        <div class="results-area" v-if="analysisResults">
          <div class="results-tabs">
            <div class="tabs-header">
              <button
                v-for="tab in tabs.filter(t => t.id !== 'map')"
                :key="tab.id"
                :class="['tab-button', { active: activeTab === tab.id }]"
                @click="activeTab = tab.id"
              >
                {{ tab.label }}
              </button>
            </div>

            <div class="tab-content scrollable-tab">
              <!-- 节点排名 -->
              <div v-if="activeTab === 'ranking'" class="ranking-table-container">
                <div class="table-controls">
                  <label>显示节点数:</label>
                  <input v-model.number="rankingLimit" type="number" min="10" max="1000" step="10" />
                  <button @click="exportRankingCSV" class="btn-export">导出CSV</button>
                </div>
                <div class="ranking-table-wrapper">
                  <table class="ranking-table">
                    <thead>
                      <tr>
                        <th @click="sortBy('rank')">排名</th>
                        <th @click="sortBy('node_name')">名称</th>
                        <th @click="sortBy('voltage_kv')">电压(kV)</th>
                        <th @click="sortBy('centrality_value')">STFRank值</th>
                        <th>操作</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="node in sortedCentralityResults" :key="node.node_id" :class="{ 'top-node': node.rank <= 10 }">
                        <td>{{ node.rank }}</td>
                        <td>{{ node.node_name || '未命名' }}</td>
                        <td>
                          <span v-if="node.voltage_kv" :class="['voltage-badge', getVoltageLevel(node.voltage_kv)]">
                            {{ formatVoltage(node.voltage_kv) }}
                          </span>
                          <span v-else class="no-data">-</span>
                        </td>
                        <td>{{ node.centrality_value.toFixed(6) }}</td>
                        <td>
                          <button class="btn-highlight" @click="highlightNode(node.node_id)">地图定位</button>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>

              <!-- 网络指标 -->
              <div v-show="activeTab === 'metrics'" class="metrics-container">
                <div class="metrics-grid">
                  <div class="metric-card">
                    <h4>连通性</h4>
                    <div class="metric-value">{{ analysisResults.statistics?.largest_component_size || 0 }}</div>
                    <div class="metric-desc">占 {{ getComponentRatio() }}%</div>
                  </div>
                  <div class="metric-card">
                    <h4>网络密度</h4>
                    <div class="metric-value">{{ analysisResults.statistics?.network_density?.toFixed(6) || '0' }}</div>
                  </div>
                  <div class="metric-card">
                    <h4>鲁棒性评分</h4>
                    <div class="metric-value" v-if="robustnessData">{{ getRobustnessScore() }}%</div>
                  </div>
                  <div class="metric-card">
                    <h4>计算时间</h4>
                    <div class="metric-value">{{ analysisResults.statistics?.computation_time || 0 }}s</div>
                  </div>
                </div>
                <div v-if="robustnessData" class="robustness-chart-container">
                  <h4>网络鲁棒性曲线</h4>
                  <div v-show="chartLoading" class="chart-loading"><div class="loading-spinner"></div></div>
                  <div v-show="!chartLoading && !chartError" ref="chartRef" class="robustness-chart" style="width: 100%; height: 300px;"></div>
                </div>
              </div>

              <!-- 参数信息 -->
              <div v-if="activeTab === 'parameters'" class="parameters-container">
                <div class="parameters-grid">
                  <div class="parameter-item" v-for="(value, key) in algorithmParams" :key="key">
                    <span class="param-label">{{ formatParamKey(key) }}:</span>
                    <span class="param-value">{{ formatParamValue(key, value) }}</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

</template>

<script setup>

import { ref, computed, onMounted, watch, onBeforeUnmount } from 'vue'
import { useTopologyStore } from '@/stores/topology.store'
import 'leaflet/dist/leaflet.css'
import TopologyMap from '@/components/maps/TopologyMap.vue'
import * as echarts from 'echarts'

const topologyStore = useTopologyStore()
const API_BASE = 'http://localhost:8000'

// 地图相关变量
const topologyMapRef = ref(null)
const selectedNodeDetails = ref(null)

// 图表相关变量
const chartRef = ref(null)
const chartLoading = ref(false)
const chartError = ref('')
let chartInstance = null
let resizeListener = null

// 数据集相关
const selectedDatasetId = computed({
  get: () => topologyStore.selectedDatasetId,
  set: (value) => topologyStore.setSelectedDatasetId(value)
})
const loadingDataset = ref(false)
const currentDatasetInfo = ref(null)

// 算法参数
const algorithmParams = ref({
  analytical: true,
  sigma: -1,  // 默认自动计算，避免大型网络发散
  dt: 0.1,
  epsilon: 1e-5,
  max_iter: 1000,
  check_step: 10,
  use_semantic: false,
  alpha: 0.3
})

// 语义参数配置面板是否展开
const showSemanticConfig = ref(false)

// 分析状态
const loadingAnalysis = ref(false)
const loadingBenchmark = ref(false)
const clearingCache = ref(false)
const analysisProgress = ref('')
const errorMessage = ref('')

// 分析结果
const analysisResults = computed(() => topologyStore.analysisResults)
const benchmarkResults = computed(() => topologyStore.benchmarkResults)
const robustnessData = computed(() => analysisResults.value?.robustness_analysis)

// 地图高亮节点
const highlightedNodeIds = computed(() => {
  return analysisResults.value?.centrality_results
    ?.slice(0, 200) // 最多显示前200个节点
    .map(node => node.node_id) || []
})
const keyNodesBounds = ref(null)

// 界面状态
const activeTab = ref('ranking')
const rankingLimit = ref(50)
const sortField = ref('rank')
const sortDirection = ref('asc')

const tabs = [
  { id: 'ranking', label: '节点排名' },
  { id: 'metrics', label: '网络指标' },
  { id: 'parameters', label: '参数信息' }
]

// 地图事件处理函数
// 显示节点详细信息
function showNodeDetails(nodeId, options = {}) {
  const { isHighlighted = false, rank = null, properties = {}, latlng = null } = options

  // 首先尝试从分析结果中查找节点数据
  let nodeData = findNodeData(nodeId)

  // 合并数据：优先使用分析结果，补充properties中的数据
  const mergedData = {
    // 基础信息
    node_id: nodeId,
    rank: nodeData?.rank || rank || findNodeRank(nodeId),
    centrality_value: nodeData?.centrality_value,
    node_name: nodeData?.node_name || properties?.name || properties?.node_name || '未命名节点',

    // 语义评分（从API结果获取）
    intrinsic_importance: nodeData?.intrinsic_importance,

    // 从properties中提取信息
    node_type: nodeData?.node_type || properties?.node_type || properties?.nodeType || '',
    voltage_kv: nodeData?.voltage_kv || properties?.voltage_kv || properties?.voltage,
    capacity_mw: nodeData?.capacity_mw || properties?.capacity_mw || properties?.capacity,
    frequency_hz: nodeData?.frequency_hz || properties?.frequency_hz,
    rating_mva: nodeData?.rating_mva || properties?.rating_mva,
    type_weight: nodeData?.type_weight || properties?.type_weight,

    // 位置信息
    latitude: nodeData?.latitude || properties?.latitude || (latlng ? latlng[0] : null),
    longitude: nodeData?.longitude || properties?.longitude || (latlng ? latlng[1] : null),
    geometry_wkt: nodeData?.geometry_wkt || properties?.geometry_wkt,

    // 其他信息
    isHighlighted: isHighlighted || false,
    properties: properties // 保存原始properties用于扩展显示
  }

  selectedNodeDetails.value = mergedData
  console.log('显示节点详情:', mergedData)

  return mergedData
}

function handleMapNodeClick(event) {
  const { nodeId, isHighlighted, rank, properties, latlng } = event
  console.log('地图节点点击:', nodeId, isHighlighted ? `排名: ${rank}` : '', 'properties:', properties)

  const nodeDetails = showNodeDetails(nodeId, { isHighlighted, rank, properties, latlng })

  // 如果节点有位置信息，尝试飞到这个节点
  if (nodeDetails.latitude && nodeDetails.longitude && topologyMapRef.value) {
    // 延迟执行，确保UI更新完成
    setTimeout(() => {
      const targetZoom = nodeDetails.isHighlighted ? 16 : 14
      console.log(`飞向节点位置: [${nodeDetails.latitude}, ${nodeDetails.longitude}], zoom: ${targetZoom}`)
      topologyMapRef.value.flyTo([nodeDetails.latitude, nodeDetails.longitude], targetZoom)
    }, 100)
  }
}

function handleMapViewportChange(event) {
  const { zoom } = event
  console.log('地图视野变化:', zoom)
  // 可以更新视野统计信息
}

function handleMapInitialized(mapInstance) {
  console.log('地图已初始化:', mapInstance)
  // 可以保存地图实例引用
}

// 根据节点ID查找节点数据
function findNodeData(nodeId) {
  if (!analysisResults.value?.centrality_results) return null
  return analysisResults.value.centrality_results.find(node => node.node_id === nodeId)
}

// 查找节点排名
function findNodeRank(nodeId) {
  if (!analysisResults.value?.centrality_results) return null
  const nodeIndex = analysisResults.value.centrality_results.findIndex(node => node.node_id === nodeId)
  return nodeIndex !== -1 ? nodeIndex + 1 : null
}

// 清除选中的节点详情
function clearSelectedNode() {
  selectedNodeDetails.value = null
}

// 跳转到排名表格中的指定排名
function scrollToRank(rank) {
  if (!analysisResults.value?.centrality_results) {
    console.warn('没有分析结果，无法跳转')
    return
  }

  // 切换到排名标签页
  activeTab.value = 'ranking'

  // 确保显示足够的行数以包含目标排名
  if (rank > rankingLimit.value) {
    rankingLimit.value = Math.max(rankingLimit.value * 2, rank + 10)
  }

  // 查找对应的表格行并滚动到该行
  setTimeout(() => {
    const table = document.querySelector('.ranking-table')
    if (!table) {
      console.warn('未找到排名表格')
      return
    }

    // 查找对应的行（排名从1开始，表格行从0开始）
    const rows = table.querySelectorAll('tbody tr')
    const targetRow = rows[rank - 1] // rank-1 因为数组索引从0开始

    if (targetRow) {
      // 添加高亮效果
      targetRow.classList.add('highlight-row')
      setTimeout(() => {
        targetRow.classList.remove('highlight-row')
      }, 2000)

      // 滚动到该行
      targetRow.scrollIntoView({
        behavior: 'smooth',
        block: 'center'
      })

      console.log(`已滚动到排名 ${rank}`)
    } else {
      console.warn(`未找到排名 ${rank} 对应的行`)
    }
  }, 100)
}

// 从store获取数据集列表
const datasets = computed(() => topologyStore.datasets)

// 计算排序后的中心性结果
const sortedCentralityResults = computed(() => {
  if (!analysisResults.value?.centrality_results) {
    console.warn('centrality_results不存在或为空')
    return []
  }

  if (!Array.isArray(analysisResults.value.centrality_results)) {
    console.warn('centrality_results不是数组:', typeof analysisResults.value.centrality_results)
    return []
  }

  if (analysisResults.value.centrality_results.length === 0) {
    console.warn('centrality_results是空数组')
    return []
  }

  const results = analysisResults.value.centrality_results.slice(0, rankingLimit.value)

  return results.sort((a, b) => {
    const aVal = a[sortField.value]
    const bVal = b[sortField.value]

    if (typeof aVal === 'number' && typeof bVal === 'number') {
      return sortDirection.value === 'asc' ? aVal - bVal : bVal - aVal
    }

    // 字符串比较
    const aStr = String(aVal)
    const bStr = String(bVal)
    return sortDirection.value === 'asc'
      ? aStr.localeCompare(bStr)
      : bStr.localeCompare(aStr)
  })
})

onMounted(() => {
  loadDatasets()
  // 恢复之前选择的数据集
  if (topologyStore.selectedDatasetId) {
    selectedDatasetId.value = topologyStore.selectedDatasetId
    // 自动加载数据集信息，改善用户体验
    setTimeout(() => {
      if (selectedDatasetId.value) {
        loadSelectedDataset()
      }
    }, 100)
  }

  // 检查是否有鲁棒性数据需要显示，如果有则初始化图表
  setTimeout(() => {
    if (robustnessData.value) {
      console.log('组件挂载时发现已有鲁棒性数据，初始化图表')
      initChart()
    } else {
      console.log('组件挂载时没有鲁棒性数据，等待数据加载')
    }
  }, 300)
})

// 清理图表实例和监听器
onBeforeUnmount(() => {
  if (chartInstance) {
    chartInstance.dispose()
    chartInstance = null
  }

  if (resizeListener) {
    window.removeEventListener('resize', resizeListener)
    resizeListener = null
  }
})

// 监听鲁棒性数据变化，更新图表
watch(() => robustnessData.value, (newData) => {
  console.log('鲁棒性数据变化:', { hasData: !!newData, dataKeys: newData ? Object.keys(newData) : [] })

  if (newData) {
    // 检查数据有效性
    const hasComponentData = newData.component_size_evolution && Array.isArray(newData.component_size_evolution)
    const hasLinkData = newData.link_size_evolution && Array.isArray(newData.link_size_evolution)

    console.log('数据有效性检查:', { hasComponentData, hasLinkData,
      componentLength: hasComponentData ? newData.component_size_evolution.length : 0,
      linkLength: hasLinkData ? newData.link_size_evolution.length : 0
    })

    if (!hasComponentData || !hasLinkData) {
      chartError.value = '鲁棒性数据格式不正确，缺少必要字段'
      return
    }

    // 设置加载状态
    chartLoading.value = true
    chartError.value = ''

    if (chartInstance) {
      updateChart()
    } else if (chartRef.value) {
      // 如果图表实例不存在但应该有数据，重新初始化
      initChart()
    } else {
      // 图表容器未准备好，等待下次尝试
      console.warn('图表容器未准备好，等待DOM更新')
      chartLoading.value = false
    }
  } else {
    // 数据被清空，重置图表状态
    chartError.value = ''
    chartLoading.value = false
  }
})

async function loadDatasets() {
  try {
    const res = await fetch(`${API_BASE}/topology/datasets`)
    const data = await res.json()

    if (res.ok && data.code === 200) {
      topologyStore.setDatasets(data.data || [])
    }
  } catch (err) {
    console.warn('加载数据集列表失败:', err)
  }
}

function onDatasetChange() {
  console.log('选择了数据集:', selectedDatasetId.value)
  // 清空当前分析结果，无论是否与之前相同，确保一致性
  if (topologyStore.setAnalysisResults) {
    topologyStore.setAnalysisResults(null)
  } else {
    console.warn('topologyStore.setAnalysisResults 方法不存在，store可能未正确更新')
  }
  if (topologyStore.setBenchmarkResults) {
    topologyStore.setBenchmarkResults(null)
  } else {
    console.warn('topologyStore.setBenchmarkResults 方法不存在，store可能未正确更新')
  }
  // 清空局部UI状态
  currentDatasetInfo.value = null
}

async function loadSelectedDataset() {
  if (!selectedDatasetId.value || loadingDataset.value) return

  loadingDataset.value = true

  try {
    const res = await fetch(`${API_BASE}/topology/summary?dataset_id=${selectedDatasetId.value}`)
    const data = await res.json()

    if (!res.ok) {
      throw new Error(data?.detail || '获取数据集信息失败')
    }

    currentDatasetInfo.value = {
      dataset_info: data.dataset_info,
      summary: data.summary
    }

    // 加载新数据集时，如果分析结果来自不同数据集，清空它们
    if (topologyStore.analysisResults?.dataset_id !== selectedDatasetId.value) {
      if (topologyStore.setAnalysisResults) {
        topologyStore.setAnalysisResults(null)
      } else {
        console.warn('topologyStore.setAnalysisResults 方法不存在，store可能未正确更新，请重启前端开发服务器')
      }
      if (topologyStore.setBenchmarkResults) {
        topologyStore.setBenchmarkResults(null)
      } else {
        console.warn('topologyStore.setBenchmarkResults 方法不存在，store可能未正确更新，请重启前端开发服务器')
      }
    }

    console.log('数据集加载成功！')
  } catch (err) {
    console.error('加载数据集失败:', err)
    errorMessage.value = `加载数据集失败: ${err.message}`
  } finally {
    loadingDataset.value = false
  }
}

async function runAnalysis() {
  if (!selectedDatasetId.value || loadingAnalysis.value) return

  loadingAnalysis.value = true
  analysisProgress.value = '正在加载网络数据...'
  errorMessage.value = ''

  try {
    // 构建查询参数
    const params = new URLSearchParams({
      dataset_id: selectedDatasetId.value,
      analytical: algorithmParams.value.analytical.toString(),
      sigma: algorithmParams.value.sigma.toString(),
      dt: algorithmParams.value.dt.toString(),
      epsilon: algorithmParams.value.epsilon.toString(),
      max_iter: algorithmParams.value.max_iter.toString(),
      check_step: algorithmParams.value.check_step.toString(),
      use_semantic: algorithmParams.value.use_semantic.toString(),
      alpha: algorithmParams.value.alpha.toString()
    })

    analysisProgress.value = '正在执行STFRank分析...'
    console.log('调用STFRank API，参数:', params.toString())
    const res = await fetch(`${API_BASE}/topology/analysis/stfrank?${params.toString()}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      }
    })

    console.log('API响应状态:', res.status, res.statusText)

    if (!res.ok) {
      let errorData = {}
      try {
        const errorText = await res.text()
        console.error('API错误响应文本:', errorText)
        errorData = JSON.parse(errorText)
      } catch (e) {
        console.error('解析错误响应失败:', e)
      }
      throw new Error(errorData.detail || `HTTP ${res.status}: ${res.statusText}`)
    }

    const data = await res.json()

    if (data.code === 200) {
      console.log('API返回数据:', data.data)
      console.log('centrality_results长度:', data.data?.centrality_results?.length || 0)
      if (topologyStore.setAnalysisResults) {
        topologyStore.setAnalysisResults(data.data)
      } else {
        console.error('topologyStore.setAnalysisResults 方法不存在，store可能未正确更新，请重启前端开发服务器')
        // 临时保存到局部变量作为备用
        analysisResults.value = data.data
      }
      analysisProgress.value = '分析完成！'
      console.log('STFRank分析成功:', data.data)
    } else {
      throw new Error(data.message || '分析失败')
    }
  } catch (err) {
    console.error('执行STFRank分析失败:', err)
    errorMessage.value = `分析失败: ${err.message}`
  } finally {
    loadingAnalysis.value = false
    analysisProgress.value = ''
  }
}

async function runBenchmark() {
  if (!selectedDatasetId.value || loadingBenchmark.value) return

  loadingBenchmark.value = true
  analysisProgress.value = '正在执行算法对比分析...'
  errorMessage.value = ''

  try {
    const params = new URLSearchParams({
      dataset_id: selectedDatasetId.value
    })

    const res = await fetch(`${API_BASE}/topology/analysis/benchmark?${params.toString()}`, {
      method: 'POST'
    })

    if (!res.ok) {
      const errorData = await res.json().catch(() => ({}))
      throw new Error(errorData.detail || `HTTP ${res.status}: ${res.statusText}`)
    }

    const data = await res.json()

    if (data.code === 200) {
      if (topologyStore.setBenchmarkResults) {
        topologyStore.setBenchmarkResults(data.data)
      } else {
        console.error('topologyStore.setBenchmarkResults 方法不存在，store可能未正确更新，请重启前端开发服务器')
        // 临时保存到局部变量作为备用
        benchmarkResults.value = data.data
      }
      analysisProgress.value = '算法对比完成！'
      console.log('算法对比分析成功:', data.data)
    } else {
      throw new Error(data.message || '算法对比失败')
    }
  } catch (err) {
    console.error('执行算法对比分析失败:', err)
    errorMessage.value = `算法对比失败: ${err.message}`
  } finally {
    loadingBenchmark.value = false
    analysisProgress.value = ''
  }
}

async function clearCache() {
  if (clearingCache.value) return

  clearingCache.value = true
  errorMessage.value = ''

  try {
    const params = new URLSearchParams()
    if (selectedDatasetId.value) {
      params.append('dataset_id', selectedDatasetId.value)
    }

    const res = await fetch(`${API_BASE}/topology/analysis/cache?${params.toString()}`, {
      method: 'DELETE'
    })

    if (!res.ok) {
      const errorData = await res.json().catch(() => ({}))
      throw new Error(errorData.detail || `HTTP ${res.status}: ${res.statusText}`)
    }

    const data = await res.json()

    if (data.code === 200) {
      console.log('缓存已清空:', data)
      // 不清除当前显示的结果，只是清除了后台缓存
      alert('缓存已成功清空')
    } else {
      throw new Error(data.message || '清空缓存失败')
    }
  } catch (err) {
    console.error('清空缓存失败:', err)
    errorMessage.value = `清空缓存失败: ${err.message}`
  } finally {
    clearingCache.value = false
  }
}

function sortBy(field) {
  if (sortField.value === field) {
    sortDirection.value = sortDirection.value === 'asc' ? 'desc' : 'asc'
  } else {
    sortField.value = field
    sortDirection.value = 'asc'
  }
}


function formatVoltage(kv) {
  if (kv === null || kv === undefined || kv === '' || isNaN(kv)) return '-'
  const v = Number(kv)
  return Number.isInteger(v) ? v.toString() : v.toFixed(1)
}

function getVoltageLevel(kv) {
  if (!kv) return ''
  const v = Number(kv)
  if (v >= 1000) return 'voltage-uhv'
  if (v >= 750) return 'voltage-ehv'
  if (v >= 500) return 'voltage-hv'
  if (v >= 220) return 'voltage-mv'
  return 'voltage-lv'
}

function exportRankingCSV() {
  if (!analysisResults.value?.centrality_results) {
    alert('没有可导出的数据')
    return
  }

  const headers = ['排名', '节点名称', '电压(kV)', '省份', '城市', 'STFRank值']
  const rows = analysisResults.value.centrality_results.map(node => [
    node.rank,
    node.node_name || '未命名节点',
    formatVoltage(node.voltage_kv),
    node.province || '',
    node.city || '',
    node.centrality_value
  ])

  const csvContent = [
    headers.join(','),
    ...rows.map(row => row.join(','))
  ].join('\n')

  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.setAttribute('href', url)
  link.setAttribute('download', `stfrank_results_${selectedDatasetId.value}_${new Date().toISOString().slice(0,10)}.csv`)
  link.click()

  console.log('CSV导出完成')
}

function formatDate(dateStr) {
  if (!dateStr) return '未知时间'
  const date = new Date(dateStr)
  return date.toLocaleString('zh-CN')
}

function formatParamKey(key) {
  const map = {
    analytical: '分析方法',
    sigma: 'Sigma参数',
    dt: '步长(dt)',
    epsilon: '收敛精度',
    max_iter: '最大迭代次数',
    check_step: '检查间隔'
  }
  return map[key] || key
}

function formatParamValue(key, value) {
  if (key === 'analytical') {
    return value === true ? '解析方法（快速）' : '数值方法（精确）'
  }
  if (key === 'sigma' && value === -1) {
    return '自动计算'
  }
  if (typeof value === 'number' && Math.abs(value) < 0.0001 && value !== 0) {
    // 科学计数法显示小数值
    return value.toExponential(2)
  }
  return value
}

function getComponentRatio() {
  if (!analysisResults.value?.statistics) return 0
  const { largest_component_size, node_count } = analysisResults.value.statistics
  if (!node_count) return 0
  return ((largest_component_size / node_count) * 100).toFixed(1)
}

function getRobustnessScore() {
  if (!robustnessData.value?.component_size_evolution?.length) return 0
  const evolution = robustnessData.value.component_size_evolution
  if (evolution.length < 2) return 0
  // 移除50%节点后的网络保持度
  const midPoint = Math.min(Math.floor(evolution.length * 0.5), evolution.length - 1)
  return (evolution[midPoint] * 100).toFixed(1)
}

function getRobustnessDescription() {
  if (!robustnessData.value) return '鲁棒性分析结果'

  const attackStrategyLength = robustnessData.value.attack_strategy?.length || 0
  const initialNodes = robustnessData.value.initial_nodes
  const componentEvolution = robustnessData.value.component_size_evolution

  // 如果攻击策略长度等于初始节点数，说明是逐步攻击模拟
  if (initialNodes && attackStrategyLength === initialNodes) {
    const steps = componentEvolution?.length || 0
    return `逐步攻击模拟 (${steps}个步骤)后网络保持度`
  }

  // 如果攻击策略长度很大但不是全部节点，显示关键节点数量
  if (attackStrategyLength > 200) {
    return `基于中心性攻击模拟后网络保持度`
  }

  // 正常情况：移除特定数量的关键节点
  if (attackStrategyLength > 0) {
    return `移除前${attackStrategyLength}个关键节点后网络保持度`
  }

  return '攻击模拟后网络保持度'
}

// 准备图表数据
function prepareChartData(robustnessData) {
  if (!robustnessData || !robustnessData.component_size_evolution || !robustnessData.link_size_evolution) {
    console.warn('prepareChartData: 缺少必要的鲁棒性数据字段')
    return null
  }

  const { component_size_evolution, link_size_evolution } = robustnessData

  // 验证数据格式
  if (!Array.isArray(component_size_evolution) || !Array.isArray(link_size_evolution)) {
    console.error('prepareChartData: 数据不是数组', {
      componentIsArray: Array.isArray(component_size_evolution),
      linkIsArray: Array.isArray(link_size_evolution)
    })
    return null
  }

  // 检查数组长度是否一致
  if (component_size_evolution.length !== link_size_evolution.length) {
    console.warn('prepareChartData: 组件和边数组长度不一致', {
      componentLength: component_size_evolution.length,
      linkLength: link_size_evolution.length
    })
    // 取最小长度
  }

  const dataLength = Math.min(component_size_evolution.length, link_size_evolution.length)

  if (dataLength === 0) {
    console.warn('prepareChartData: 数据数组为空')
    return null
  }

  console.log(`prepareChartData: 处理${dataLength}个数据点`)

  // 采样数据：如果数据点太多，进行降采样以提高性能
  const MAX_POINTS = 100
  let sampleIndices = []

  if (dataLength <= MAX_POINTS) {
    // 数据点不多，使用所有点
    sampleIndices = Array.from({length: dataLength}, (_, i) => i)
  } else {
    // 降采样：均匀选择MAX_POINTS个点
    const step = dataLength / MAX_POINTS
    sampleIndices = []
    for (let i = 0; i < MAX_POINTS; i++) {
      const idx = Math.min(Math.floor(i * step), dataLength - 1)
      sampleIndices.push(idx)
    }
    console.log(`prepareChartData: 数据点过多(${dataLength})，降采样到${sampleIndices.length}个点`)
  }

  // 计算移除节点比例
  const xAxisData = sampleIndices.map(sampleIndex => {
    if (dataLength === 1) {
      return '0%'
    }
    const percentage = (sampleIndex / (dataLength - 1) * 100).toFixed(1)
    return `${percentage}%`
  })

  // 检查数据范围，确定是否需要转换为百分比
  const sampleComponentValue = component_size_evolution[0]
  const sampleLinkValue = link_size_evolution[0]
  const needConvertToPercentage = sampleComponentValue <= 1 && sampleLinkValue <= 1

  console.log('prepareChartData: 数据样本检查', {
    sampleComponentValue,
    sampleLinkValue,
    needConvertToPercentage,
    dataLength,
    sampledPoints: sampleIndices.length
  })

  // 计算相对大小（保持度）
  const componentSeries = sampleIndices.map(idx => {
    let value = component_size_evolution[idx]
    if (needConvertToPercentage) {
      value = value * 100
    }
    return Number(value.toFixed(2))
  })

  const linkSeries = sampleIndices.map(idx => {
    let value = link_size_evolution[idx]
    if (needConvertToPercentage) {
      value = value * 100
    }
    return Number(value.toFixed(2))
  })

  return { xAxisData, componentSeries, linkSeries }
}

// 获取图表配置
function getChartOptions(robustnessData) {
  console.log('getChartOptions: 开始生成图表配置')
  const chartData = prepareChartData(robustnessData)
  if (!chartData) {
    console.error('getChartOptions: prepareChartData返回null，无法生成图表配置')
    return null
  }

  const { xAxisData, componentSeries, linkSeries } = chartData
  console.log('getChartOptions: 图表数据准备完成', {
    xAxisDataLength: xAxisData.length,
    componentSeriesLength: componentSeries.length,
    linkSeriesLength: linkSeries.length,
    sampleXAxis: xAxisData.slice(0, 3),
    sampleComponent: componentSeries.slice(0, 3),
    sampleLink: linkSeries.slice(0, 3)
  })

  return {
    title: {
      text: '网络鲁棒性分析',
      subtext: '基于中心性攻击模拟',
      left: 'center'
    },
    tooltip: {
      trigger: 'axis',
      formatter: function(params) {
        const axisValue = params[0].axisValue
        let result = `移除节点: ${axisValue}<br/>`
        params.forEach(param => {
          result += `${param.seriesName}: ${param.value}%<br/>`
        })
        return result
      }
    },
    legend: {
      data: ['最大连通分量', '边数量'],
      bottom: 0
    },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '15%',
      containLabel: true
    },
    xAxis: {
      type: 'category',
      name: '移除节点比例',
      nameLocation: 'middle',
      nameGap: 25,
      data: xAxisData
    },
    yAxis: {
      type: 'value',
      name: '网络保持度 (%)',
      min: 0,
      max: 100,
      nameLocation: 'middle',
      nameGap: 40
    },
    series: [
      {
        name: '最大连通分量',
        type: 'line',
        data: componentSeries,
        smooth: true,
        lineStyle: { width: 3 },
        itemStyle: { color: '#5470c6' }
      },
      {
        name: '边数量',
        type: 'line',
        data: linkSeries,
        smooth: true,
        lineStyle: { width: 3, type: 'dashed' },
        itemStyle: { color: '#91cc75' }
      }
    ]
  }
}

// 初始化图表
function initChart() {
  if (!chartRef.value) return

  chartLoading.value = true
  chartError.value = ''

  try {
    // 清理现有图表实例和监听器
    if (chartInstance) {
      chartInstance.dispose()
      chartInstance = null
    }

    // 移除之前的resize监听器
    if (resizeListener) {
      window.removeEventListener('resize', resizeListener)
      resizeListener = null
    }

    chartInstance = echarts.init(chartRef.value)
    console.log('ECharts图表实例初始化成功')

    // 如果已经有鲁棒性数据，立即渲染图表
    if (robustnessData.value) {
      updateChart()
    }

    // 监听窗口大小变化，自适应调整
    resizeListener = () => {
      if (chartInstance) {
        chartInstance.resize()
      }
    }
    window.addEventListener('resize', resizeListener)
  } catch (err) {
    console.error('ECharts图表初始化失败:', err)
    chartError.value = `图表初始化失败: ${err.message}`
  } finally {
    chartLoading.value = false
  }
}

// 更新图表
function updateChart() {
  if (!chartInstance || !robustnessData.value) {
    console.warn('updateChart: 缺少图表实例或数据', { hasChartInstance: !!chartInstance, hasData: !!robustnessData.value })
    return
  }

  chartLoading.value = true
  chartError.value = ''

  try {
    console.log('开始生成鲁棒性图表，数据:', robustnessData.value)
    const options = getChartOptions(robustnessData.value)
    if (options) {
      console.log('图表配置生成成功，开始渲染')
      chartInstance.setOption(options, { notMerge: true })
      chartInstance.resize() // 确保正确渲染
      console.log('图表渲染完成')
    } else {
      console.warn('图表配置生成失败，返回null')
      chartError.value = '图表数据格式不正确，无法生成图表'
    }
  } catch (err) {
    console.error('更新图表失败:', err)
    chartError.value = `图表渲染失败: ${err.message}`
  } finally {
    chartLoading.value = false
  }
}

// 重试图表加载
function retryChart() {
  console.log('重试图表加载')
  chartError.value = ''
  if (robustnessData.value) {
    if (chartInstance) {
      updateChart()
    } else if (chartRef.value) {
      initChart()
    }
  } else {
    chartError.value = '没有可用的鲁棒性数据，请先执行分析'
  }
}

function getTopNodesMatch(algorithm) {
  if (!benchmarkResults.value?.algorithm_comparison?.[algorithm]?.top_nodes) return '-'
  if (!analysisResults.value?.centrality_results) return '-'

  const benchmarkTop = benchmarkResults.value.algorithm_comparison[algorithm].top_nodes
    .slice(0, 10)
    .map(node => node.node_id)

  const stfrankTop = analysisResults.value.centrality_results
    .slice(0, 10)
    .map(node => node.node_id)

  // 计算交集
  const intersection = benchmarkTop.filter(id => stfrankTop.includes(id))
  const matchRatio = (intersection.length / 10) * 100

  return `${matchRatio.toFixed(0)}% (${intersection.length}/10)`
}

// 地图初始化

// 监听分析结果变化，自动聚焦到关键节点区域
watch(() => analysisResults.value, (newResults) => {
  console.log('分析结果变化，newResults:', newResults ? '存在' : '不存在')

  if (newResults) {
    // 调试：检查位置信息是否包含在结果中
    if (newResults.centrality_results && newResults.centrality_results.length > 0) {
      const sampleNode = newResults.centrality_results[0]
      console.log('第一个节点数据示例:', {
        node_id: sampleNode.node_id,
        has_latitude: 'latitude' in sampleNode,
        has_longitude: 'longitude' in sampleNode,
        has_geometry_wkt: 'geometry_wkt' in sampleNode,
        latitude: sampleNode.latitude,
        longitude: sampleNode.longitude
      })

      // 统计有多少节点有位置信息
      const nodesWithLocation = newResults.centrality_results.filter(
        node => node.latitude && node.longitude
      ).length
      console.log(`位置信息统计: ${nodesWithLocation}/${newResults.centrality_results.length} 个节点有位置信息`)
    }

    if (activeTab.value === 'map' && newResults.dataset_id) {
      // 使用新组件：只需确保数据集ID正确传递，高亮节点已通过computed属性自动更新
      // 自动缩放到关键节点区域（延迟执行，等待地图组件初始化）
      setTimeout(() => {
        if (topologyMapRef.value && analysisResults.value) {
          console.log('分析完成，自动缩放到关键节点区域')
          zoomToKeyNodes(50) // 默认显示前50个关键节点
        }
      }, 1000)
    }
  }
})

// 监听标签页切换
watch(() => activeTab.value, (newTab) => {
  if (newTab === 'map' && analysisResults.value?.dataset_id) {
    // 使用新组件：无需额外初始化，组件会处理
    // 可以触发自动缩放
    setTimeout(() => {
      if (topologyMapRef.value) {
        zoomToKeyNodes(50)
      }
    }, 500)
  } else if (newTab === 'metrics') {
    // 切换到网络指标标签页时，确保图表正确显示
    setTimeout(() => {
      console.log('切换到metrics标签页，检查图表状态', {
        hasChartInstance: !!chartInstance,
        hasRobustnessData: !!robustnessData.value,
        hasChartRef: !!chartRef.value
      })

      if (robustnessData.value) {
        if (chartInstance) {
          // 图表已存在，但可能引用旧的DOM元素，重新初始化
          console.log('图表实例存在，重新初始化以确保引用正确的DOM元素')
          initChart()
        } else if (chartRef.value) {
          // 图表实例不存在但容器存在，初始化图表
          console.log('图表容器存在但实例不存在，初始化图表')
          initChart()
        } else {
          // 图表容器不存在，等待DOM更新
          console.log('图表容器不存在，等待DOM更新')
          // 延迟再次尝试
          setTimeout(() => {
            if (chartRef.value && robustnessData.value) {
              initChart()
            }
          }, 300)
        }
      } else {
        console.log('没有鲁棒性数据，无需初始化图表')
      }
    }, 100)
  }
})



// 渲染拓扑图（支持高亮节点）

// 修改高亮显示按钮功能，使用新的TopologyMap组件
function highlightNodeOnMap(nodeId) {
  console.log('开始高亮节点:', nodeId)

  if (activeTab.value !== 'map') {
    console.log('切换到地图标签页')
    activeTab.value = 'map' // 切换到地图标签页
  }

  // 等待地图组件初始化
  setTimeout(() => {
    console.log('地图组件检查，topologyMapRef.value:', topologyMapRef.value ? '存在' : '不存在')
    if (!topologyMapRef.value) {
      console.warn('地图组件未初始化，无法聚焦节点')
      return
    }

    // 首先尝试从分析结果中获取节点位置
    let targetLatLng = null
    let targetZoom = 16 // 较高的缩放级别，显示局部拓扑细节

    if (analysisResults.value) {
      console.log('分析结果存在，检查节点数据')
      const nodeData = analysisResults.value.centrality_results?.find(
        node => node.node_id === nodeId
      )

      if (nodeData) {
        console.log('找到节点数据:', nodeData)
        // 方法1：直接使用latitude/longitude字段
        if (nodeData.latitude && nodeData.longitude) {
          targetLatLng = [nodeData.latitude, nodeData.longitude]
          console.log('使用分析结果中的经纬度字段:', targetLatLng)
        }
        // 方法2：解析geometry_wkt字段
        else if (nodeData.geometry_wkt) {
          console.log('尝试解析WKT:', nodeData.geometry_wkt.substring(0, 50))
          const coords = parseWKTGeometry(nodeData.geometry_wkt)
          if (coords) {
            targetLatLng = coords
            console.log('从WKT解析节点位置:', targetLatLng)
          }
        }
      } else {
        console.warn('未在分析结果中找到节点:', nodeId)
      }
    } else {
      console.warn('分析结果不存在')
    }

    // 如果分析结果中没有位置信息，尝试从地图组件获取
    if (!targetLatLng && topologyMapRef.value.getNodeLatLng) {
      console.log('尝试从地图组件获取节点位置')
      targetLatLng = topologyMapRef.value.getNodeLatLng(nodeId)
      if (targetLatLng) {
        console.log('从地图组件获取节点位置:', targetLatLng)
      } else {
        console.warn('地图组件也未找到节点位置')
      }
    }

    // 如果仍然没有位置信息，尝试从节点图层中查找
    if (!targetLatLng) {
      console.warn('无法获取节点位置，将尝试缩放到关键节点区域')
      // 缩放到前5个关键节点区域，范围更小
      zoomToKeyNodes(5)
      return
    }

    // 执行飞行动画到节点位置
    console.log('聚焦到节点位置:', targetLatLng, 'zoom:', targetZoom)
    topologyMapRef.value.flyTo(targetLatLng, targetZoom)

    // 显示节点详情
    const nodeData = analysisResults.value?.centrality_results?.find(
      node => node.node_id === nodeId
    )

    if (nodeData) {
      // 从分析结果中获取节点详情
      showNodeDetails(nodeId, {
        isHighlighted: true,
        rank: nodeData.rank,
        properties: nodeData,
        latlng: targetLatLng
      })
    } else {
      // 如果没有分析结果数据，显示基本信息
      showNodeDetails(nodeId, {
        isHighlighted: true,
        properties: {},
        latlng: targetLatLng
      })
    }

    // 可选：添加一个标记或高亮效果
    // 可以通过更新highlightNodeIds来高亮该节点
    // 但目前已经通过highlightNodeIds高亮了
  }, 800) // 延迟800ms确保地图和节点加载完成
}

// 解析WKT几何体（支持POINT格式）
function parseWKTGeometry(wkt) {
  if (!wkt || typeof wkt !== 'string') return null

  try {
    // POINT(经度 纬度) 格式
    const pointMatch = wkt.match(/POINT\s*\(\s*([-\d.]+)\s+([-\d.]+)\s*\)/i)
    if (pointMatch) {
      const lng = parseFloat(pointMatch[1])
      const lat = parseFloat(pointMatch[2])
      if (!isNaN(lat) && !isNaN(lng)) {
        return [lat, lng]
      }
    }

    // POINT(纬度 经度) 格式（有些系统可能顺序不同）
    const pointMatch2 = wkt.match(/POINT\s*\(\s*([-\d.]+)\s+([-\d.]+)\s*\)/i)
    if (pointMatch2) {
      const lat = parseFloat(pointMatch2[1])
      const lng = parseFloat(pointMatch2[2])
      if (!isNaN(lat) && !isNaN(lng)) {
        return [lat, lng]
      }
    }
  } catch (err) {
    console.warn('解析WKT失败:', wkt, err)
  }
  return null
}

// 高亮节点并切换到地图标签页
function highlightNode(nodeId) {
  highlightNodeOnMap(nodeId)
}

// 重置地图视图
function resetMapView() {
  if (!topologyMapRef.value) {
    console.warn('地图组件未初始化，无法重置视图')
    return false
  }

  console.log('重置地图视图到默认位置')
  topologyMapRef.value.flyTo([30, 114], 6)
  keyNodesBounds.value = null
  return true
}

// 计算关键节点的边界范围
function calculateKeyNodesBounds(nodeCount = 50) {
  if (!analysisResults.value || !analysisResults.value.centrality_results) {
    console.warn('分析结果不存在或没有中心性结果')
    return null
  }

  const keyNodes = []

  // 收集有位置信息的关键节点
  for (const node of analysisResults.value.centrality_results.slice(0, nodeCount)) {
    let lat = null
    let lng = null

    // 方法1：直接使用latitude/longitude字段
    if (node.latitude && node.longitude && !isNaN(node.latitude) && !isNaN(node.longitude)) {
      lat = node.latitude
      lng = node.longitude
    }
    // 方法2：解析geometry_wkt字段
    else if (node.geometry_wkt) {
      const coords = parseWKTGeometry(node.geometry_wkt)
      if (coords) {
        lat = coords[0]
        lng = coords[1]
      }
    }

    if (lat !== null && lng !== null) {
      keyNodes.push({ lat, lng, node })
    }
  }

  if (keyNodes.length === 0) {
    console.warn('没有找到有位置信息的关键节点')
    return null
  }

  console.log(`找到 ${keyNodes.length} 个有位置信息的关键节点`)

  // 计算边界
  let minLat = Infinity
  let minLng = Infinity
  let maxLat = -Infinity
  let maxLng = -Infinity

  for (const node of keyNodes) {
    const lat = node.lat
    const lng = node.lng
    minLat = Math.min(minLat, lat)
    minLng = Math.min(minLng, lng)
    maxLat = Math.max(maxLat, lat)
    maxLng = Math.max(maxLng, lng)
  }

  // 添加一些边距
  const padding = 0.5
  minLat -= padding
  minLng -= padding
  maxLat += padding
  maxLng += padding

  return {
    minLat, minLng, maxLat, maxLng,
    centerLat: (minLat + maxLat) / 2,
    centerLng: (minLng + maxLng) / 2,
    nodeCount: keyNodes.length,
    firstNodeLat: keyNodes[0]?.lat,
    firstNodeLng: keyNodes[0]?.lng
  }
}

// 缩放到关键节点区域
function zoomToKeyNodes(nodeCount = 50) {
  if (!topologyMapRef.value) {
    console.warn('地图组件未初始化，无法缩放')
    return false
  }

  const bounds = calculateKeyNodesBounds(nodeCount)
  if (!bounds) {
    console.warn('无法计算关键节点边界')
    return false
  }

  console.log('关键节点边界:', bounds)
  console.log(`将缩放显示 ${bounds.nodeCount} 个关键节点`)

  // 更新关键节点边界状态
  keyNodesBounds.value = bounds

  // 检查边界是否太大（分布太广）
  const latRange = bounds.maxLat - bounds.minLat
  const lngRange = bounds.maxLng - bounds.minLng
  const isBoundaryTooLarge = latRange > 5 || lngRange > 5 // 如果纬度或经度范围超过5度，认为分布太广

  if (isBoundaryTooLarge) {
    console.warn(`关键节点分布太广（纬度差: ${latRange.toFixed(2)}°, 经度差: ${lngRange.toFixed(2)}°），将定位到第一个关键节点`)

    // 使用第一个关键节点的位置
    if (bounds.firstNodeLat && bounds.firstNodeLng) {
      const zoom = 16 // 较高的缩放级别显示局部细节
      console.log(`定位到第一个关键节点: [${bounds.firstNodeLat}, ${bounds.firstNodeLng}], zoom: ${zoom}`)
      topologyMapRef.value.flyTo([bounds.firstNodeLat, bounds.firstNodeLng], zoom)
    } else {
      console.warn('第一个关键节点位置不可用，使用中心点')
      topologyMapRef.value.flyTo([bounds.centerLat, bounds.centerLng], 14)
    }
  } else if (latRange > 0.1 && lngRange > 0.1) {
    // 边界适中，使用边界框
    const boundsRect = [
      [bounds.minLat, bounds.minLng],
      [bounds.maxLat, bounds.maxLng]
    ]
    console.log(`使用边界框缩放，纬度差: ${latRange.toFixed(2)}°, 经度差: ${lngRange.toFixed(2)}°`)
    topologyMapRef.value.fitBounds(boundsRect, { padding: [50, 50], maxZoom: 15 })
  } else {
    // 边界很小，使用中心点并放大
    const zoom = bounds.nodeCount <= 5 ? 16 : 15 // 节点数少则放大更多
    console.log(`边界很小，使用中心点缩放，级别${zoom}`)
    topologyMapRef.value.flyTo([bounds.centerLat, bounds.centerLng], zoom)
  }

  return true
}

</script>

<style scoped>

.page {
  padding: 12px;
}

.dataset-section {
  margin: 20px 0;
  display: flex;
  gap: 10px;
  align-items: center;
}

.dataset-section label {
  font-size: 14px;
  font-weight: 500;
  color: #4e5969;
}

.dataset-select {
  padding: 8px 12px;
  border: 1px solid #d9d9d9;
  border-radius: 6px;
  font-size: 14px;
  color: #222;
  background: white;
  min-width: 300px;
}

.btn-load-dataset {
  padding: 8px 16px;
  border: 1px solid #1677ff;
  border-radius: 6px;
  background: white;
  color: #1677ff;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-load-dataset:hover {
  background: #1677ff;
  color: white;
}

.btn-load-dataset:disabled {
  background: white;
  border-color: #dcdfe6;
  color: #dcdfe6;
  cursor: not-allowed;
}

.dataset-info {
  margin-top: 30px;
  padding: 20px;
  border: 1px solid #e8e8e8;
  border-radius: 8px;
  background: #fafafa;
  max-width: 500px;
}

.dataset-info h3 {
  margin: 0 0 15px 0;
  padding-bottom: 10px;
  border-bottom: 1px solid #eeeeee;
  font-size: 16px;
  font-weight: 600;
  color: #222;
}

.dataset-details {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.dataset-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 14px;
}

.dataset-label {
  color: #666;
  font-weight: 500;
}

.dataset-value {
  color: #222;
  font-weight: 400;
}

.note {
  margin-top: 15px;
  color: #888;
  font-size: 14px;
  font-style: italic;
}

/* 算法配置部分 */
.algorithm-section {
  margin-top: 30px;
  padding: 20px;
  border: 1px solid #e8e8e8;
  border-radius: 8px;
  background: #f8f9fa;
}

.algorithm-section h3 {
  margin: 0 0 20px 0;
  padding-bottom: 10px;
  border-bottom: 1px solid #dee2e6;
  font-size: 16px;
  font-weight: 600;
  color: #222;
}

.algorithm-form {
  display: flex;
  flex-direction: column;
  gap: 15px;
}

.form-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.form-row label {
  min-width: 120px;
  font-size: 14px;
  color: #444;
  font-weight: 500;
}

.form-row input,
.form-row select {
  padding: 6px 10px;
  border: 1px solid #d9d9d9;
  border-radius: 4px;
  font-size: 14px;
  color: #222;
  background: white;
  min-width: 200px;
}

.form-row input:focus,
.form-row select:focus {
  outline: none;
  border-color: #1890ff;
  box-shadow: 0 0 0 2px rgba(24, 144, 255, 0.2);
}

.form-hint {
  font-size: 12px;
  color: #888;
  margin-left: 10px;
}

.form-actions {
  display: flex;
  gap: 10px;
  margin-top: 10px;
  padding-top: 15px;
  border-top: 1px solid #eee;
}

.btn-run-analysis,
.btn-benchmark,
.btn-clear-cache {
  background: transparent;
  position: relative;
  padding: 8px 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  cursor: pointer;
  border: 1px solid #0163E0;
  border-radius: 25px;
  outline: none;
  overflow: hidden;
  color: #0163E0;
  transition: color 0.3s 0.1s ease-out;
  text-align: center;
  z-index: 1;
}

.btn-run-analysis,
.btn-benchmark {
  width: 180px;
  flex: 0 0 auto;
}

.btn-run-analysis::before,
.btn-benchmark::before,
.btn-clear-cache::before {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  margin: auto;
  content: '';
  border-radius: 50%;
  display: block;
  width: 20em;
  height: 20em;
  left: -5em;
  text-align: center;
  transition: box-shadow 0.5s ease-out;
  z-index: -1;
}

.btn-run-analysis:hover:not(:disabled),
.btn-benchmark:hover:not(:disabled) {
  color: #fff;
  border: 1px solid #0163E0;
}

.btn-run-analysis:hover:not(:disabled)::before,
.btn-benchmark:hover:not(:disabled)::before {
  box-shadow: inset 0 0 0 10em #0163E0;
}

.btn-clear-cache {
  color: #ff4d4f;
  border-color: #ff4d4f;
}

.btn-clear-cache:hover:not(:disabled) {
  color: #fff;
  border: 1px solid #ff4d4f;
}

.btn-clear-cache:hover:not(:disabled)::before {
  box-shadow: inset 0 0 0 10em #ff4d4f;
}

.btn-run-analysis:disabled,
.btn-benchmark:disabled {
  background: transparent;
  border-color: #dcdfe6;
  color: #dcdfe6;
  cursor: not-allowed;
}

.btn-run-analysis:disabled::before,
.btn-benchmark:disabled::before {
  display: none;
}

.btn-clear-cache:disabled {
  background: transparent;
  border-color: #dcdfe6;
  color: #dcdfe6;
  cursor: not-allowed;
}

.btn-clear-cache:disabled::before {
  display: none;
}

/* 加载状态 */
.loading-status {
  margin: 20px 0;
  padding: 15px;
  background: #e6f7ff;
  border: 1px solid #91d5ff;
  border-radius: 4px;
  color: #0066cc;
}

.loading-details {
  margin-top: 5px;
  font-size: 13px;
  color: #666;
}

/* 语义参数配置折叠面板 */
.semantic-section {
  margin-top: 12px;
  border: 1px solid #e8e8e8;
  border-radius: 6px;
  overflow: hidden;
}

.semantic-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  background: #f8f9fa;
  cursor: pointer;
  user-select: none;
  font-size: 14px;
  font-weight: 500;
}

.semantic-header:hover {
  background: #eef1f5;
}

.semantic-toggle-icon {
  font-size: 10px;
  color: #666;
}

.semantic-badge {
  margin-left: auto;
  padding: 2px 8px;
  background: #e6f7e6;
  color: #52c41a;
  border-radius: 10px;
  font-size: 11px;
  font-weight: 500;
}

.semantic-body {
  padding: 12px;
  border-top: 1px solid #e8e8e8;
}

.switch-label {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.switch-hint {
  font-size: 12px;
  color: #999;
  font-weight: normal;
}

/* From Uiverse.io by namecho */
.switch {
  --button-width: 3.5em;
  --button-height: 2em;
  --toggle-diameter: 1.5em;
  --button-toggle-offset: calc((var(--button-height) - var(--toggle-diameter)) / 2);
  --toggle-shadow-offset: 10px;
  --toggle-wider: 3em;
  --color-grey: #cccccc;
  --color-green: #0163E0;

  position: relative;
  display: inline-block;
  width: var(--button-width);
  height: var(--button-height);
  flex-shrink: 0;
}

.switch input {
  display: none;
}

.switch-slider {
  display: inline-block;
  width: var(--button-width);
  height: var(--button-height);
  background-color: var(--color-grey);
  border-radius: calc(var(--button-height) / 2);
  position: absolute;
  top: 0;
  left: 0;
  transition: 0.3s all ease-in-out;
  cursor: pointer;
}

.switch-slider::after {
  content: "";
  display: inline-block;
  width: var(--toggle-diameter);
  height: var(--toggle-diameter);
  background-color: #fff;
  border-radius: calc(var(--toggle-diameter) / 2);
  position: absolute;
  top: var(--button-toggle-offset);
  left: 0;
  transform: translateX(var(--button-toggle-offset));
  box-shadow: var(--toggle-shadow-offset) 0 calc(var(--toggle-shadow-offset) * 4) rgba(0, 0, 0, 0.1);
  transition: 0.3s all ease-in-out;
}

.switch input:checked + .switch-slider {
  background-color: var(--color-green);
}

.switch input:checked + .switch-slider::after {
  transform: translateX(calc(var(--button-width) - var(--toggle-diameter) - var(--button-toggle-offset)));
  box-shadow: calc(var(--toggle-shadow-offset) * -1) 0 calc(var(--toggle-shadow-offset) * 4) rgba(0, 0, 0, 0.1);
}

.switch input:active + .switch-slider::after {
  width: var(--toggle-wider);
}

.switch input:checked:active + .switch-slider::after {
  transform: translateX(calc(var(--button-width) - var(--toggle-wider) - var(--button-toggle-offset)));
}

.semantic-params {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed #e8e8e8;
}

.slider-group {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1;
}

.slider-group input[type="range"] {
  flex: 1;
  max-width: 200px;
  height: 4px;
  -webkit-appearance: none;
  appearance: none;
  background: #d9d9d9;
  border-radius: 2px;
  outline: none;
}

.slider-group input[type="range"]::-webkit-slider-thumb {
  -webkit-appearance: none;
  width: 16px;
  height: 16px;
  background: #0163E0;
  border-radius: 50%;
  cursor: pointer;
}

.slider-value {
  min-width: 36px;
  font-size: 14px;
  font-weight: 600;
  color: #0163E0;
}

.semantic-info {
  margin-top: 12px;
  padding: 10px 12px;
  background: #f0f5ff;
  border-radius: 6px;
  font-size: 12px;
  color: #555;
  line-height: 1.6;
}

.semantic-info p {
  margin: 0 0 4px 0;
  font-weight: 500;
  color: #333;
}

.semantic-info ul {
  margin: 0;
  padding-left: 16px;
}

.semantic-info li {
  margin-bottom: 2px;
}

/* 语义评分行 */
.semantic-score {
  background: #f0f5ff;
  border-radius: 4px;
  padding: 4px 6px;
}

.results-section h3 {
  margin: 0 0 20px 0;
  padding-bottom: 10px;
  border-bottom: 1px solid #dee2e6;
  font-size: 18px;
  font-weight: 600;
  color: #222;
}

.results-summary {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 15px;
  margin-bottom: 25px;
  padding: 15px;
  background: #f8f9fa;
  border-radius: 6px;
}

.summary-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 14px;
}

.summary-label {
  color: #666;
  font-weight: 500;
}

.summary-value {
  color: #222;
  font-weight: 600;
}

/* 标签页 */
.results-tabs {
  margin-top: 20px;
}

.tabs-header {
  display: flex;
  border-bottom: 1px solid #dee2e6;
  margin-bottom: 20px;
}

.tab-button {
  padding: 10px 20px;
  border: none;
  background: none;
  font-size: 14px;
  color: #666;
  cursor: pointer;
  border-bottom: 2px solid transparent;
  transition: all 0.2s ease;
}

.tab-button:hover {
  color: #1890ff;
}

.tab-button.active {
  color: #1890ff;
  border-bottom-color: #1890ff;
  font-weight: 600;
}

.tab-content {
  min-height: 200px;
}

/* 排名表格 */
.ranking-table-container {
  display: flex;
  flex-direction: column;
  gap: 15px;
}

.table-controls {
  display: flex;
  align-items: center;
  gap: 10px;
}

.table-controls label {
  font-size: 14px;
  color: #444;
}

.table-controls input {
  padding: 4px 8px;
  border: 1px solid #d9d9d9;
  border-radius: 4px;
  width: 80px;
}

.btn-export {
  position: relative;
  overflow: hidden;
  padding: 4px 12px;
  border-radius: 4px;
  background: white;
  color: #1677ff;
  border: 1px solid #1677ff;
  font-size: 13px;
  cursor: pointer;
  margin-left: auto;
  z-index: 1;
  transition: all 0.2s ease;
}

.btn-export:hover {
  background: #1677ff;
  color: white;
}

.ranking-table-wrapper {
  max-height: 500px;
  overflow-y: auto;
  border: 1px solid #e8e8e8;
  border-radius: 4px;
}

.ranking-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.ranking-table th {
  padding: 10px;
  background: #f5f5f5;
  border-bottom: 2px solid #ddd;
  text-align: left;
  color: #444;
  font-weight: 600;
  cursor: pointer;
  user-select: none;
}

.ranking-table th:hover {
  background: #e8e8e8;
}

.ranking-table td {
  padding: 8px 10px;
  border-bottom: 1px solid #eee;
}

.ranking-table tr:hover {
  background: #f9f9f9;
}

.ranking-table .top-node {
  background: #fff7e6;
}

.ranking-table .top-node:hover {
  background: #ffe7ba;
}

.btn-highlight {
  padding: 3px 8px;
  background: white;
  color: #13c2c2;
  border: 1px solid #13c2c2;
  border-radius: 3px;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-highlight:hover {
  background: #13c2c2;
  color: white;
}

/* 电压等级标记 */
.voltage-badge {
  display: inline-block;
  padding: 2px 6px;
  border-radius: 3px;
  font-size: 12px;
  font-weight: 600;
  font-family: monospace;
}

.voltage-uhv {
  background: #fff1f0;
  color: #cf1322;
  border: 1px solid #ffa39e;
}

.voltage-ehv {
  background: #fff7e6;
  color: #d46b08;
  border: 1px solid #ffd591;
}

.voltage-hv {
  background: #f6ffed;
  color: #389e0d;
  border: 1px solid #b7eb8f;
}

.voltage-mv {
  background: #e6f7ff;
  color: #096dd9;
  border: 1px solid #91d5ff;
}

.voltage-lv {
  background: #f5f5f5;
  color: #8c8c8c;
  border: 1px solid #d9d9d9;
}

.no-data {
  color: #bfbfbf;
}

/* 网络指标 */
.metrics-container {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.metrics-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 15px;
}

.metric-card {
  padding: 15px;
  background: #f8f9fa;
  border: 1px solid #e8e8e8;
  border-radius: 6px;
}

.metric-card h4 {
  margin: 0 0 10px 0;
  font-size: 14px;
  color: #444;
  font-weight: 600;
}

.metric-value {
  font-size: 24px;
  font-weight: 700;
  color: #1890ff;
  margin-bottom: 5px;
}

.metric-desc {
  font-size: 12px;
  color: #888;
}

.robustness-chart-container {
  padding: 15px;
  background: white;
  border: 1px solid #e8e8e8;
  border-radius: 6px;
}

.robustness-chart-container h4 {
  margin: 0 0 15px 0;
  font-size: 15px;
  color: #444;
}

.robustness-chart {
  border-radius: 4px;
  background: white;
}

/* ECharts 容器样式 */
.echarts-for-vue {
  width: 100%;
  height: 100%;
}

/* 参数信息 */
.parameters-container {
  padding: 15px;
}

.parameters-container h4 {
  margin: 0 0 15px 0;
  font-size: 15px;
  color: #444;
}

.parameters-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 10px;
}

.parameter-item {
  display: flex;
  justify-content: space-between;
  padding: 8px 12px;
  background: #f8f9fa;
  border-radius: 4px;
  font-size: 14px;
}

.param-label {
  color: #666;
  font-weight: 500;
}

.param-value {
  color: #222;
  font-weight: 600;
  font-family: monospace;
}

/* 算法对比 */
.benchmark-section {
  margin-top: 30px;
  padding: 20px;
  border: 1px solid #e8e8e8;
  border-radius: 8px;
  background: #f8f9fa;
}

.benchmark-section h3 {
  margin: 0 0 15px 0;
  font-size: 18px;
  color: #222;
}

.benchmark-summary {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 10px;
  margin-bottom: 20px;
  padding: 15px;
  background: white;
  border-radius: 6px;
}

.benchmark-table-container {
  overflow-x: auto;
}

.benchmark-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.benchmark-table th {
  padding: 10px;
  background: #f5f5f5;
  border-bottom: 2px solid #ddd;
  text-align: left;
  color: #444;
  font-weight: 600;
}

.benchmark-table td {
  padding: 8px 10px;
  border-bottom: 1px solid #eee;
}

.benchmark-table tr:hover {
  background: #f9f9f9;
}

.status-badge {
  display: inline-block;
  padding: 2px 6px;
  border-radius: 3px;
  font-size: 12px;
  font-weight: 600;
}

.status-badge.success {
  background: #f6ffed;
  color: #52c41a;
  border: 1px solid #b7eb8f;
}

.status-badge.error {
  background: #fff2f0;
  color: #ff4d4f;
  border: 1px solid #ffccc7;
}

.status-badge.skipped {
  background: #fafafa;
  color: #888;
  border: 1px solid #d9d9d9;
}

/* 错误信息 */
.error-message {
  margin-top: 20px;
  padding: 15px;
  background: #fff2f0;
  border: 1px solid #ffccc7;
  border-radius: 6px;
  color: #ff4d4f;
}

.error-message h4 {
  margin: 0 0 10px 0;
  font-size: 15px;
}

.btn-dismiss-error {
  margin-top: 10px;
  padding: 5px 12px;
  background: white;
  color: #ff4d4f;
  border: 1px solid #ff4d4f;
  border-radius: 4px;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-dismiss-error:hover {
  background: #ff4d4f;
  color: white;
}

/* 地图可视化 */
.map-visualization-container {
  margin-top: 20px;
}

.map-placeholder {
  padding: 40px;
  text-align: center;
  background: #f8f9fa;
  border: 1px dashed #d9d9d9;
  border-radius: 8px;
  color: #666;
}

.map-placeholder p {
  margin: 0;
  font-size: 16px;
}


.control-btn {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  border: 1px solid #d9d9d9;
  border-radius: 4px;
  background: white;
  color: #222;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.control-btn:hover {
  background: #f5f5f5;
  border-color: #1677ff;
  color: #1677ff;
}

.control-btn.secondary {
  background: #f8f9fa;
  color: #666;
}

.control-btn.secondary:hover {
  background: #e8e8e8;
  border-color: #666;
  color: #222;
}

.control-icon {
  font-size: 14px;
}

.map-container {
  height: 500px;
  border: 1px solid #d9d9d9;
  border-radius: 6px;
  margin-bottom: 15px;
}

.map-info {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 15px;
}

.map-legend {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px;
  background: #f8f9fa;
  border: 1px solid #e8e8e8;
  border-radius: 6px;
  font-size: 13px;
}

.legend-items {
  display: flex;
  flex-wrap: wrap;
  gap: 15px;
}


.legend-item {
  display: flex;
  align-items: center;
  gap: 6px;
}

.legend-color {
  display: inline-block;
  width: 12px;
  height: 12px;
  border-radius: 50%;
}

/* 节点详情面板 */
.node-details-panel {
  margin-top: 20px;
  border: 1px solid #d9d9d9;
  border-radius: 8px;
  background: white;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}

.node-details-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 16px;
  background: #f8f9fa;
  border-bottom: 1px solid #e8e8e8;
  border-radius: 8px 8px 0 0;
}

.node-details-header h4 {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: #222;
}

.close-details-btn {
  width: 24px;
  height: 24px;
  border: none;
  background: #f0f0f0;
  border-radius: 50%;
  font-size: 18px;
  line-height: 1;
  color: #666;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s ease;
}

.close-details-btn:hover {
  background: #e0e0e0;
  color: #222;
}

.node-details-content {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.node-detail-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 6px 0;
  border-bottom: 1px solid #f5f5f5;
}

.node-detail-row:last-child {
  border-bottom: none;
}

.detail-label {
  color: #666;
  font-size: 14px;
  font-weight: 500;
}

.detail-value {
  color: #222;
  font-size: 14px;
  font-weight: 600;
  text-align: right;
  max-width: 60%;
  word-break: break-word;
}

/* 排名高亮样式 */
.top-rank {
  color: #fa8c16;
  font-weight: 700;
}

.rank-badge {
  display: inline-block;
  margin-left: 6px;
  padding: 2px 6px;
  background: #fff7e6;
  color: #fa8c16;
  border: 1px solid #ffd591;
  border-radius: 3px;
  font-size: 11px;
  font-weight: 600;
}

.highlight-yes {
  color: #52c41a;
  font-weight: 700;
}

/* 操作按钮行 */
.actions-row {
  display: flex;
  gap: 10px;
  margin-top: 10px;
  padding-top: 12px;
  border-top: 1px solid #eee;
  justify-content: flex-end;
}

.btn-highlight-small,
.btn-jump-to-rank {
  padding: 4px 10px;
  border: 1px solid transparent;
  border-radius: 4px;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-highlight-small {
  background: white;
  color: #13c2c2;
  border-color: #13c2c2;
}

.btn-highlight-small:hover {
  background: #13c2c2;
  color: white;
}

.btn-jump-to-rank {
  background: white;
  color: #722ed1;
  border-color: #722ed1;
}

.btn-jump-to-rank:hover {
  background: #722ed1;
  color: white;
}

/* 表格行高亮效果 */
.highlight-row {
  background: #e6f7ff !important;
  animation: pulse-highlight 2s ease;
}

@keyframes pulse-highlight {
  0%, 100% {
    background-color: #e6f7ff;
  }
  50% {
    background-color: #bae7ff;
  }
}

/* 图表加载状态 */
.chart-loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 400px;
  background: #f8f9fa;
  border-radius: 4px;
  color: #666;
  font-size: 14px;
  gap: 10px;
}

.loading-spinner {
  width: 40px;
  height: 40px;
  border: 4px solid #e6e6e6;
  border-top: 4px solid #1890ff;
  border-radius: 50%;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  0% { transform: rotate(0deg); }
  100% { transform: rotate(360deg); }
}

/* 图表错误状态 */
.chart-error {
  padding: 20px;
  background: #fff2f0;
  border: 1px solid #ffccc7;
  border-radius: 4px;
  margin-top: 10px;
  color: #ff4d4f;
}

.chart-error p {
  margin: 0 0 10px 0;
  font-size: 14px;
}

.btn-retry {
  padding: 6px 12px;
  background: white;
  color: #ff4d4f;
  border: 1px solid #ff4d4f;
  border-radius: 4px;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-retry:hover {
  background: #ff4d4f;
  color: white;
}


/* Dashboard Layout Updates */
.page {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 40px); /* 适应 main-content 的 padding */
  padding: 0;
  box-sizing: border-box;
  overflow: hidden;
  background: transparent;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0 0 16px 0;
  flex-shrink: 0;
}

.page-header h2 {
  margin: 0;
  font-size: 20px;
  color: #1d2129;
}

.dataset-section {
  margin: 0;
}

.layout-container {
  display: flex;
  flex: 1;
  overflow: hidden;
  gap: 16px;
}

.left-panel {
  width: 340px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  overflow-y: auto;
  flex-shrink: 0;
  padding-right: 4px;
}

.left-panel::-webkit-scrollbar {
  width: 6px;
}
.left-panel::-webkit-scrollbar-thumb {
  background: #ccc;
  border-radius: 3px;
}

.right-panel {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 16px;
  overflow: hidden;
  min-width: 0;
}

.panel-section {
  background: white;
  border-radius: 8px;
  padding: 16px;
  border: 1px solid #e5e6eb;
}

.panel-section h3 {
  margin: 0 0 16px 0;
  padding-bottom: 12px;
  border-bottom: 1px solid #f0f0f0;
  font-size: 15px;
  font-weight: 600;
  color: #1d2129;
}

/* Map area */
.map-container-wrapper {
  flex: 6; /* 占用 60% 左右的高度 */
  position: relative;
  background: white;
  border-radius: 8px;
  border: 1px solid #e5e6eb;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  min-height: 350px;
}

.map-container {
  flex: 1;
  height: 100% !important;
  margin: 0 !important;
  border: none !important;
  border-radius: 0 !important;
}

.map-placeholder {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f7f8fa;
  color: #86909c;
  font-size: 15px;
}

.map-overlay-tools {
  position: absolute;
  bottom: 20px;
  left: 20px;
  z-index: 1000;
  display: flex;
  gap: 10px;
  background: rgba(255,255,255,0.9);
  padding: 8px 12px;
  border-radius: 6px;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
  backdrop-filter: blur(4px);
}

.map-legend {
  display: flex;
  gap: 12px;
  align-items: center;
  margin: 0;
  padding: 0;
  border: none;
  background: transparent;
}

.overlay-btn {
  padding: 4px 8px;
}

/* Floating Details Panel */
.floating-node-details {
  position: absolute;
  top: 20px;
  right: 20px;
  z-index: 1000;
  width: 280px;
  background: rgba(255, 255, 255, 0.95);
  border-radius: 8px;
  box-shadow: 0 4px 16px rgba(0,0,0,0.1);
  backdrop-filter: blur(8px);
  border: 1px solid #e5e6eb;
}

/* Results Area */
.results-area {
  flex: 4; /* 占用 40% 左右的高度 */
  min-height: 250px;
  background: white;
  border-radius: 8px;
  border: 1px solid #e5e6eb;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  flex-shrink: 0;
}

.results-tabs {
  display: flex;
  flex-direction: column;
  height: 100%;
  margin: 0;
}

.tabs-header {
  margin: 0;
  padding: 0 16px;
  background: #f7f8fa;
  border-bottom: 1px solid #e5e6eb;
}

.tab-button {
  padding: 12px 20px;
  font-weight: 500;
}

.scrollable-tab {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
}

/* Make forms better fit sidebar */
.form-row {
  margin-bottom: 12px;
}
.form-row label {
  min-width: 90px;
}
.form-row input, .form-row select {
  min-width: 0;
  flex: 1;
}

.form-actions {
  flex-direction: column;
  gap: 12px;
  border-top: 1px solid #f0f0f0;
  padding-top: 16px;
  margin-top: 16px;
}
.btn-run-analysis, .btn-benchmark {
  width: 100%;
  margin: 0;
}

/* Loading overlay */
.loading-overlay {
  position: absolute;
  top: 0; left: 0; right: 0; bottom: 0;
  background: rgba(255,255,255,0.8);
  z-index: 9999;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  backdrop-filter: blur(2px);
  border-radius: 8px;
}
.loading-spinner-large {
  width: 40px; height: 40px;
  border: 4px solid #f3f3f3;
  border-top: 4px solid #1677ff;
  border-radius: 50%;
  animation: spin 1s linear infinite;
  margin-bottom: 16px;
}

/* Small benchmark */
.benchmark-summary-small {
  font-size: 13px; margin-bottom: 12px; color: #4e5969;
}
.benchmark-table-wrapper-small {
  max-height: 180px; overflow-y: auto;
}

.ranking-table-wrapper {
  max-height: none;
  height: calc(100% - 40px); /* Adjust for table controls */
}
.ranking-table-container {
  height: 100%; display: flex; flex-direction: column; gap: 12px;
}

</style>
