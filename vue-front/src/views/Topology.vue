<template>
  <div class="topology-page">
    <div class="topology-sidebar">
      <!-- 固定区域：页面标题、操作提示、数据集选择、文件上传 -->
      <div class="sidebar-fixed">
        <h2 class="page-title">电力网络拓扑图</h2>
        <!-- <p class="tips">上传 nodes.csv 和 edges.csv，按当前视野范围懒加载；低缩放自动聚合，高缩放显示明细。</p> -->

        <div class="control-group">
          <label for="dataset-select">选择数据集:</label>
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
          <div class="dataset-buttons">
            <button
              v-if="selectedDatasetIdStore"
              class="btn-load-dataset"
              @click="loadSelectedDataset"
              :disabled="loadingUpload"
            >
              加载数据集
            </button>
            <button
              v-if="currentDatasetId"
              class="btn-delete-dataset"
              @click="deleteCurrentDataset"
              :disabled="loadingUpload"
            >
              删除数据集
            </button>
          </div>
        </div>

        <div class="upload-title">从设备上传文件：</div>

        <div class="upload-area">
          <div class="file-input-row">
            <div class="file-input-button">
              <input type="file" accept=".csv" @change="handleNodesUpload" id="nodes-upload" />
              <label for="nodes-upload" class="custom-file-button">上传节点文件</label>
              <span class="file-name">{{ nodesName || '未选择' }}</span>
            </div>
            <div class="file-input-button">
              <input type="file" accept=".csv" @change="handleEdgesUpload" id="edges-upload" />
              <label for="edges-upload" class="custom-file-button">上传边文件</label>
              <span class="file-name">{{ edgesName || '未选择' }}</span>
            </div>
          </div>

          <div class="btn-row">
            <button class="draw-btn" :disabled="!nodesFile || !edgesFile || loadingUpload" @click="uploadAndInit">
              {{ loadingUpload ? '加载中...' : '绘制拓扑图' }}
            </button>
            <button class="clear-btn" :disabled="loadingUpload" @click="clearMap">
              清空图层
            </button>
          </div>
        </div>
      </div>

      <!-- 可滚动区域：数据卡片（折叠面板）和状态文本 -->
      <div class="sidebar-scrollable">
        <el-collapse v-model="activeNames" class="custom-collapse">
          <!-- 数据集信息面板 -->
          <el-collapse-item
            v-if="currentDatasetInfo"
            name="dataset-info"
            class="custom-collapse-item"
          >
            <template #title>
              <div class="custom-collapse-header">
                <span>当前数据集</span>
                <span class="collapse-icon" :class="{ expanded: activeNames.includes('dataset-info') }">›</span>
              </div>
            </template>
            <div class="custom-collapse-content">
              <div class="summary-card dataset-info-card">
                <div class="summary-title">
                  当前数据集
                  <button class="btn-edit-dataset" @click="openEditForm">编辑</button>
                </div>
                <div class="summary-item">名称：{{ currentDatasetInfo.dataset_info?.name || '未命名' }}</div>
                <div class="summary-item">描述：{{ currentDatasetInfo.dataset_info?.description || '无描述' }}</div>
                <div class="summary-item">节点数：{{ currentDatasetInfo.summary?.node_count || 0 }}</div>
                <div class="summary-item">边数：{{ currentDatasetInfo.summary?.edge_count || 0 }}</div>
                <div class="summary-item">上传时间：{{ formatDate(currentDatasetInfo.dataset_info?.uploaded_at) }}</div>
              </div>
            </div>
          </el-collapse-item>


          <!-- 当前视野面板 -->
          <el-collapse-item
            v-if="viewportStats"
            name="viewport-stats"
            class="custom-collapse-item"
          >
            <template #title>
              <div class="custom-collapse-header">
                <span>当前视野</span>
                <span class="collapse-icon" :class="{ expanded: activeNames.includes('viewport-stats') }">›</span>
              </div>
            </template>
            <div class="custom-collapse-content">
              <div class="summary-card">
                <div class="summary-title">当前视野</div>
                <div class="summary-item">原始节点：{{ viewportStats.raw_node_count }}</div>
                <div class="summary-item">渲染节点：{{ viewportStats.render_node_count }}</div>
                <div class="summary-item">渲染边：{{ viewportStats.render_edge_count }}</div>
                <div class="summary-item">聚合状态：{{ viewportStats.clustered ? '已聚合' : '明细' }}</div>
              </div>
            </div>
          </el-collapse-item>
        </el-collapse>

        <!-- 状态文本保持在可滚动区域底部 -->
        <div class="status-text">
          <span v-if="currentDatasetId">拖动或缩放地图会自动刷新范围数据</span>
          <span v-else>请先上传 CSV 或选择数据集</span>
        </div>
      </div>

      <!-- 编辑数据集模态框（全局，保持在侧边栏内） -->
      <div v-if="showEditForm && currentDatasetInfo" class="modal-overlay" @click.self="cancelEdit">
        <div class="modal-content">
          <h3>编辑数据集信息</h3>
          <div class="form-group">
            <label>数据集名称</label>
            <input type="text" v-model="editForm.name" placeholder="输入数据集名称" />
          </div>
          <div class="form-group">
            <label>数据集描述</label>
            <textarea v-model="editForm.description" placeholder="输入数据集描述" rows="3"></textarea>
          </div>
          <div class="modal-actions">
            <button class="btn-cancel" @click="cancelEdit">取消</button>
            <button class="btn-save" @click="saveDatasetEdit" :disabled="savingEdit">保存</button>
          </div>
        </div>
      </div>
    </div>

    <div class="topology-main">
      <TopologyMap
        :datasetId="currentDatasetId"
        :center="mapCenter"
        :zoom="mapZoom"
        :includeEdges="true"
        :showControls="true"
        @node-click="handleNodeClick"
        @viewport-change="handleViewportChange"
        @map-initialized="handleMapInitialized"
        ref="topologyMapRef"
      />
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { useTopologyStore } from '@/stores/topology.store'
import { ElCollapse, ElCollapseItem } from 'element-plus'
import 'element-plus/dist/index.css'
import TopologyMap from '@/components/maps/TopologyMap.vue'

