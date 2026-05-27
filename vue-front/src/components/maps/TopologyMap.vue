<template>
  <div id="topology-map" class="topology-map"></div>
</template>

<script setup>
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { ref, onMounted, onBeforeUnmount, watch, computed } from 'vue'
import { useTopologyStore } from '@/stores/topology.store'

const props = defineProps({
  datasetId: String,
  highlightNodeIds: { type: Array, default: () => [] },
  center: { type: Array, default: () => [30, 114] },
  zoom: { type: Number, default: 6 },
  autoFitBounds: { type: Boolean, default: false },
  includeEdges: { type: Boolean, default: true },
  showControls: { type: Boolean, default: true }
})

const emit = defineEmits(['node-click', 'viewport-change', 'map-initialized'])

const topologyStore = useTopologyStore()
let map = null
let baseLayer = null
let nodeLayer = null
let edgeLayer = null
let highlightLayer = null
let fetchTimer = null
let requestSerial = 0

const nodeRenderer = L.canvas({ padding: 0.5 })
const edgeRenderer = L.canvas({ padding: 0.5 })

// 响应式状态
const loadingViewport = ref(false)
const ready = ref(false)

// 暴露地图实例给父组件
defineExpose({
  map,
  fitBounds: (bounds) => map?.fitBounds(bounds),
  flyTo: (latlng, zoom) => map?.flyTo(latlng, zoom),
  getBounds: () => map?.getBounds(),
  reloadViewport: () => fetchViewportData(),
  getNodeLatLng: (nodeId) => getNodeLatLng(nodeId)
})

// 监听props变化
watch(() => props.datasetId, (newId) => {
  if (newId) {
    topologyStore.setSelectedDatasetId(newId)
    topologyStore.setCurrentDatasetId(newId)
    ready.value = true
    loadViewportData()
  }
})

watch(() => props.highlightNodeIds, (newIds) => {
  renderHighlightLayer(newIds)
  // 延迟执行视野调整，确保节点已渲染
  if (props.autoFitBounds && newIds && newIds.length > 0) {
    setTimeout(() => {
      fitToHighlightedNodes()
    }, 500)
  }
})

watch(() => props.center, (newCenter) => {
  if (map && newCenter && newCenter.length === 2) {
    map.setView(newCenter, map.getZoom())
  }
})

watch(() => props.zoom, (newZoom) => {
  if (map && typeof newZoom === 'number') {
    map.setZoom(newZoom)
  }
})

// 生命周期
onMounted(() => {
  initMap()
})

onBeforeUnmount(() => {
  cleanup()
})

// 核心函数实现
function initMap() {
  if (map) return

  map = L.map('topology-map', {
    preferCanvas: true,
    zoomControl: props.showControls
  }).setView(props.center, props.zoom)

  baseLayer = L.tileLayer(
    'http://webrd0{s}.is.autonavi.com/appmaptile?x={x}&y={y}&z={z}&lang=zh_cn&size=1&scale=1&style=8',
    {
      subdomains: ['1', '2', '3', '4'],
      attribution: '© 高德地图'
    }
  ).addTo(map)

  map.on('moveend', scheduleViewportFetch)
  map.on('zoomend', scheduleViewportFetch)

  emit('map-initialized', map)

  // 如果有datasetId，设置ready状态
  if (props.datasetId) {
    topologyStore.setSelectedDatasetId(props.datasetId)
    topologyStore.setCurrentDatasetId(props.datasetId)
    ready.value = true
    setTimeout(() => {
      loadViewportData()
    }, 300)
  }
}

function cleanup() {
  if (fetchTimer) {
    clearTimeout(fetchTimer)
    fetchTimer = null
  }

  if (map) {
    map.off('moveend', scheduleViewportFetch)
    map.off('zoomend', scheduleViewportFetch)
    map.remove()
    map = null
  }

  clearBusinessLayers()
}

function scheduleViewportFetch() {
  if (!ready.value || !map) return

  if (fetchTimer) {
    clearTimeout(fetchTimer)
  }

  fetchTimer = setTimeout(() => {
    loadViewportData()
  }, 220)
}

