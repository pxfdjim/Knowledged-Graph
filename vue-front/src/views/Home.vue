<template>
  <div class="home">
    <Header />

    <main class="main-content">
      <div class="container">
        <!-- 标题区域 -->
        <div class="hero-section">
          <h1 class="hero-title">欢迎使用智能电网系统</h1>
          <p class="hero-subtitle">专业电力地理信息系统，为您提供全面的电网分析与可视化解决方案</p>
        </div>

        <!-- 三个功能卡片 -->
        <div class="card-section">
          <div class="feature-card">
            <h2 class="card-title">电力设备可视化</h2>
            <p class="card-description">实时展示电网拓扑结构，支持多尺度设备查看与交互操作，提供直观的电力网络可视化界面。<br><span class="english-translation">Real-time grid topology visualization with multi-scale device viewing and interactive operations, providing an intuitive power network visualization interface.</span></p>
          </div>

          <div class="feature-card">
            <h2 class="card-title">网络拓扑分析</h2>
            <p class="card-description">深度分析网络连通性和稳定性，识别脆弱环节，提供网络拓扑结构的详细分析报告。<br><span class="english-translation">In-depth analysis of network connectivity and stability, identifying vulnerable points, providing detailed topological analysis reports.</span></p>
          </div>

          <div class="feature-card">
            <h2 class="card-title">关键节点智能识别</h2>
            <p class="card-description">基于STFRank算法精准识别电网关键节点，评估节点重要性，优化网络资源配置。<br><span class="english-translation">Accurate identification of critical grid nodes using STFRank algorithm, evaluating node importance, optimizing network resource allocation.</span></p>
          </div>
        </div>

        <!-- 进入系统按钮 -->
        <div class="button-container">
          <button class="button" @click="handleEnterSystem">
            Let's get started<span class="button-span"> →</span>
          </button>
        </div>
      </div>
    </main>
  </div>
</template>

<script setup>
import { useRouter } from 'vue-router'
import Header from '@/components/Header.vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()

const handleEnterSystem = () => {
  if (userStore.token) {
    // 已登录，跳转到系统页面（GIS地图）
    router.push('/layout/gis')
  } else {
    // 未登录，跳转到登录页
    router.push('/login')
  }
}
</script>

<style scoped>
.home {
  min-height: 100vh;
  background: linear-gradient(rgba(255, 255, 255, 0.1), rgba(255, 255, 255, 0.1)), url('/back.png');
  background-size: cover;
  background-position: center;
  background-attachment: fixed;
  padding-top: 56px; /* Header高度 */
}

.container {
  max-width: 1200px;
  margin: 0 auto;
  padding: 0 24px;
}

.hero-section {
  text-align: center;
  margin-top: 40px;
  margin-bottom: 64px;
}

.hero-title {
  font-size: 56px;
  font-weight: 700;
  color: #ffffff;
  margin: 0 0 24px 0;
  line-height: 1.1;
  letter-spacing: -0.02em;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
  text-shadow: 0 4px 8px rgba(0, 0, 0, 0.4), 0 0 20px rgba(0, 0, 0, 0.2);
}

.hero-subtitle {
  font-size: 20px;
  color: rgba(255, 255, 255, 0.95);
  line-height: 1.6;
  max-width: 800px;
  margin: 0 auto;
  font-weight: 400;
  letter-spacing: 0.01em;
  text-shadow: 0 2px 4px rgba(0, 0, 0, 0.4), 0 0 10px rgba(0, 0, 0, 0.2);
}

.main-content {
  min-height: calc(100vh - 56px);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
}

.card-section {
  display: flex;
  flex-direction: row;
  gap: 24px;
  width: 100%;
}

.feature-card {
  background: rgba(240, 240, 240, 0.8);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  border: 1px solid rgba(0, 0, 0, 0.1);
  padding: 48px 32px;
  min-height: 300px;
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: flex-start;
  transition: all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275);
  border-radius: 20px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.2);
  transform: translateY(20px);
  opacity: 0;
  animation: cardEnter 0.6s cubic-bezier(0.175, 0.885, 0.32, 1.275) forwards;
}

.feature-card:nth-child(1) {
  animation-delay: 0.1s;
}
.feature-card:nth-child(2) {
  animation-delay: 0.2s;
}
.feature-card:nth-child(3) {
  animation-delay: 0.3s;
}