const API_BASE = 'http://localhost:8000'
const topologyStore = useTopologyStore()

const nodesFile = ref(null)
const edgesFile = ref(null)
const nodesName = ref('')
const edgesName = ref('')
const loadingUpload = ref(false)

// 编辑数据集相关
const showEditForm = ref(false)
const savingEdit = ref(false)
const editForm = ref({
  name: '',
  description: ''
})

// 使用computed从store获取状态
const viewportStats = computed(() => topologyStore.viewportStats)
const datasets = computed(() => topologyStore.datasets)
const selectedDatasetIdStore = computed({
  get: () => topologyStore.selectedDatasetId,
  set: (value) => topologyStore.setSelectedDatasetId(value)
})
const currentDatasetInfo = computed(() => topologyStore.currentDatasetInfo)
const currentDatasetId = computed(() => topologyStore.currentDatasetId)

// 折叠面板状态管理 - 默认展开数据集信息面板
const activeNames = ref(['dataset-info'])

// TopologyMap组件相关
const topologyMapRef = ref(null)
const mapCenter = ref([30, 114])
const mapZoom = ref(6)

function handleNodeClick(event) {
  const { nodeId, properties, latlng, isHighlighted, rank } = event
  console.log('节点点击:', nodeId, properties, isHighlighted ? `排名: ${rank}` : '')
  // 可以在这里实现节点详情显示等逻辑
}

function handleViewportChange(event) {
  const { bounds, zoom } = event
  // 可以在这里处理视野变化，如更新统计信息
  mapZoom.value = zoom
}

