import re
import sys

def modify_vue_file():
    filepath = 'vue-front/src/views/NodeRecognition.vue'
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    template_match = re.search(r'<template>(.*?)</template>', content, re.DOTALL)
    script_match = re.search(r'<script setup>(.*?)</script>', content, re.DOTALL)
    style_match = re.search(r'<style scoped>(.*?)</style>', content, re.DOTALL)

    if not template_match or not script_match or not style_match:
        print("Could not find all blocks")
        sys.exit(1)

    script = script_match.group(1)
    style = style_match.group(1)

    # Modify template to Dashboard Layout
    new_template = """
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
"""

    script = script.replace("{ id: 'map', label: '地图可视化' }", "")
    script = script.replace("const tabs = [\n  { id: 'ranking', label: '节点排名' },\n  { id: 'metrics', label: '网络指标' },\n  { id: 'parameters', label: '参数信息' },\n  \n]", "const tabs = [\n  { id: 'ranking', label: '节点排名' },\n  { id: 'metrics', label: '网络指标' },\n  { id: 'parameters', label: '参数信息' }\n]")
    # also remove trailing comma or empty lines if any
    script = re.sub(r",\s*\{ id: 'map', label: '地图可视化' \}", "", script)

    dashboard_styles = """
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
"""

    new_style = style + "\n" + dashboard_styles

    new_content = f"<template>\n{new_template}\n</template>\n\n<script setup>\n{script}\n</script>\n\n<style scoped>\n{new_style}\n</style>\n"

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(new_content)

    print("Modification complete")

if __name__ == '__main__':
    modify_vue_file()
