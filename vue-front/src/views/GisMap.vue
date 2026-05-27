<template>
  <div class="gis-page">
    <div class="sidebar">
      <h2 class="sidebar-title">电力设备GIS地图</h2>
      <div class="control-group">
        <label for="dataset-select">选择数据集</label>
        <select
          id="dataset-select"
          v-model="selectedDatasetIdStore"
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
          v-if="selectedDatasetIdStore"
          class="btn-load-dataset"
          @click="loadSelectedDataset"
          :disabled="loading"
        >
          加载数据集
        </button>
      </div>

      <div class="control-group">
        <button class="btn-upload" @click="triggerFolderSelect">选择设备文件夹</button>
        <input
          ref="fileInput"
          type="file"
          webkitdirectory
          directory
          multiple
          class="hidden-input"
          @change="handleFolderSelect"
        />
        <span v-if="uploaded" class="tip-success">SHP 文件上传成功</span>
        <span v-else class="tip-normal">请选择包含 SHP 文件的文件夹</span>
      </div>

      <div class="control-group">
        <button class="btn-draw" :disabled="!uploaded || loading" @click="startDraw">
          {{ loading ? "正在解析..." : "在地图上绘制设备" }}
        </button>
        <span v-if="loading" class="tip-loading">正在解析 SHP 文件并渲染地图...</span>
      </div>

      <div v-if="currentDatasetInfo" class="dataset-info-section">
        <h3 class="dataset-title">当前数据集</h3>
        <div class="dataset-details">
          <div class="dataset-row">
            <span class="dataset-label">名称</span>
            <span class="dataset-value">{{ currentDatasetInfo.dataset_info?.name || '未命名' }}</span>
          </div>
          <div class="dataset-row">
            <span class="dataset-label">要素总数</span>
            <span class="dataset-value">{{ currentDatasetInfo.stats?.total_features || 0 }}</span>
          </div>
          <div class="dataset-row">
            <span class="dataset-label">图层数</span>
            <span class="dataset-value">{{ Object.keys(currentDatasetInfo.stats?.layer_distribution || {}).length }}</span>
          </div>
          <button
            class="btn-delete-dataset"
            @click="deleteCurrentDataset"
            :disabled="loading"
          >
            删除数据集
          </button>
        </div>
      </div>

      <div v-if="currentDatasetInfo" class="control-group">
        <button
          class="btn-generate-topology"
          @click="generateTopology"
          :disabled="loading || generatingTopology"
        >
          {{ generatingTopology ? "正在生成拓扑数据..." : "解析为拓扑数据集" }}
        </button>
        <span v-if="generatingTopology" class="tip-loading">正在从GIS数据生成拓扑数据集...</span>
        <span v-if="topologyGenerationResult" class="tip-success">{{ topologyGenerationResult }}</span>
      </div>

      <div v-if="showLegend" class="legend-section">
        <h3 class="legend-title">图层控制</h3>
        <div class="legend-list">
          <div v-for="item in legendData" :key="item.layerName" class="legend-item">
            <input
              type="checkbox"
              :checked="item.checked"
              @change="toggleLayer(item.layerName, $event.target.checked)"
            />
            <span class="legend-color" :style="{ backgroundColor: item.color }"></span>
            <span class="legend-name">{{ item.layerName }}</span>
            <span class="legend-count">({{ item.count }})</span>
          </div>
        </div>
      </div>
    </div>

    <div id="map" class="map-container"></div>
  </div>
</template>

<script setup>
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { ref, onMounted, onBeforeUnmount, watch, computed } from 'vue'
import { useGisStore } from '@/stores/gis.store'
const gisStore = useGisStore()
let map = null
let baseLayer = null
let viewportFetchTimer = null

const fileInput = ref(null)
const uploaded = ref(false)
const loading = ref(false)
const currentFiles = ref([])
const showLegend = ref(false)
const legendData = ref([])
const layerCache = ref({})
const generatingTopology = ref(false)
const topologyGenerationResult = ref("")