function loadViewportData() {
  if (!ready.value || !map) return

  const currentRequestId = ++requestSerial
  loadingViewport.value = true

  const bounds = map.getBounds()
  const zoom = map.getZoom()

  emit('viewport-change', { bounds, zoom })

  fetchViewportData(currentRequestId, bounds, zoom)
}

async function fetchViewportData(requestId, bounds, zoom) {
  try {
    const query = new URLSearchParams({
      min_lng: String(bounds.getWest()),
      min_lat: String(bounds.getSouth()),
      max_lng: String(bounds.getEast()),
      max_lat: String(bounds.getNorth()),
      zoom: String(zoom),
      include_edges: String(zoom >= 8 && props.includeEdges),
      edge_limit: String(4000)
    })

    // 如果有datasetId，添加到查询参数
    if (props.datasetId) {
      query.append('dataset_id', props.datasetId)
    }

    const API_BASE = 'http://localhost:8000'
    const res = await fetch(`${API_BASE}/topology/range?${query.toString()}`)
    const data = await res.json()

    if (requestId !== requestSerial) {
      return
    }

    if (!res.ok || data.code !== 200) {
      throw new Error(data.detail || data.msg || '范围加载失败')
    }

    renderTopology(data.data || {})
    topologyStore.setViewportStats(data.viewport_stats || null)
  } catch (err) {
    console.error(err)
  } finally {
    if (requestId === requestSerial) {
      loadingViewport.value = false
    }
  }
}

function renderTopology(payload) {
  const nodeFeatures = Array.isArray(payload.nodes) ? payload.nodes : []
  const edgeFeatures = Array.isArray(payload.edges) ? payload.edges : []

  if (edgeLayer && map.hasLayer(edgeLayer)) {
    map.removeLayer(edgeLayer)
  }
  if (nodeLayer && map.hasLayer(nodeLayer)) {
    map.removeLayer(nodeLayer)
  }

  // 渲染边
  if (props.includeEdges) {
    edgeLayer = L.geoJSON(
      {
        type: 'FeatureCollection',
        features: edgeFeatures
      },
      {
        renderer: edgeRenderer,
        style: feature => {
          const p = feature?.properties || {}
          return {
            color: getEdgeColor(p),
            weight: getEdgeWeight(p),
            opacity: 0.72,
            renderer: edgeRenderer
          }
        }
      }
    ).addTo(map)
  }

  // 渲染节点
  nodeLayer = L.geoJSON(
    {
      type: 'FeatureCollection',
      features: nodeFeatures
    },
    {
      renderer: nodeRenderer,
      pointToLayer: (feature, latlng) => {
        const p = feature?.properties || {}
        const isCluster = Boolean(p.is_cluster)
        const color = isCluster ? '#fa541c' : getNodeColor(p)

        return L.circleMarker(latlng, {
          radius: isCluster ? getClusterRadius(p.cluster_count || p.count || 1) : getNodeRadius(p),
          color,
          weight: isCluster ? 2 : 1,
          fillColor: color,
          fillOpacity: isCluster ? 0.7 : 0.92,
          renderer: nodeRenderer
        })
      },
      onEachFeature: (feature, layer) => {
        const p = feature?.properties || {}
        if (p.is_cluster) {
          layer.bindPopup(buildClusterPopup(p))
          layer.on('click', () => zoomToCluster(feature))
        } else {
          layer.bindPopup(buildNodePopup(p))
          layer.on('click', () => {
            const nodeId = p.node_id || p.id
            emit('node-click', { nodeId, properties: p, latlng: layer.getLatLng() })
          })
        }
      }
    }
  ).addTo(map)

  // 渲染高亮节点（如果存在）
  if (props.highlightNodeIds && props.highlightNodeIds.length > 0) {
    renderHighlightLayer(props.highlightNodeIds)
  }
}

function clearBusinessLayers() {
  if (edgeLayer && map && map.hasLayer(edgeLayer)) {
    map.removeLayer(edgeLayer)
  }
  if (nodeLayer && map && map.hasLayer(nodeLayer)) {
    map.removeLayer(nodeLayer)
  }
  if (highlightLayer && map && map.hasLayer(highlightLayer)) {
    map.removeLayer(highlightLayer)
  }
  edgeLayer = null
  nodeLayer = null
  highlightLayer = null
  topologyStore.setViewportStats(null)
}