.feature-card:hover {
  transform: translateY(-8px) scale(1.02);
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
  background: rgba(220, 220, 220, 0.9);
  border-color: rgba(0, 0, 0, 0.2);
}

@keyframes cardEnter {
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.card-title {
  font-size: 28px;
  font-weight: 700;
  color: #000000;
  margin: 0 0 24px 0;
  min-height: 2.4em;
  line-height: 1.2;
  letter-spacing: -0.01em;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
}

.card-description {
  font-size: 16px;
  color: rgba(0, 0, 0, 0.8);
  line-height: 1.7;
  margin: 0;
  max-width: 800px;
  font-weight: 400;
}

.english-translation {
  font-size: 14px;
  color: rgba(0, 0, 0, 0.6);
  line-height: 1.6;
  margin-top: 10px;
  font-style: italic;
  font-weight: 400;
  display: block;
}

/* 响应式设计 */
@media (max-width: 1024px) {
  .hero-title {
    font-size: 40px;
    text-shadow: 0 4px 8px rgba(0, 0, 0, 0.4), 0 0 20px rgba(0, 0, 0, 0.2);
  }

  .hero-subtitle {
    font-size: 18px;
    text-shadow: 0 2px 4px rgba(0, 0, 0, 0.4), 0 0 10px rgba(0, 0, 0, 0.2);
  }

  .card-title {
    font-size: 28px;
  }

  .card-description {
    font-size: 16px;
  }

  .english-translation {
    font-size: 13px;
  }
}

@media (max-width: 768px) {
  .home {
    padding-top: 56px;
  }

  .container {
    padding: 0 16px;
  }

  .hero-section {
    margin-top: 30px;
    margin-bottom: 48px;
  }

  .hero-title {
    font-size: 36px;
    text-shadow: 0 4px 8px rgba(0, 0, 0, 0.4), 0 0 20px rgba(0, 0, 0, 0.2);
  }

  .hero-subtitle {
    font-size: 17px;
    max-width: 90%;
    text-shadow: 0 2px 4px rgba(0, 0, 0, 0.4), 0 0 10px rgba(0, 0, 0, 0.2);
  }

  .main-content {
    min-height: calc(100vh - 56px);
  }

  .card-section {
    flex-direction: column;
    gap: 16px;
  }

  .feature-card {
    padding: 32px 24px;
    min-height: auto;
  }

  .card-title {
    font-size: 24px;
    min-height: 2.4em;
  }

  .card-description {
    font-size: 15px;
  }

  .english-translation {
    font-size: 12px;
    margin-top: 8px;
  }
}

@media (max-width: 640px) {
  .hero-section {
    margin-top: 24px;
    margin-bottom: 40px;
  }

  .hero-title {
    font-size: 32px;
    text-shadow: 0 4px 8px rgba(0, 0, 0, 0.4), 0 0 20px rgba(0, 0, 0, 0.2);
  }

  .hero-subtitle {
    font-size: 16px;
    max-width: 95%;
    text-shadow: 0 2px 4px rgba(0, 0, 0, 0.4), 0 0 10px rgba(0, 0, 0, 0.2);
  }

  .card-title {
    font-size: 20px;
    min-height: 2.4em;
  }

  .card-description {
    font-size: 14px;
  }

  .english-translation {
    font-size: 11px;
    margin-top: 6px;
  }

  .card-section {
    gap: 12px;
  }

  .feature-card {
    padding: 24px 20px;
  }
}

/* 进入系统按钮样式 - From Uiverse.io by chase2k25 */
.button-container {
  text-align: center;
  margin-top: 40px;
  margin-bottom: 40px;
  perspective: 1000px;
}

.button {
  width: 220px;
  height: 65px;
  border-radius: 32px; /* Creates the capsule shape */
  background: linear-gradient(
    to bottom,
    #2d2d2d,
    #1a1a1a
  ); /* Dark gradient background */
  box-shadow:
    inset 0 1px 2px rgba(255, 255, 255, 0.2),
    /* Top highlight */ inset 0 -1px 2px rgba(0, 0, 0, 0.4),
    /* Bottom shadow */ 0 4px 8px rgba(0, 0, 0, 0.3),
    /* Drop shadow */ 0 0 20px rgba(255, 255, 255, 0.1); /* Subtle white glow */
  transform: rotateX(15deg) translateZ(0); /* Initial 3D tilt */
  transition: all 0.3s cubic-bezier(0.68, -0.55, 0.27, 1.55); /* Springy transition */
  position: relative;
  cursor: pointer;
  animation: pulse 2s infinite ease-in-out; /* Pulsing glow animation */
  overflow: hidden;
  border: none;
  outline: none;
  font-size: 18px;
  font-weight: 600;
  color: #ffffff;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
  letter-spacing: 0.01em;
  line-height: 65px; /* Vertical centering */
  text-align: center; /* Horizontal centering */
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.8); /* Text depth */
}