const datasets = computed(() => gisStore.datasets)
const selectedDatasetIdStore = computed({
  get: () => gisStore.selectedDatasetId,
  set: (value) => gisStore.setSelectedDatasetId(value)
})
const currentDatasetInfo = computed(() => gisStore.currentDatasetInfo)
const currentDatasetId = computed(() => gisStore.currentDatasetId)

onMounted(() => {
  map = L.map('map', {
    preferCanvas: true,
    zoomControl: true
  }).setView([30, 114], 5)
  baseLayer = L.tileLayer(
    'http://webrd0{s}.is.autonavi.com/appmaptile?x={x}&y={y}&z={z}&lang=zh_cn&size=1&scale=1&style=8',
    {
      subdomains: ['1','2','3','4'],
      attribution: '© 高德地图'
    }
  )
  baseLayer.addTo(map)
  map.on('moveend', scheduleViewportFetch)
  map.on('zoomend', scheduleViewportFetch)
  loadDatasets()
})

onBeforeUnmount(() => {
  if (viewportFetchTimer) clearTimeout(viewportFetchTimer)
  if (map) {
    map.off('moveend', scheduleViewportFetch)
    map.off('zoomend', scheduleViewportFetch)
  }
})

async function loadDatasets() {
  try {
    const res = await fetch('http://localhost:8000/gis/datasets')
    const data = await res.json()
    if (res.ok && data.code === 200) {
      const newDatasets = data.data || []
      gisStore.setDatasets(newDatasets)
      if (newDatasets.length > 0 && !gisStore.selectedDatasetId) {
        gisStore.setSelectedDatasetId(newDatasets[0].dataset_id)
      }
      if (gisStore.currentDatasetId) {
        gisStore.setSelectedDatasetId(gisStore.currentDatasetId)
        setTimeout(() => loadSelectedDataset(), 100)
      }
    }
  } catch (err) {
    console.warn('加载数据集列表失败:', err)
  }
}

function triggerFolderSelect() {
  fileInput.value?.click()
}

function handleFolderSelect(e) {
  const files = e.target.files
  if (!files?.length) return
  currentFiles.value = Array.from(files)
  uploaded.value = true
}

