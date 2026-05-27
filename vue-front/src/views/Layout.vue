<template>
  <div class="layout">
    <!-- 左侧边栏 -->
    <div class="sidebar">
      <div class="sidebar-header">
        <h3 class="sidebar-title">电力网络分析系统</h3>
        <!-- 分隔线 -->
        <div class="sidebar-divider"></div>
      </div>
      
      <ul class="menu-list">
        <li
          class="menu-item"
          :class="{ active: route.path === '/layout/gis' }"
          @click="$router.push('/layout/gis')"
        >
          GIS 地图解析
        </li>
        <li
          class="menu-item"
          :class="{ active: route.path === '/layout/topology' }"
          @click="$router.push('/layout/topology')"
        >
          电力网络拓扑分析
        </li>
        <li
          class="menu-item"
          :class="{ active: route.path === '/layout/node' }"
          @click="$router.push('/layout/node')"
        >
          关键节点算法分析
        </li>
      </ul>

      <!-- 退出登录 -->
      <div class="logout-wrapper">
        <button class="logout-btn" @click="logout">退出登录</button>
      </div>
    </div>

    <!-- 右侧内容 -->
    <div class="main-content">
      <router-view />
    </div>
  </div>
</template>

<script setup>
import { useUserStore } from '@/stores/user'
import { useRouter, useRoute } from 'vue-router'
const userStore = useUserStore()
const router = useRouter()
const route = useRoute()

function logout() {
  userStore.logout()
  router.push('/login')
}
</script>

<style scoped>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

.layout {
  display: flex;
  width: 100vw;
  height: 100vh;
  overflow: hidden;
}

/* 侧边栏 */
.sidebar {
  width: 200px;
  background-color: #f7f8fa;
  display: flex;
  flex-direction: column;
  border-right: 1px solid #e5e6eb;
  padding: 20px 0;
}

/* 侧边栏头部（标题+分隔线） */
.sidebar-header {
  padding: 0 12px;
  margin-bottom: 16px;
}

/* 顶部标题 */
.sidebar-title {
  text-align: center;
  font-size: 16px;
  font-weight: 600;
  color: #1d2129;
  margin-bottom: 8px;
}

/* 分隔线样式 */
.sidebar-divider {
  height: 1px;
  background-color: #e5e6eb;
  width: 100%;
}

.menu-list {
  list-style: none;
  flex: 1;
  padding: 0 12px;
}

.menu-item {
  height: 40px;
  display: flex;
  align-items: center;
  padding: 0 12px;
  border-radius: 6px;
  font-size: 14px;
  color: #4e5969;
  cursor: pointer;
  transition: all 0.2s ease;
  margin-bottom: 4px;
}

/* 路由高亮状态 */
.menu-item.active {
  background-color: #e8f3ff;
  color: #1677ff;
  font-weight: 500;
}

.menu-item:hover {
  background-color: #e8f3ff;
  color: #1677ff;
}

/* 退出按钮 */
.logout-wrapper {
  margin-top: auto;
  padding: 12px;
}

.logout-btn {
  width: 100%;
  padding: 12px 24px;
  border-radius: 50px;
  cursor: pointer;
  border: 0;
  background-color: white;
  box-shadow: rgb(0 0 0 / 5%) 0 0 8px;
  letter-spacing: 1.5px;
  text-transform: uppercase;
  font-size: 14px;
  transition: all 0.5s ease;
  color: #4e5969;
  font-weight: 400;
}

.logout-btn:hover {
  letter-spacing: 3px;
  background-color: hsl(0, 80%, 48%);
  color: hsl(0, 0%, 100%);
  box-shadow: rgb(220, 24, 24) 0px 7px 29px 0px;
}

.logout-btn:active {
  letter-spacing: 3px;
  background-color: hsl(0, 80%, 48%);
  color: hsl(0, 0%, 100%);
  box-shadow: rgb(220, 24, 24) 0px 0px 0px 0px;
  transform: translateY(10px);
  transition: 100ms;
}

/* 主内容 */
.main-content {
  flex: 1;
  background: #fff;
  padding: 20px;
  overflow-y: auto;
}
</style>