/* Moving shine effect for glass-like reflection */
.button::before {
  content: "";
  position: absolute;
  top: 0;
  left: -50px;
  width: 50px;
  height: 100%;
  background: linear-gradient(
    to right,
    transparent,
    rgba(255, 255, 255, 0.1),
    rgba(255, 255, 255, 0.2),
    rgba(255, 255, 255, 0.1),
    transparent
  ); /* Shine gradient */
  transform: skewX(-25deg); /* Tilted shine */
  animation: shine 3s infinite linear; /* Continuous shine movement */
  pointer-events: none;
  z-index: 1;
}

/* Ground shadow to enhance 3D effect */
.button::after {
  content: "";
  position: absolute;
  bottom: -10px;
  left: 10%;
  width: 80%;
  height: 10px;
  background: radial-gradient(
    ellipse at center,
    rgba(0, 0, 0, 0.3) 0%,
    transparent 70%
  ); /* Soft shadow */
  z-index: -1;
}

/* Hover state: Straighten, lift, and enhance glow */
.button:hover {
  transform: rotateX(0deg) translateZ(15px) scale(1.05); /* Lift and scale */
  box-shadow:
    inset 0 1px 2px rgba(255, 255, 255, 0.2),
    inset 0 -1px 2px rgba(0, 0, 0, 0.4),
    0 8px 16px rgba(0, 0, 0, 0.4),
    /* Stronger shadow */ 0 0 40px rgba(255, 255, 255, 0.15); /* Brighter glow */
}

/* Active state: Depress and dim glow */
.button:active {
  transform: rotateX(0deg) translateZ(-5px) scale(0.95); /* Push down */
  box-shadow:
    inset 0 1px 2px rgba(255, 255, 255, 0.1),
    inset 0 -1px 2px rgba(0, 0, 0, 0.4),
    0 2px 4px rgba(0, 0, 0, 0.3),
    /* Reduced shadow */ 0 0 10px rgba(255, 255, 255, 0.05); /* Dimmed glow */
}

.button-span {
  color: rgba(255, 255, 255, 0.9);
  margin-left: 4px;
}

/* Pulsing animation for idle state */
@keyframes pulse {
  0%,
  100% {
    box-shadow:
      inset 0 1px 2px rgba(255, 255, 255, 0.2),
      inset 0 -1px 2px rgba(0, 0, 0, 0.4),
      0 4px 8px rgba(0, 0, 0, 0.3),
      0 0 20px rgba(255, 255, 255, 0.1);
  }
  50% {
    box-shadow:
      inset 0 1px 2px rgba(255, 255, 255, 0.2),
      inset 0 -1px 2px rgba(0, 0, 0, 0.4),
      0 4px 8px rgba(0, 0, 0, 0.3),
      0 0 30px rgba(255, 255, 255, 0.15); /* Peak glow */
  }
}

/* Shine animation for dynamic glass effect */
@keyframes shine {
  0% {
    left: -50px; /* Start off-screen */
  }
  100% {
    left: 270px; /* Move past button width (220px + buffer) */
  }
}

/* 响应式调整 */
@media (max-width: 768px) {
  .button-container {
    margin-top: 30px;
    margin-bottom: 30px;
  }

  .button {
    width: 200px;
    height: 60px;
    font-size: 16px;
    line-height: 60px;
  }

  @keyframes shine {
    0% {
      left: -50px;
    }
    100% {
      left: 250px; /* Move past button width (200px + buffer) */
    }
  }
}

@media (max-width: 640px) {
  .button-container {
    margin-top: 20px;
    margin-bottom: 20px;
  }

  .button {
    width: 180px;
    height: 55px;
    font-size: 15px;
    line-height: 55px;
  }

  @keyframes shine {
    0% {
      left: -50px;
    }
    100% {
      left: 230px; /* Move past button width (180px + buffer) */
    }
  }
}
</style>