function handleMapInitialized(mapInstance) {
  console.log('地图已初始化', mapInstance)
  // 可以在这里保存地图实例引用或执行初始化操作
}

function clearMap() {
  // 清除store状态
  topologyStore.clear()
  topologyStore.setSummary(null)
  topologyStore.setViewportStats(null)

  // 如果组件存在，重新加载视图
  if (topologyMapRef.value) {
    topologyMapRef.value.reloadViewport()
  }

  alert('地图图层已清空')
}

onMounted(() => {
  // 加载数据集列表
  loadDatasets()
})

function handleNodesUpload(e) {
  const file = e.target.files?.[0]
  if (!file) return
  nodesFile.value = file
  nodesName.value = file.name
}

function handleEdgesUpload(e) {
  const file = e.target.files?.[0]
  if (!file) return
  edgesFile.value = file
  edgesName.value = file.name
}

async function uploadAndInit() {
  if (!nodesFile.value || !edgesFile.value) {
    alert('请先选择 nodes.csv 和 edges.csv')
    return
  }

  loadingUpload.value = true
  // 清除store中的旧状态
  topologyStore.setSummary(null)
  topologyStore.setViewportStats(null)
  topologyStore.clear()  // 清除所有数据集相关状态

  try {
    const formData = new FormData()
    formData.append('nodes_file', nodesFile.value)
    formData.append('edges_file', edgesFile.value)

    const res = await fetch(`${API_BASE}/topology/upload-csv`, {
      method: 'POST',
      body: formData
    })
    const data = await res.json()

    if (!res.ok || data.code !== 200) {
      throw new Error(data.detail || data.msg || '上传失败')
    }

    topologyStore.setSummary(data.summary || null)

    const bbox = data.bbox
    if (bbox && isFiniteNumber(bbox.min_lat) && isFiniteNumber(bbox.min_lng) && isFiniteNumber(bbox.max_lat) && isFiniteNumber(bbox.max_lng)) {
      // 通过组件ref调整视野
      if (topologyMapRef.value) {
        const bounds = [
          [bbox.min_lat, bbox.min_lng],
          [bbox.max_lat, bbox.max_lng]
        ]
        topologyMapRef.value.fitBounds(bounds, { padding: [30, 30] })
      }
    }

    // 设置dataset_id，组件会自动加载
    if (data.summary?.dataset_id) {
      topologyStore.setCurrentDatasetId(data.summary.dataset_id)
      topologyStore.setSelectedDatasetId(data.summary.dataset_id)
    }

    alert(`数据集上传成功！节点数: ${data.summary?.node_count || 0}, 边数: ${data.summary?.edge_count || 0}`)

    // 刷新数据集列表
    await loadDatasets()
  } catch (err) {
    console.error(err)
    alert(err?.message || '上传或初始化失败')
  } finally {
    loadingUpload.value = false
  }
}

function isFiniteNumber(v) {
  return typeof v === 'number' && Number.isFinite(v)
}

// 加载数据集列表
async function loadDatasets() {
  try {
    const res = await fetch('http://localhost:8000/topology/datasets')
    const data = await res.json()

    if (res.ok && data.code === 200) {
      const newDatasets = data.data || []
      topologyStore.setDatasets(newDatasets)

      // 如果store中没有选中的数据集，且有可用数据集，选择第一个
      if (newDatasets.length > 0 && !topologyStore.selectedDatasetId) {
        topologyStore.setSelectedDatasetId(newDatasets[0].dataset_id)
      }

      // 如果存在当前加载的数据集ID，自动加载该数据集
      if (topologyStore.currentDatasetId) {
        // 确保选中的数据集ID与当前加载的数据集一致
        topologyStore.setSelectedDatasetId(topologyStore.currentDatasetId)
        // 延迟加载，确保UI更新完成
        setTimeout(() => {
          loadSelectedDataset()
        }, 100)
      }
    }
  } catch (err) {
    console.warn('加载数据集列表失败:', err)
  }
}

