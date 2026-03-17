<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import MainLayout from './layouts/MainLayout.vue'

const route = useRoute()

// 检查是否已登录
const isLoggedIn = computed(() => localStorage.getItem('isLoggedIn') === 'true')

// 判断是否是登录页面
const isLoginPage = computed(() => route.path === '/login')

// 判断当前页面是否需要认证
const requiresAuth = computed(() => route.meta.requiresAuth !== false)

// 如果未登录且访问需要认证的页面，不渲染内容（避免闪烁）
const shouldRender = computed(() => {
  if (isLoginPage.value) return true
  return isLoggedIn.value
})
</script>

<template>
  <!-- 未登录且访问需要认证的页面时，不渲染任何内容 -->
  <div v-if="shouldRender || isLoginPage">
    <!-- 登录页面直接显示 -->
    <router-view v-if="isLoginPage" />

    <!-- 其他页面使用主布局 -->
    <MainLayout v-else>
      <router-view />
    </MainLayout>
  </div>

  <!-- 未登录访问受保护页面时显示空白（等待路由跳转） -->
  <div v-else class="auth-loading"></div>
</template>

<style>
/* 全局样式重置 */
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

html,
body {
  width: 100%;
  height: 100%;
  overflow: hidden;
}

#app {
  width: 100%;
  height: 100%;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial,
    sans-serif;
}

.auth-loading {
  width: 100%;
  height: 100%;
  background: #f5f5f5;
}
</style>