// 高亮节点渲染函数
function renderHighlightLayer(nodeIds) {
  if (!map || !nodeIds || nodeIds.length === 0) return

  // 清除现有高亮层
  if (highlightLayer && map.hasLayer(highlightLayer)) {
    map.removeLayer(highlightLayer)
  }

  // 如果没有节点数据，无法高亮
  if (!nodeLayer || !nodeLayer.getLayers) return

  const highlightFeatures = []

  // 从现有节点图层中查找需要高亮的节点
  const highlightItems = []
  nodeLayer.getLayers().forEach(layer => {
    const feature = layer.feature
    if (feature && feature.properties) {
      const nodeId = feature.properties.node_id || feature.properties.id
      if (nodeId && nodeIds.includes(nodeId)) {
        highlightItems.push({ feature, layer })
      }
    }
  })

  if (highlightItems.length === 0) return

  // 创建高亮图层
  highlightLayer = L.layerGroup().addTo(map)

  highlightItems.forEach((item, index) => {
    const feature = item.feature
    const layer = item.layer
    const p = feature.properties || {}
    const latlng = layer.getLatLng ? layer.getLatLng() : L.latLng(0, 0)
    const rankIndex = nodeIds.indexOf(p.node_id || p.id)

    // 根据排名确定样式
    let color, radius, pulse
    if (rankIndex < 10) {
      // Top 10: 亮黄色大图标 + 脉动动画
      color = '#ffff00'
      radius = 14
      pulse = true
    } else if (rankIndex < 50) {
      // Top 11-50: 紫色中等图标
      color = '#9c27b0'
      radius = 10
      pulse = false
    } else {
      // Top 51+: 蓝色小图标
      color = '#2196f3'
      radius = 8
      pulse = false
    }

    const marker = L.circleMarker(latlng, {
      radius,
      color: '#ffffff', // 白色边框
      weight: 3, // 更粗的边框
      fillColor: color,
      fillOpacity: 0.9 // 更高的填充不透明度
    }).addTo(highlightLayer)

    if (pulse) {
      // 添加脉动动画效果
      let currentRadius = radius
      let growing = true
      const animate = () => {
        if (!map || !marker._map) return

        if (growing) {
          currentRadius += 0.5
          if (currentRadius >= radius * 1.5) growing = false
        } else {
          currentRadius -= 0.5
          if (currentRadius <= radius) growing = true
        }

        marker.setRadius(currentRadius)
        setTimeout(animate, 100)
      }
      animate()
    }

    // 绑定点击事件
    marker.on('click', () => {
      const nodeId = p.node_id || p.id
      emit('node-click', { nodeId, properties: p, latlng, isHighlighted: true, rank: rankIndex + 1 })
    })
  })

  // 渲染完成后自动调整视野
  if (props.autoFitBounds && nodeIds.length > 0) {
    setTimeout(() => {
      fitToHighlightedNodes()
    }, 300)
  }
}

// 从Topology.vue复制的辅助函数
function zoomToCluster(feature) {
  const coords = feature?.geometry?.coordinates
  if (!coords || coords.length < 2 || !map) return
  const nextZoom = Math.min(map.getZoom() + 2, 18)
  map.flyTo([coords[1], coords[0]], nextZoom, { duration: 0.5 })
}

function getClusterRadius(count) {
  const n = Number(count) || 1
  if (n >= 100) return 14
  if (n >= 30) return 12
  if (n >= 10) return 10
  return 8
}

function getNodeColor(props) {
  const nodeType = String(props.node_type || props.nodeType || '').toLowerCase()

  if (nodeType.includes('plant')) return '#fa8c16'
  if (nodeType.includes('station')) return '#1677ff'
  if (nodeType.includes('substation')) return '#1677ff'
  if (nodeType.includes('transformer')) return '#722ed1'
  if (nodeType.includes('tower')) return '#52c41a'
  if (nodeType.includes('pole')) return '#52c41a'

  if (String(props.name || '').includes('电厂')) return '#fa8c16'
  if (String(props.name || '').includes('变电')) return '#1677ff'

  return '#1677ff'
}

function getNodeRadius(props) {
  const typeWeight = Number(props.type_weight)
  if (!Number.isNaN(typeWeight) && typeWeight > 0) {
    return Math.max(4, Math.min(8, 4 + typeWeight * 0.5))
  }
  return 5
}