// 数据集选择变化处理
function onDatasetChange() {
  // 如果选择了数据集，可以自动加载或者等待用户点击加载按钮
  console.log('选择了数据集:', topologyStore.selectedDatasetId)
}

// 加载选中的数据集
async function loadSelectedDataset() {
  if (!topologyStore.selectedDatasetId || loadingUpload.value) return

  loadingUpload.value = true

  try {
    // 获取数据集信息
    const res = await fetch(`http://localhost:8000/topology/summary?dataset_id=${topologyStore.selectedDatasetId}`)
    const data = await res.json()

    if (!res.ok) {
      throw new Error(data?.detail || '获取数据集信息失败')
    }

    topologyStore.setCurrentDatasetInfo({
      dataset_info: data.dataset_info,
      summary: data.summary
    })
    topologyStore.setCurrentDatasetId(topologyStore.selectedDatasetId)

    // 如果数据集有边界框，调整地图视野
    const bbox = data.dataset_info?.bbox_min_x !== undefined ? {
      min_lng: data.dataset_info.bbox_min_x,
      min_lat: data.dataset_info.bbox_min_y,
      max_lng: data.dataset_info.bbox_max_x,
      max_lat: data.dataset_info.bbox_max_y
    } : null

    if (bbox && isFiniteNumber(bbox.min_lat) && isFiniteNumber(bbox.min_lng) && isFiniteNumber(bbox.max_lat) && isFiniteNumber(bbox.max_lng) && topologyMapRef.value) {
      const bounds = [
        [bbox.min_lat, bbox.min_lng],
        [bbox.max_lat, bbox.max_lng]
      ]
      topologyMapRef.value.fitBounds(bounds, { padding: [30, 30] })
    }

  } catch (err) {
    console.error('加载数据集失败:', err)
    alert(`加载数据集失败: ${err.message}`)
  } finally {
    loadingUpload.value = false
  }
}

// 删除当前数据集
async function deleteCurrentDataset() {
  if (!topologyStore.currentDatasetId || loadingUpload.value) return

  const confirmDelete = confirm(`确定要删除数据集 "${topologyStore.currentDatasetInfo?.dataset_info?.name || topologyStore.currentDatasetId}" 吗？`)
  if (!confirmDelete) return

  loadingUpload.value = true

  try {
    const res = await fetch(`http://localhost:8000/topology/dataset/${topologyStore.currentDatasetId}`, {
      method: 'DELETE'
    })

    if (!res.ok) {
      const data = await res.json()
      throw new Error(data?.detail || '删除失败')
    }

    alert('数据集删除成功！')

    // 清空当前显示和状态
    clearMap()

    // 刷新数据集列表
    await loadDatasets()

  } catch (err) {
    console.error('删除数据集失败:', err)
    alert(`删除失败: ${err.message}`)
  } finally {
    loadingUpload.value = false
  }
}

// 编辑数据集
function openEditForm() {
  if (!currentDatasetInfo.value) return
  editForm.value = {
    name: currentDatasetInfo.value.dataset_info?.name || '',
    description: currentDatasetInfo.value.dataset_info?.description || ''
  }
  showEditForm.value = true
}

