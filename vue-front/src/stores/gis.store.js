import { defineStore } from 'pinia'

export const useGisStore = defineStore('gis', {
  state: () => ({
    // 当前加载的数据集ID
    currentDatasetId: localStorage.getItem('gis_currentDatasetId') || null,
    // 下拉选中的数据集ID
    selectedDatasetId: localStorage.getItem('gis_selectedDatasetId') || null,
    // 数据集列表缓存
    datasets: JSON.parse(localStorage.getItem('gis_datasets') || '[]'),
    // 当前数据集信息缓存
    currentDatasetInfo: JSON.parse(localStorage.getItem('gis_currentDatasetInfo') || 'null'),
    // 图层可见性映射 { layerName: boolean }
    layerVisibility: JSON.parse(localStorage.getItem('gis_layerVisibility') || '{}')
  }),
  actions: {
    setCurrentDatasetId(id) {
      this.currentDatasetId = id
      if (id) {
        localStorage.setItem('gis_currentDatasetId', id)
      } else {
        localStorage.removeItem('gis_currentDatasetId')
      }
    },
    setSelectedDatasetId(id) {
      this.selectedDatasetId = id
      if (id) {
        localStorage.setItem('gis_selectedDatasetId', id)
      } else {
        localStorage.removeItem('gis_selectedDatasetId')
      }
    },
    setDatasets(datasets) {
      this.datasets = datasets
      localStorage.setItem('gis_datasets', JSON.stringify(datasets))
    },
    setCurrentDatasetInfo(info) {
      this.currentDatasetInfo = info
      localStorage.setItem('gis_currentDatasetInfo', JSON.stringify(info))
    },
    setLayerVisibility(visibility) {
      this.layerVisibility = visibility
      localStorage.setItem('gis_layerVisibility', JSON.stringify(visibility))
    },
    updateLayerVisibility(layerName, visible) {
      this.layerVisibility = { ...this.layerVisibility, [layerName]: visible }
      localStorage.setItem('gis_layerVisibility', JSON.stringify(this.layerVisibility))
    },
    // 清空所有状态（例如删除数据集后）
    clear() {
      this.currentDatasetId = null
      this.selectedDatasetId = null
      this.currentDatasetInfo = null
      this.layerVisibility = {}
      localStorage.removeItem('gis_currentDatasetId')
      localStorage.removeItem('gis_selectedDatasetId')
      localStorage.removeItem('gis_currentDatasetInfo')
      localStorage.removeItem('gis_layerVisibility')
      // 保留datasets缓存，因为它与具体数据集无关
    },
    // 清空datasets缓存（当新增或删除数据集时）
    clearDatasetsCache() {
      this.datasets = []
      localStorage.removeItem('gis_datasets')
    }
  }
})