function getEdgeColor(props) {
  const lineType = String(props.line_type || props.lineType || '').toLowerCase()

  if (lineType.includes('transmission')) return '#ff4d4f'
  if (lineType.includes('distribution')) return '#1677ff'
  if (lineType.includes('cable')) return '#13c2c2'

  const voltage = Number(props.voltage_kv ?? props.voltage)
  if (!Number.isNaN(voltage)) {
    if (voltage >= 500) return '#cf1322'
    if (voltage >= 220) return '#ff4d4f'
    if (voltage >= 110) return '#fa8c16'
  }

  return '#ff4d4f'
}

function getEdgeWeight(props) {
  const voltage = Number(props.voltage_kv ?? props.voltage)
  if (!Number.isNaN(voltage)) {
    if (voltage >= 500) return 4
    if (voltage >= 220) return 3
    if (voltage >= 110) return 2.5
  }
  return 2
}

function buildClusterPopup(p) {
  return `
    <div class="popup-wrap">
      <div class="popup-title">聚合节点</div>
      <div>包含节点数：${formatValue(p.cluster_count || p.count)}</div>
      <div>示例名称：${escapeHtml(p.name || '-')}</div>
      <div>示例类型：${escapeHtml(p.node_type || p.nodeType || '-')}</div>
      <div>最大电压(kV)：${formatValue(p.max_voltage_kv)}</div>
      <div class="popup-tip">点击可放大查看明细</div>
    </div>
  `
}

function buildNodePopup(p) {
  return `
    <div class="popup-wrap">
      <div class="popup-title">${escapeHtml(p.name || p.node_id || p.id || '节点')}</div>
      <div>节点ID：${escapeHtml(p.node_id || p.id || '-')}</div>
      <div>节点类型：${escapeHtml(p.node_type || p.nodeType || '-')}</div>
      <div>电压(kV)：${formatValue(p.voltage_kv ?? p.voltage)}</div>
      <div>频率(Hz)：${formatValue(p.frequency_hz)}</div>
      <div>容量(MW)：${formatValue(p.capacity_mw)}</div>
      <div>额定容量(MVA)：${formatValue(p.rating_mva)}</div>
      <div>类型权重：${formatValue(p.type_weight)}</div>
    </div>
  `
}

function formatValue(v) {
  if (v === null || v === undefined || v === '') return '-'
  return escapeHtml(v)
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function isFiniteNumber(v) {
  return typeof v === 'number' && Number.isFinite(v)
}

// 计算节点边界
function calculateNodesBounds(nodeIds) {
  if (!nodeIds || nodeIds.length === 0 || !nodeLayer || !nodeLayer.getLayers) return null

  const bounds = L.latLngBounds([])
  let hasBounds = false

  nodeLayer.getLayers().forEach(layer => {
    const feature = layer.feature
    if (feature && feature.properties) {
      const nodeId = feature.properties.node_id || feature.properties.id
      if (nodeId && nodeIds.includes(nodeId)) {
        const latlng = L.GeoJSON.coordsToLatLng(feature.geometry.coordinates)
        bounds.extend(latlng)
        hasBounds = true
      }
    }
  })

  return hasBounds ? bounds : null
}

// 根据节点ID获取经纬度坐标
function getNodeLatLng(nodeId) {
  if (!nodeId || !nodeLayer || !nodeLayer.getLayers) return null

  for (const layer of nodeLayer.getLayers()) {
    const feature = layer.feature
    if (feature && feature.properties) {
      const featureNodeId = feature.properties.node_id || feature.properties.id
      if (featureNodeId === nodeId) {
        return L.GeoJSON.coordsToLatLng(feature.geometry.coordinates)
      }
    }
  }
  return null
}

// 自动调整视野到高亮节点
function fitToHighlightedNodes() {
  if (!props.autoFitBounds || !props.highlightNodeIds || props.highlightNodeIds.length === 0 || !map) return

  const bounds = calculateNodesBounds(props.highlightNodeIds)
  if (bounds) {
    map.fitBounds(bounds, { padding: [50, 50], maxZoom: 12 })
  }
}

</script>

<style scoped>
.topology-map {
  width: 100%;
  height: 100%;
  min-height: 400px;
}
</style>