async function saveDatasetEdit() {
  if (!topologyStore.currentDatasetId || savingEdit.value) return

  savingEdit.value = true

  try {
    const params = new URLSearchParams()
    if (editForm.value.name !== undefined) params.append('name', editForm.value.name)
    if (editForm.value.description !== undefined) params.append('description', editForm.value.description)

    const res = await fetch(`${API_BASE}/topology/dataset/${topologyStore.currentDatasetId}?${params.toString()}`, {
      method: 'PUT'
    })

    if (!res.ok) {
      const data = await res.json()
      throw new Error(data?.detail || '更新失败')
    }

    // 更新store中的当前数据集信息
    const updatedInfo = { ...currentDatasetInfo.value }
    if (updatedInfo.dataset_info) {
      if (editForm.value.name !== undefined) updatedInfo.dataset_info.name = editForm.value.name
      if (editForm.value.description !== undefined) updatedInfo.dataset_info.description = editForm.value.description
    }
    topologyStore.setCurrentDatasetInfo(updatedInfo)

    // 刷新数据集列表
    await loadDatasets()

    alert('数据集信息已更新！')
    showEditForm.value = false
  } catch (err) {
    console.error('更新数据集失败:', err)
    alert(`更新失败: ${err.message}`)
  } finally {
    savingEdit.value = false
  }
}

function cancelEdit() {
  showEditForm.value = false
  editForm.value = { name: '', description: '' }
}

// 格式化日期
function formatDate(dateString) {
  if (!dateString) return '-'
  try {
    const date = new Date(dateString)
    return date.toLocaleString('zh-CN', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit'
    })
  } catch (e) {
    return dateString
  }
}
</script>

<style scoped>
.topology-page {
  width: 100%;
  height: 100vh;
  display: flex;
  overflow: hidden;
  background: #f5f7fa;
}

.topology-sidebar {
  width: 300px;
  height: 100vh;
  background: #ffffff;
  border-right: 1px solid #e8e8e8;
  padding: 20px 20px 20px 12px;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.topology-main {
  flex: 1;
  height: 100%;
}

/* 调整标题样式，与GisMap保持一致 */
.page-title {
  margin: 0 0 16px 0;
  font-size: 16px; /* 对标GisMap的sidebar-title */
  font-weight: 600; /* 对标GisMap的sidebar-title */
  color: #1d2129; /* 对标GisMap的sidebar-title */
  padding-bottom: 12px; /* 对标GisMap的sidebar-title */
  border-bottom: 1px solid #e5e6eb; /* 对标GisMap的sidebar-title */
}

.tips {
  margin: 0;
  color: #666;
  line-height: 1.6;
  font-size: 14px;
}

.control-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 18px; /* 对标GisMap的control-group间距 */
}

/* 调整数据集选择标签样式，与GisMap保持一致 */
.control-group label {
  font-size: 14px;
  font-weight: 500;
  color: #4e5969; /* 对标GisMap的control-group label */
}

/* 上传文件标题样式 */
.upload-title {
  font-size: 14px;
  font-weight: 500;
  color: #4e5969;
  margin-top: 18px;
  margin-bottom: 8px;
}

/* 调整下拉选择框样式，与GisMap保持一致 */
.dataset-select {
  height: 36px; /* 对标GisMap的dataset-select */
  padding: 0 12px; /* 对标GisMap的dataset-select */
  border: 1px solid #dcdfe6; /* 对标GisMap的dataset-select */
  border-radius: 6px; /* 对标GisMap的dataset-select */
  font-size: 14px; /* 对标GisMap的dataset-select */
  color: #333; /* 对标GisMap的dataset-select */
  background: #fff; /* 对标GisMap的dataset-select */
  transition: border-color 0.2s ease; /* 对标GisMap的dataset-select */
}

.dataset-select:focus {
  outline: none;
  border-color: #1677ff; /* 对标GisMap的dataset-select */
}

/* 调整下拉框默认选项文字样式 */
.dataset-select option[value=""] {
  color: #86909c; /* 对标GisMap的提示文字颜色 */
}

.btn-load-dataset {
  flex: 1;
  padding: 0 12px; /* 统一按钮内边距 */
  height: 36px; /* 对标GisMap的按钮高度 */
  border: 1px solid #1677ff;
  border-radius: 6px;
  background: white;
  color: #1677ff;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s ease;
  display: flex;
  align-items: center;
  justify-content: center;
}

.btn-load-dataset:hover {
  background: #1677ff;
  color: white;
}

