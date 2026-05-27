import { defineStore } from 'pinia'

export const useTopologyStore = defineStore('topology', {
  state: () => ({
    // 当前加载的数据集ID
    currentDatasetId: localStorage.getItem('topology_currentDatasetId') || null,
    // 下拉选中的数据集ID
    selectedDatasetId: localStorage.getItem('topology_selectedDatasetId') || null,
    // 数据集列表缓存
    datasets: JSON.parse(localStorage.getItem('topology_datasets') || '[]'),
    // 当前数据集信息缓存
    currentDatasetInfo: JSON.parse(localStorage.getItem('topology_currentDatasetInfo') || 'null'),
    // 上传后的摘要信息（向后兼容）
    summary: JSON.parse(localStorage.getItem('topology_summary') || 'null'),
    // 当前视野统计（可选缓存）
    viewportStats: JSON.parse(localStorage.getItem('topology_viewportStats') || 'null'),
    // 关键节点识别分析结果缓存（防解析失败）
    analysisResults: (() => {
      try {
        const raw = localStorage.getItem('topology_analysisResults')
        return raw ? JSON.parse(raw) : null
      } catch (e) {
        console.warn('读取 analysisResults 缓存失败，已忽略:', e.message)
        localStorage.removeItem('topology_analysisResults')
        return null
      }
    })(),
    // 算法对比结果缓存
    benchmarkResults: (() => {
      try {
        const raw = localStorage.getItem('topology_benchmarkResults')
        return raw ? JSON.parse(raw) : null
      } catch (e) {
        console.warn('读取 benchmarkResults 缓存失败，已忽略:', e.message)
        localStorage.removeItem('topology_benchmarkResults')
        return null
      }
    })()
  }),
  actions: {
    setCurrentDatasetId(id) {
      this.currentDatasetId = id
      if (id) {
        localStorage.setItem('topology_currentDatasetId', id)
      } else {
        localStorage.removeItem('topology_currentDatasetId')
      }
    },
    setSelectedDatasetId(id) {
      this.selectedDatasetId = id
      if (id) {
        localStorage.setItem('topology_selectedDatasetId', id)
      } else {
        localStorage.removeItem('topology_selectedDatasetId')
      }
    },
    setDatasets(datasets) {
      this.datasets = datasets
      localStorage.setItem('topology_datasets', JSON.stringify(datasets))
    },
    setCurrentDatasetInfo(info) {
      this.currentDatasetInfo = info
      localStorage.setItem('topology_currentDatasetInfo', JSON.stringify(info))
    },
    setSummary(summary) {
      this.summary = summary
      if (summary) {
        localStorage.setItem('topology_summary', JSON.stringify(summary))
      } else {
        localStorage.removeItem('topology_summary')
      }
    },
    setViewportStats(stats) {
      this.viewportStats = stats
      if (stats) {
        localStorage.setItem('topology_viewportStats', JSON.stringify(stats))
      } else {
        localStorage.removeItem('topology_viewportStats')
      }
    },
    setAnalysisResults(results) {
      this.analysisResults = results
      if (results) {
        try {
          localStorage.setItem('topology_analysisResults', JSON.stringify(results))
        } catch (e) {
          console.warn('analysisResults 写入 localStorage 失败:', e.message)
        }
      } else {
        localStorage.removeItem('topology_analysisResults')
      }
    },
    setBenchmarkResults(results) {
      this.benchmarkResults = results
      if (results) {
        try {
          localStorage.setItem('topology_benchmarkResults', JSON.stringify(results))
        } catch (e) {
          console.warn('benchmarkResults 写入 localStorage 失败:', e.message)
        }
      } else {
        localStorage.removeItem('topology_benchmarkResults')
      }
    },
    // 清空所有状态（例如删除数据集后）
    clear() {
      this.currentDatasetId = null
      this.selectedDatasetId = null
      this.currentDatasetInfo = null
      this.summary = null
      this.viewportStats = null
      this.analysisResults = null
      this.benchmarkResults = null
      localStorage.removeItem('topology_currentDatasetId')
      localStorage.removeItem('topology_selectedDatasetId')
      localStorage.removeItem('topology_currentDatasetInfo')
      localStorage.removeItem('topology_summary')
      localStorage.removeItem('topology_viewportStats')
      localStorage.removeItem('topology_analysisResults')
      localStorage.removeItem('topology_benchmarkResults')
      // 保留datasets缓存，因为它与具体数据集无关
    },
    // 清空datasets缓存（当新增或删除数据集时）
    clearDatasetsCache() {
      this.datasets = []
      localStorage.removeItem('topology_datasets')
    }
  }
})