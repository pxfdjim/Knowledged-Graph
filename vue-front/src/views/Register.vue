<template>
  <div class="register-page">
    <Header />

    <main class="main-content">
      <div class="container">
        <div class="register-card">
          <router-link to="/" class="back-home-btn">
            ← 返回首页
          </router-link>
          <h1 class="register-title">注册账号</h1>
          <p class="register-subtitle">创建账号以使用智能电网系统的完整分析功能。</p>

          <form class="register-form" @submit.prevent="handleRegister">
            <div class="form-group">
              <label for="username" class="form-label">用户名</label>
              <input
                id="username"
                v-model="username"
                type="text"
                placeholder="请输入用户名"
                class="form-input"
                required
              />
            </div>

            <div class="form-group">
              <label for="password" class="form-label">密码</label>
              <input
                id="password"
                v-model="password"
                type="password"
                placeholder="请输入密码"
                class="form-input"
                required
              />
            </div>

            <button type="submit" class="submit-btn">立即注册</button>

            <div v-if="errorMessage" class="error-message">
              {{ errorMessage }}
            </div>
          </form>

          <div class="footer">
            <p class="footer-text">
              已有账号？
              <router-link to="/login" class="footer-link">立即登录</router-link>
            </p>
          </div>
        </div>
      </div>
    </main>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import Header from '@/components/Header.vue'

const router = useRouter()
const username = ref('')
const password = ref('')
const errorMessage = ref('')

function handleRegister() {
  if (!username.value || !password.value) {
    errorMessage.value = '请输入用户名和密码'
    return
  }

  errorMessage.value = ''
  // 这里应该调用注册API，现在模拟成功
  alert('注册成功！请登录')
  router.push('/login')
}
</script>

<style scoped>
.register-page {
  min-height: 100vh;
  background: linear-gradient(rgba(255, 255, 255, 0.1), rgba(255, 255, 255, 0.1)), url('/back.png');
  background-size: cover;
  background-position: center;
  background-attachment: fixed;
  padding-top: 56px;
}

.container {
  max-width: 1200px;
  margin: 0 auto;
  padding: 0 24px;
}

.main-content {
  min-height: calc(100vh - 56px);
  display: flex;
  align-items: center;
  justify-content: center;
}

.register-card {
  background: rgba(255, 255, 255, 0.15);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  border: 1px solid rgba(255, 255, 255, 0.25);
  border-radius: 20px;
  padding: 48px;
  width: 100%;
  max-width: 440px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.1);
  position: relative;
  transition: all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275);
}

.register-card:hover {
  background: rgba(255, 255, 255, 0.2);
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.15);
  transform: translateY(-2px);
}

.back-home-btn {
  position: absolute;
  top: 20px;
  left: 20px;
  color: #666666;
  text-decoration: none;
  font-size: 14px;
  display: flex;
  align-items: center;
  gap: 6px;
  transition: color 0.2s ease;
  z-index: 1;
}

.back-home-btn:hover {
  color: #000000;
}

.register-title {
  font-size: 32px;
  font-weight: 700;
  color: #000000;
  margin: 0 0 8px 0;
  text-align: center;
  letter-spacing: -0.01em;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
}

.register-subtitle {
  font-size: 16px;
  color: #666666;
  text-align: center;
  margin: 0 0 40px 0;
  font-weight: 400;
}

.register-form {
  margin-bottom: 32px;
}

.form-group {
  margin-bottom: 24px;
}

.form-label {
  display: block;
  font-size: 14px;
  color: #333333;
  margin-bottom: 8px;
  font-weight: 500;
}

.form-input {
  width: 100%;
  background: #ffffff;
  border: 1px solid rgba(0, 0, 0, 0.2);
  border-radius: 8px;
  padding: 12px 16px;
  font-size: 16px;
  color: #000000;
  transition: all 0.3s ease;
}

.form-input:focus {
  outline: none;
  border-color: rgba(0, 0, 0, 0.4);
  box-shadow: 0 0 0 3px rgba(0, 0, 0, 0.1);
  background: #ffffff;
}

/* 防止浏览器自动填充改变背景色 */
.form-input:-webkit-autofill,
.form-input:-webkit-autofill:hover,
.form-input:-webkit-autofill:focus,
.form-input:-webkit-autofill:active {
  -webkit-box-shadow: 0 0 0px 1000px #ffffff inset !important;
  -webkit-text-fill-color: #000000 !important;
  transition: background-color 5000s ease-in-out 0s;
}

.submit-btn {
  width: 100%;
  padding: 14px;
  font-size: 16px;
  font-weight: 600;
  cursor: pointer;
  position: relative;
  overflow: hidden;

  /* 按照新样式风格 */
  text-transform: uppercase;
  letter-spacing: 2.5px;
  color: #000;
  background-color: #fff;
  border: none;
  border-radius: 45px;
  box-shadow: 0px 8px 15px rgba(0, 0, 0, 0.1);
  transition: all 0.3s ease 0s;
  outline: none;
}

.submit-btn:hover {
  background-color: #23c483;
  box-shadow: 0px 15px 20px rgba(46, 229, 157, 0.4);
  color: #fff;
  transform: translateY(-7px);
}

.submit-btn:active {
  transform: translateY(-1px);
}

.error-message {
  margin-top: 20px;
  padding: 12px 16px;
  background-color: rgba(239, 68, 68, 0.05);
  border: 1px solid rgba(239, 68, 68, 0.2);
  border-radius: 6px;
  color: #dc2626;
  font-size: 14px;
  text-align: center;
}

.footer {
  padding-top: 24px;
  border-top: 1px solid #e5e5e5;
  text-align: center;
}

.footer-text {
  font-size: 14px;
  color: #666666;
  margin: 0;
}

.footer-link {
  color: #000000;
  font-weight: 500;
  text-decoration: none;
  position: relative;
  padding-bottom: 2px;
}

.footer-link::after {
  content: '';
  position: absolute;
  bottom: 0;
  left: 0;
  width: 0;
  height: 1px;
  background-color: #000000;
  transition: width 0.3s ease;
}

.footer-link:hover::after {
  width: 100%;
}

/* 响应式设计 */
@media (max-width: 768px) {
  .register-page {
    padding-top: 56px;
  }

  .main-content {
    min-height: calc(100vh - 56px);
  }

  .register-card {
    padding: 32px 24px;
  }

  .back-home-btn {
    top: 16px;
    left: 16px;
  }

  .register-title {
    font-size: 28px;
  }

  .register-subtitle {
    font-size: 15px;
  }
}

@media (max-width: 640px) {
  .container {
    padding: 0 16px;
  }

  .register-card {
    padding: 24px 20px;
  }

  .back-home-btn {
    top: 12px;
    left: 12px;
    font-size: 13px;
  }

  .register-title {
    font-size: 24px;
  }

  .register-subtitle {
    font-size: 14px;
  }

  .form-input {
    padding: 10px 14px;
    font-size: 15px;
  }

  .submit-btn {
    padding: 12px;
    font-size: 15px;
  }
}
</style>