.btn-load-dataset:disabled {
  border: 1px solid #dcdfe6;
  background: white;
  color: #dcdfe6;
  cursor: not-allowed;
}

.upload-area {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin-top: 18px; /* 对标GisMap的control-group间距 */
}

.file-input {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.input-label {
  font-size: 14px;
  font-weight: 500;
  color: #4e5969; /* 统一标签颜色 */
}

.file-input input[type="file"] {
  color: transparent;
  width: 100%;
}

.file-name {
  font-size: 13px;
  color: #86909c; /* 对标GisMap的提示文字颜色 */
  word-break: break-all;
}

.btn-row {
  display: flex;
  gap: 10px;
  margin-top: 4px;
}

.file-input-row {
  display: flex;
  gap: 10px;
}

.file-input-button {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.file-input-button input[type="file"] {
  display: none;
}

.custom-file-button {
  height: 36px;
  border: 1px solid #1677ff;
  border-radius: 6px;
  background: white;
  color: #1677ff;
  font-size: 14px;
  cursor: pointer;
  transition: 0.2s;
  display: flex;
  align-items: center;
  justify-content: center;
}

.custom-file-button:hover {
  background: #1677ff;
  color: white;
}

.draw-btn,
.clear-btn {
  flex: 1;
  height: 36px; /* 对标GisMap的按钮高度 */
  border: none;
  border-radius: 6px;
  cursor: pointer;
  color: white;
  font-size: 14px;
  transition: 0.2s;
}

.draw-btn {
  background: #1677ff;
}

.clear-btn {
  border: 1px solid #595959;
  background: white;
  color: #595959;
}

.clear-btn:hover {
  background: #595959;
  color: white;
}

.draw-btn:disabled,
.clear-btn:disabled {
  background: #dcdfe6; /* 对标GisMap的禁用按钮背景 */
  cursor: not-allowed;
}

.clear-btn:disabled {
  border-color: #dcdfe6;
  color: #dcdfe6;
  background: white;
}

.summary-card {
  margin-top: 4px;
  padding: 14px 16px;
  border-radius: 8px;
  background: #fafafa;
  border: 1px solid #eeeeee;
}

.summary-title {
  font-size: 15px;
  font-weight: 700;
  margin-bottom: 10px;
  color: #222;
}

.summary-item,
.status-text {
  font-size: 14px;
  color: #444;
  line-height: 1.8;
}

.map-container {
  width: 100%;
  height: 100%;
}

:deep(.leaflet-popup-content) {
  margin: 10px 12px;
  line-height: 1.6;
  font-size: 13px;
}

:deep(.popup-wrap) {
  min-width: 220px;
}

:deep(.popup-title) {
  font-size: 14px;
  font-weight: 700;
  margin-bottom: 8px;
  color: #222;
}

:deep(.popup-tip) {
  margin-top: 6px;
  color: #fa541c;
  font-size: 12px;
}

/* 数据集按钮组 */
.dataset-buttons {
  display: flex;
  gap: 10px;
  margin-top: 8px;
}

.btn-delete-dataset {
  flex: 1;
  padding: 0 12px; /* 统一按钮内边距 */
  height: 36px; /* 对标GisMap的按钮高度 */
  border: 1px solid #ff4d4f;
  border-radius: 6px;
  background: white;
  color: #ff4d4f;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s ease;
  display: flex;
  align-items: center;
  justify-content: center;
}

.btn-delete-dataset:hover {
  background: #ff4d4f;
  color: white;
}

.btn-delete-dataset:disabled {
  border: 1px solid #dcdfe6;
  background: white;
  color: #dcdfe6;
  cursor: not-allowed;
}

/* 数据集信息卡片 */
.dataset-info-card {
  position: relative;
}

.btn-edit-dataset {
  position: absolute;
  top: 14px;
  right: 16px;
  padding: 4px 10px;
  border: 1px solid #1677ff;
  border-radius: 4px;
  background: white;
  color: #1677ff;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-edit-dataset:hover {
  background: #1677ff;
  color: white;
}

/* 模态框样式 */
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  background: rgba(0, 0, 0, 0.5);
  display: flex;
  justify-content: center;
  align-items: center;
  z-index: 1000;
}

.modal-content {
  background: white;
  border-radius: 8px;
  padding: 24px;
  min-width: 400px;
  max-width: 500px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.15);
}

