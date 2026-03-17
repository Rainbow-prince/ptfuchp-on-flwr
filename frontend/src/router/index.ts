import { createRouter, createWebHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'

// 路由配置
const routes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'Home',
    redirect: () => {
      // 根据登录状态动态重定向
      const isLoggedIn = localStorage.getItem('isLoggedIn') === 'true'
      return isLoggedIn ? '/data' : '/login'
    }
  },
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/Login.vue'),
    meta: { title: '登录', requiresAuth: false }
  },
  {
    path: '/data',
    name: 'DataManagement',
    component: () => import('@/views/DataManagement.vue'),
    meta: { title: '数据管理', requiresAuth: true }
  },
  {
    path: '/retrieval',
    name: 'Retrieval',
    component: () => import('@/views/Retrieval.vue'),
    meta: { title: '跨模态检索', requiresAuth: true }
  },
  {
    path: '/training',
    name: 'TrainingHistory',
    component: () => import('@/views/TrainingHistory.vue'),
    meta: { title: '训练历史', requiresAuth: true }
  },
  {
    path: '/settings',
    name: 'Settings',
    component: () => import('@/views/Settings.vue'),
    meta: { title: '系统设置', requiresAuth: true }
  }
]

// 创建路由实例
const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes
})

// 路由守卫 - 检查登录状态
router.beforeEach((to, from, next) => {
  const isLoggedIn = localStorage.getItem('isLoggedIn') === 'true'

  // 如果页面需要登录但用户未登录，跳转到登录页
  if (to.meta.requiresAuth && !isLoggedIn) {
    next('/login')
  }
  // 如果已登录但访问登录页，跳转到首页
  else if (to.path === '/login' && isLoggedIn) {
    next('/data')
  }
  else {
    next()
  }
})

export default router