async function startDraw() {
  if (!currentFiles.value.length) {
    alert(gisStore.selectedDatasetId ? '请先选择文件夹上传新数据，或点击加载已有数据' : '请先选择文件夹')
    return
  }
  const form = new FormData()
  currentFiles.value.forEach(file => form.append('files', file))
  loading.value = true
  clearAll()
  gisStore.setCurrentDatasetId(null)
  try {
    const res = await fetch('http://localhost:8000/gis/upload-shp', {
      method: 'POST',
      body: form
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data?.detail || data?.message || '上传失败')
    if (!data.dataset_id) throw new Error('未获取到数据集ID')
    gisStore.setCurrentDatasetId(data.dataset_id)
    alert(`上传成功！数据集ID: ${data.dataset_id}\n要素总数: ${data.summary?.feature_count || '未知'}`)
    await fetchLayerStats(data.dataset_id)
    await fetchViewportData()
    await loadDatasets()
    gisStore.setSelectedDatasetId(data.dataset_id)
    currentFiles.value = []
    uploaded.value = false
    fileInput.value.value = ''
  } catch (err) {
    console.error(err)
    alert(err?.message || '上传失败')
  } finally {
    loading.value = false
  }
}

async function fetchLayerStats(datasetId) {
  try {
    const res = await fetch(`http://localhost:8000/gis/layers/${datasetId}`)
    const data = await res.json()
    if (!res.ok) return null
    gisStore.setCurrentDatasetInfo({
      dataset_info: data.dataset_info,
      stats: data.stats
    })
    return data
  } catch (err) {
    return null
  }
}

function scheduleViewportFetch() {
  if (!gisStore.currentDatasetId || !map) return
  if (viewportFetchTimer) clearTimeout(viewportFetchTimer)
  viewportFetchTimer = setTimeout(() => fetchViewportData(), 300)
}

async function fetchViewportData() {
  if (!gisStore.currentDatasetId || !map) return
  try {
    const bounds = map.getBounds()
    const zoom = map.getZoom()
    let limit = 1000
    if (zoom < 8) limit = 500
    if (zoom > 12) limit = 2000
    const q = new URLSearchParams({
      dataset_id: gisStore.currentDatasetId,
      min_lng: bounds.getWest().toFixed(6),
      min_lat: bounds.getSouth().toFixed(6),
      max_lng: bounds.getEast().toFixed(6),
      max_lat: bounds.getNorth().toFixed(6),
      limit: limit + ''
    })
    const res = await fetch(`http://localhost:8000/gis/features?${q}`)
    const data = await res.json()
    if (res.ok) updateLayersWithFeatures(data.data || [])
  } catch (err) {}
}

function updateLayersWithFeatures(features) {
  if (!features?.length) return
  const grouped = {}
  features.forEach(f => {
    const layer = f.properties?.layer_name || '未知图层'
    if (!grouped[layer]) grouped[layer] = []
    grouped[layer].push(f)
  })
  Object.entries(grouped).forEach(([name, feats]) => {
    layerCache.value[name] ? updateLayerFeatures(name, feats) : createNewLayer(name, feats)
  })
  updateLegend()
}

function createNewLayer(layerName, features) {
  const color = getColor(layerName)
  const geoLayer = L.geoJSON({ type: 'FeatureCollection', features }, {
    renderer: L.canvas({ padding: 0.5 }),
    pointToLayer: (_, latlng) => L.circleMarker(latlng, {
      radius: getPointRadius(layerName), color, weight: 1, fillColor: color, fillOpacity: 0.9
    }),
    style: f => {
      const t = f.geometry?.type
      if (t === 'Polygon' || t === 'MultiPolygon') {
        return { color, weight: 2, opacity: 0.9, fillColor: color, fillOpacity: 0.22 }
      }
      return { color, weight: getLineWeight(layerName), opacity: 0.85 }
    },
    onEachFeature: (f, l) => {
      const p = f.properties || {}
      const title = p.device_name || p.NAME || p.name || layerName
      l.bindPopup(`
        <div style="min-width:180px">
          <div style="font-weight:600;margin-bottom:6px">${escapeHtml(title)}</div>
          <div>图层：${escapeHtml(layerName)}</div>
        </div>
      `, { maxWidth: 260 })
    }
  })
  const vis = gisStore.layerVisibility[layerName] !== false
  if (vis) geoLayer.addTo(map)
  layerCache.value[layerName] = {
    layer: geoLayer, color, checked: vis, count: features.length, features
  }
}

function updateLayerFeatures(layerName, newFeatures) {
  const item = layerCache.value[layerName]
  if (!item?.layer) return
  item.layer.clearLayers()
  item.layer.addData(newFeatures)
  item.count = newFeatures.length
  item.features = newFeatures
}

function toggleLayer(layerName, checked) {
  const item = layerCache.value[layerName]
  if (!item || !map) return
  checked ? item.layer.addTo(map) : item.layer.removeFrom(map)
  item.checked = checked
  gisStore.updateLayerVisibility(layerName, checked)
  updateLegend()
}

function updateLegend() {
  legendData.value = Object.keys(layerCache.value).map(k => ({
    layerName: k,
    color: layerCache.value[k].color,
    checked: layerCache.value[k].checked,
    count: layerCache.value[k].count
  }))
  showLegend.value = legendData.value.length > 0
}

function onDatasetChange() {}

async function loadSelectedDataset() {
  if (!gisStore.selectedDatasetId || loading.value) return
  loading.value = true
  clearAll()
  gisStore.setCurrentDatasetId(gisStore.selectedDatasetId)
  try {
    await fetchLayerStats(gisStore.selectedDatasetId)
    await fetchViewportData()
  } catch (err) {
    alert('加载失败：' + err.message)
  } finally {
    loading.value = false
  }
}

async function deleteCurrentDataset() {
  if (!gisStore.currentDatasetId || loading.value) return
  if (!confirm('确定删除此数据集？')) return
  loading.value = true
  try {
    const res = await fetch(`http://localhost:8000/gis/dataset/${gisStore.currentDatasetId}`, { method: 'DELETE' })
    if (!res.ok) throw new Error('删除失败')
    alert('删除成功')
    clearAll()
    gisStore.setSelectedDatasetId(null)
    await loadDatasets()
  } catch (err) {
    alert('删除失败：' + err.message)
  } finally {
    loading.value = false
  }
}

async function generateTopology() {
  if (!gisStore.currentDatasetId || generatingTopology.value) return

  if (!confirm('是否从当前GIS数据集生成拓扑数据？')) return

  generatingTopology.value = true
  topologyGenerationResult.value = ""

  try {
    const res = await fetch(`http://localhost:8000/gis/${gisStore.currentDatasetId}/generate-topology`, {
      method: 'POST'
    })
    const data = await res.json()

    if (res.ok && data.code === 200) {
      topologyGenerationResult.value = `拓扑数据生成成功！数据集ID: ${data.topology_dataset_id}，节点: ${data.summary.node_count}，边: ${data.summary.edge_count}`
      alert(`拓扑数据生成成功！\n新拓扑数据集ID: ${data.topology_dataset_id}\n节点数: ${data.summary.node_count}\n边数: ${data.summary.edge_count}\n\n您可以在拓扑页面查看新数据集`)
    } else {
      throw new Error(data.detail || data.message || '生成失败')
    }
  } catch (err) {
    console.error(err)
    alert('拓扑数据生成失败：' + err.message)
    topologyGenerationResult.value = ""
  } finally {
    generatingTopology.value = false
  }
}

function clearAll() {
  Object.values(layerCache.value).forEach(i => i?.layer?.removeFrom(map))
  layerCache.value = {}
  legendData.value = []
  showLegend.value = false
  gisStore.setCurrentDatasetId(null)
  gisStore.setCurrentDatasetInfo(null)
}

function getPointRadius(layerName) {
  if (layerName.includes('变电')) return 6
  if (layerName.includes('电厂')) return 7
  if (layerName.includes('变压')) return 5
  if (layerName.includes('杆塔')) return 4
  return 5
}

function getLineWeight(layerName) {
  if (layerName.includes('输电')) return 3
  if (layerName.includes('配电')) return 2.5
  if (layerName.includes('电缆')) return 2.5
  return 2
}

function getColor(layerName) {
  if (layerName.includes('变电')) return '#ff4d4f'
  if (layerName.includes('电厂')) return '#ff8c00'
  if (layerName.includes('变压')) return '#722ed1'
  if (layerName.includes('杆塔')) return '#52c41a'
  if (layerName.includes('输电')) return '#ff4d4f'
  if (layerName.includes('配电')) return '#1677ff'
  if (layerName.includes('电缆')) return '#13c2c2'
  return '#5b8ff9'
}

function escapeHtml(v) {
  return String(v ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}
</script>

<style scoped>
.gis-page {
  display: flex;
  width: 100%;
  height: 100%;
  overflow: hidden;
  background: #f5f7fa;
}

/* DeepSeek 风格侧边栏 */
.sidebar {
  width: 260px;
  background-color: #ffffff;
  border-right: 1px solid #e5e6eb;
  padding: 20px 20px 20px 12px;
  display: flex;
  flex-direction: column;
  gap: 20px;
  overflow-y: auto;
}

.sidebar-title {
  font-size: 16px;
  font-weight: 600;
  color: #1d2129;
  padding-bottom: 12px;
  border-bottom: 1px solid #e5e6eb;
  margin: 0;
}

.control-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.control-group label {
  font-size: 14px;
  font-weight: 500;
  color: #4e5969;
}

.dataset-select {
  height: 36px;
  padding: 0 12px;
  border: 1px solid #dcdfe6;
  border-radius: 6px;
  font-size: 14px;
  color: #333;
  background: #fff;
  transition: border-color 0.2s ease;
}

.dataset-select:focus {
  outline: none;
  border-color: #1677ff;
}

/* 按钮统一 DeepSeek 风格 */
.btn-upload,
.btn-draw,
.btn-load-dataset,
.btn-delete-dataset,
.btn-generate-topology {
  height: 36px;
  border-radius: 6px;
  font-size: 14px;
  font-weight: 500;
  border: 1px solid transparent;
  cursor: pointer;
  transition: all 0.2s ease;
  display: flex;
  align-items: center;
  justify-content: center;
}

.btn-upload {
  background-color: white;
  color: #1677ff;
  border-color: #1677ff;
}
.btn-upload:hover {
  background-color: #1677ff;
  color: white;
}

.btn-draw {
  background-color: #1677ff;
  color: #fff;
  border: none;
}
.btn-draw:hover {
  background-color: #4096ff;
}
.btn-draw:disabled {
  background-color: #dcdfe6;
  color: #86909c;
  cursor: not-allowed;
}

.btn-load-dataset {
  background-color: white;
  color: #1677ff;
  border-color: #1677ff;
}
.btn-load-dataset:hover {
  background-color: #1677ff;
  color: white;
}
.btn-load-dataset:disabled {
  background-color: white;
  border-color: #dcdfe6;
  color: #dcdfe6;
  cursor: not-allowed;
}

.btn-delete-dataset {
  background-color: white;
  color: #ff4d4f;
  border-color: #ff4d4f;
  margin-top: 10px;
}
.btn-delete-dataset:hover {
  background-color: #ff4d4f;
  color: white;
}
.btn-delete-dataset:disabled {
  background-color: white;
  border-color: #dcdfe6;
  color: #dcdfe6;
  cursor: not-allowed;
}

.btn-generate-topology {
  background-color: white;
  color: #722ed1;
  border-color: #722ed1;
  margin-top: 8px;
}
.btn-generate-topology:hover {
  background-color: #722ed1;
  color: white;
}
.btn-generate-topology:disabled {
  background-color: white;
  border-color: #dcdfe6;
  color: #dcdfe6;
  cursor: not-allowed;
}

/* 提示文字 */
.tip-normal {
  font-size: 13px;
  color: #86909c;
}
.tip-success {
  font-size: 13px;
  color: #00b42a;
}
.tip-loading {
  font-size: 13px;
  color: #1677ff;
}

/* 数据集卡片 */
.dataset-info-section {
  padding: 14px;
  background-color: #f7f8fa;
  border: 1px solid #e5e6eb;
  border-radius: 8px;
}

.dataset-title {
  font-size: 14px;
  font-weight: 600;
  color: #1d2129;
  margin: 0 0 10px 0;
  padding-bottom: 8px;
  border-bottom: 1px solid #e5e6eb;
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
  font-size: 13px;
}

.dataset-label {
  color: #4e5969;
  font-weight: 500;
}

.dataset-value {
  color: #1d2129;
  font-weight: 400;
}

.dataset-value.small {
  font-size: 12px;
  color: #86909c;
}

/* 图层控制 */
.legend-section {
  margin-top: 4px;
}

.legend-title {
  font-size: 14px;
  font-weight: 600;
  color: #1d2129;
  margin: 0 0 10px 0;
  padding-bottom: 8px;
  border-bottom: 1px solid #e5e6eb;
}

.legend-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.legend-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}

.legend-color {
  width: 14px;
  height: 14px;
  border-radius: 3px;
  border: 1px solid rgba(0,0,0,0.08);
}

.legend-name {
  flex: 1;
  color: #333;
}

.legend-count {
  color: #86909c;
  font-size: 12px;
}

.hidden-input {
  display: none;
}

.map-container {
  flex: 1;
  height: 100%;
}
</style>