.modal-content h3 {
  margin: 0 0 20px 0;
  font-size: 18px;
  font-weight: 600;
  color: #222;
}

.form-group {
  margin-bottom: 16px;
}

.form-group label {
  display: block;
  margin-bottom: 6px;
  font-size: 14px;
  font-weight: 500;
  color: #333;
}

.form-group input,
.form-group textarea {
  width: 100%;
  padding: 8px 12px;
  border: 1px solid #d9d9d9;
  border-radius: 6px;
  font-size: 14px;
  color: #222;
  box-sizing: border-box;
}

.form-group input:focus,
.form-group textarea:focus {
  outline: none;
  border-color: #1677ff;
}

.form-group textarea {
  resize: vertical;
}

.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 24px;
}

.btn-cancel {
  padding: 8px 16px;
  border: 1px solid #d9d9d9;
  border-radius: 6px;
  background: white;
  color: #666;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-cancel:hover {
  border-color: #999;
  color: #222;
}

.btn-save {
  padding: 8px 16px;
  border: none;
  border-radius: 6px;
  background: #52c41a;
  color: white;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.btn-save:hover {
  background: #73d13d;
}

.btn-save:disabled {
  background: #dcdfe6;
  cursor: not-allowed;
}

/* 侧边栏布局优化 */
.sidebar-fixed {
  flex-shrink: 0;
}

.sidebar-scrollable {
  flex: 1;
  overflow-y: auto;
  overflow-x: hidden;
  margin-top: 10px;
}

/* 自定义折叠面板样式 */
.custom-collapse {
  border: none;
  background: transparent;
}

.custom-collapse-item {
  margin-bottom: 12px;
  border-radius: 8px;
  overflow: hidden;
  border: 1px solid #eeeeee;
}

.custom-collapse-header {
  background: #fafafa;
  padding: 14px 16px;
  font-size: 15px;
  font-weight: 700;
  color: #222;
  cursor: pointer;
  display: flex;
  justify-content: space-between;
  align-items: center;
  transition: background-color 0.2s;
}

.custom-collapse-header:hover {
  background: #f5f5f5;
}

.custom-collapse-content {
  padding: 14px 16px;
  background: white;
}

/* 折叠图标样式 */
.collapse-icon {
  transition: transform 0.2s;
  color: #666;
  font-size: 16px;
}

.collapse-icon.expanded {
  transform: rotate(90deg);
}

/* 隐藏Element Plus默认的折叠箭头 */
.custom-collapse :deep(.el-collapse-item__header .el-collapse-item__arrow) {
  display: none;
}

/* 调整折叠面板内部卡片样式 */
.custom-collapse-content .summary-card {
  margin-top: 0;
  border: none;
  background: transparent;
  padding: 0;
}

.custom-collapse-content .summary-title {
  font-size: 15px;
  font-weight: 700;
  margin-bottom: 10px;
  color: #222;
}

.custom-collapse-content .summary-item {
  font-size: 14px;
  color: #444;
  line-height: 1.8;
}

/* 数据集信息卡片特殊处理 */
.custom-collapse-content .dataset-info-card {
  position: relative;
}

.custom-collapse-content .btn-edit-dataset {
  position: absolute;
  top: 0;
  right: 0;
  padding: 4px 10px;
  border: 1px solid #1677ff;
  border-radius: 4px;
  background: white;
  color: #1677ff;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.custom-collapse-content .btn-edit-dataset:hover {
  background: #1677ff;
  color: white;
}
</style>