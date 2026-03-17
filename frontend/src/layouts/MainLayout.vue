<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessageBox, ElMessage } from 'element-plus'

const router = useRouter()

// 获取当前用户角色
const userRole = computed(() => localStorage.getItem('userRole') || 'user')

// 当前选中的菜单项
const activeMenu = ref('/data')

// 根据角色动态生成菜单
const menuItems = computed(() => {
  // 所有用户都能看到的菜单
  const commonMenus = [
    {
      key: '/retrieval',
      label: '跨模态检索',
      icon: 'Search'
    },
    {
      key: '/training',
      label: '训练历史',
      icon: 'DataLine'
    }
  ]

  // 医院用户特有的菜单
  const userMenus = [
    {
      key: '/data',
      label: '数据管理',
      icon: 'Folder'
    },
    ...commonMenus
  ]

  // 管理员特有的菜单
  const adminMenus = [
    {
      key: '/settings',
      label: '医院授权配置',
      icon: 'Setting'
    },
    ...commonMenus
  ]

  return userRole.value === 'admin' ? adminMenus : userMenus
})

// 获取当前用户信息
const hospitalName = computed(() => localStorage.getItem('hospitalName') || '未知医院')
const username = computed(() => localStorage.getItem('username') || '未知用户')
const roleLabel = computed(() => userRole.value === 'admin' ? '管理员' : '医院用户')

// 处理菜单点击
const handleMenuSelect = (key: string) => {
  activeMenu.value = key
  router.push(key)
}

// 退出登录
const handleLogout = () => {
  ElMessageBox.confirm('确定要退出登录吗？', '提示', {
    confirmButtonText: '确定',
    cancelButtonText: '取消',
    type: 'warning'
  })
    .then(() => {
      // 清除登录信息
      localStorage.removeItem('isLoggedIn')
      localStorage.removeItem('hospitalName')
      localStorage.removeItem('username')

      ElMessage.success('已退出登录')

      // 跳转到登录页
      router.push('/login')
    })
    .catch(() => {
      // 用户取消
    })
}
</script>

<template>
  <el-container class="main-layout">
    <!-- 侧边栏 -->
    <el-aside width="200px" class="sidebar">
      <div class="logo">
        <h2>🏥 PT-FUCH-P</h2>
      </div>

      <el-menu
        :default-active="activeMenu"
        class="menu"
        @select="handleMenuSelect"
      >
        <el-menu-item
          v-for="item in menuItems"
          :key="item.key"
          :index="item.key"
        >
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
        </el-menu-item>
      </el-menu>
    </el-aside>

    <!-- 主内容区 -->
    <el-container>
      <!-- 顶部导航栏 -->
      <el-header class="header">
        <div class="header-left">
          <h3>联邦医学图文检索系统</h3>
        </div>
        <div class="header-right">
          <el-tag>{{ hospitalName }}</el-tag>
          <el-tag :type="userRole === 'admin' ? 'danger' : 'primary'">{{ roleLabel }}</el-tag>
          <el-avatar :size="32" class="user-avatar">{{ username.charAt(0) }}</el-avatar>
          <span class="username">{{ username }}</span>
          <el-button type="danger" text @click="handleLogout">退出</el-button>
        </div>
      </el-header>

      <!-- 内容区域 -->
      <el-main class="main-content">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<style scoped>
.main-layout {
  width: 100%;
  height: 100vh;
}

.sidebar {
  background-color: #304156;
  color: #fff;
}

.logo {
  padding: 20px;
  text-align: center;
  border-bottom: 1px solid #434a50;
}

.logo h2 {
  margin: 0;
  font-size: 18px;
  color: #fff;
}

.menu {
  border-right: none;
  background-color: #304156;
}

.menu :deep(.el-menu-item) {
  color: #bfcbd9;
}

.menu :deep(.el-menu-item.is-active) {
  background-color: #409eff !important;
  color: #fff !important;
}

.header {
  background-color: #fff;
  border-bottom: 1px solid #e6e6e6;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 20px;
}

.header-left h3 {
  margin: 0;
  color: #303133;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.username {
  color: #606266;
}

.main-content {
  background-color: #f0f2f5;
  padding: 20px;
}
</style>
