<template>
  <header class="header">
    <div class="header-content">
      <div class="header-left">
        <h1 class="system-title">GeoGrid Intelligence</h1>
      </div>

      <div class="header-right">
        <template v-if="!isLoggedIn">
          <nav class="auth-nav">
            <router-link to="/login" class="nav-link">登录</router-link>
            <router-link to="/register" class="nav-link">注册</router-link>
          </nav>
        </template>
        <template v-else>
          <div class="user-section">
            <span class="user-info">欢迎用户</span>
            <button class="logout-button" @click="handleLogout">退出</button>
          </div>
        </template>
      </div>
    </div>
  </header>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'

const userStore = useUserStore()
const router = useRouter()

const isLoggedIn = computed(() => !!userStore.token)

function handleLogout() {
  userStore.logout()
  router.push('/')
}
</script>

<style scoped>
.header {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  height: 56px;
  background-color: #000000;
  z-index: 1000;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
}

.header-content {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  height: 100%;
  padding: 0 24px;
  max-width: 1200px;
  margin: 0 auto;
}

/* 左侧品牌区域 */
.header-left {
  display: flex;
  align-items: center;
}

.system-title {
  font-size: 18px;
  font-weight: 600;
  color: #ffffff;
  margin: 0;
  letter-spacing: -0.02em;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
}

/* 右侧导航区域 */
.header-right {
  display: flex;
  align-items: center;
  margin-left: auto;
}

.auth-nav {
  display: flex;
  align-items: center;
  gap: 16px;
}

.nav-link {
  font-size: 15px;
  color: #ffffff;
  font-weight: 400;
  text-decoration: none;
  padding: 8px 16px;
  border-radius: 6px;
  transition: background-color 0.2s ease, color 0.2s ease;
}

.nav-link:hover {
  background-color: rgba(255, 255, 255, 0.1);
}

/* 用户区域 */
.user-section {
  display: flex;
  align-items: center;
  gap: 24px;
}

.user-info {
  font-size: 13px;
  color: #ffffff;
  font-weight: 500;
}

.logout-button {
  padding: 8px 20px;
  border-radius: 6px;
  cursor: pointer;
  border: 1px solid rgba(255, 255, 255, 0.3);
  background-color: transparent;
  font-size: 13px;
  transition: all 0.2s ease;
  color: #ffffff;
  font-weight: 500;
}

.logout-button:hover {
  background-color: rgba(255, 255, 255, 0.1);
  border-color: rgba(255, 255, 255, 0.5);
}

/* 响应式设计 */
@media (max-width: 768px) {
  .header-content {
    padding: 16px;
  }

  .system-title {
    font-size: 15px;
  }

  .auth-nav {
    gap: 12px;
  }

  .nav-link {
    font-size: 14px;
  }
}

@media (max-width: 640px) {
  .header {
    height: 56px;
  }

  .system-title {
    font-size: 14px;
  }

  .auth-nav {
    gap: 8px;
  }

  .nav-link {
    font-size: 13px;
  }

  .user-info {
    font-size: 12px;
  }

  .logout-button {
    font-size: 12px;
  }
}
</style>