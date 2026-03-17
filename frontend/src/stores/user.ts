import { ref, computed } from 'vue'
import { defineStore } from 'pinia'
import type { Hospital } from '../constants/hospitals'

/**
 * 用户角色类型
 */
export type UserRole = 'cross_platform_admin' | 'hospital_admin' | 'hospital_user'

/**
 * 用户接口
 */
export interface User {
  id: string
  username: string
  role: UserRole
  hospitalId?: string
  hospitalName?: string
}

/**
 * 用户权限级别
 */
export type PermissionLevel = 'public' | 'internal' | 'confidential'

/**
 * 带权限级别的检索结果扩展
 */
export interface PermissionAwareResult {
  hospitalId: string
  isOwnHospital: boolean
  isPublic: boolean
  sensitivity: PermissionLevel
  isAccessible: boolean    // 当前用户是否可访问
  accessReason: string     // 不可访问时的原因说明
}

export const useUserStore = defineStore('user', () => {
  // 当前登录用户
  const currentUser = ref<User | null>(null)

  // 是否已登录
  const isLoggedIn = computed(() => currentUser.value !== null)

  // 用户角色
  const userRole = computed<UserRole>(() => currentUser.value?.role || 'hospital_user')

  // 是否为跨平台授权管理员
  const isCrossPlatformAdmin = computed(() => userRole.value === 'cross_platform_admin')

  // 是否为医院管理员
  const isHospitalAdmin = computed(() => userRole.value === 'hospital_admin')

  // 是否为普通医院用户
  const isHospitalUser = computed(() => userRole.value === 'hospital_user')

  // 当前用户所属医院（仅医院管理员和医院用户有）
  const userHospitalId = computed(() => currentUser.value?.hospitalId)
  const userHospitalName = computed(() => currentUser.value?.hospitalName || '')

  // 是否绑定医院（跨平台授权管理员返回 false）
  const hasHospital = computed(() =>
    isHospitalAdmin.value || isHospitalUser.value
  )

  /**
   * 登录
   */
  function login(user: User) {
    currentUser.value = user
    // 保存到 localStorage
    localStorage.setItem('isLoggedIn', 'true')  // 关键：设置登录状态
    localStorage.setItem('currentUser', JSON.stringify(user))
    if (user.hospitalId) {
      localStorage.setItem('currentHospitalId', user.hospitalId)
    }
    if (user.hospitalName) {
      localStorage.setItem('hospitalName', user.hospitalName)
    }
    localStorage.setItem('userRole', user.role)
  }

  /**
   * 登出
   */
  function logout() {
    currentUser.value = null
    localStorage.removeItem('currentUser')
    localStorage.removeItem('currentHospitalId')
    localStorage.removeItem('hospitalName')
    localStorage.removeItem('userRole')
    localStorage.removeItem('isLoggedIn')
  }

  /**
   * 从 localStorage 恢复用户信息
   */
  function restoreUser() {
    const userStr = localStorage.getItem('currentUser')
    if (userStr) {
      try {
        currentUser.value = JSON.parse(userStr)
      } catch {
        currentUser.value = null
      }
    }
  }

  /**
   * 刷新用户信息（重新从 localStorage 读取）
   */
  function refreshUserInfo() {
    restoreUser()
  }

  /**
   * 检查是否可以访问某个医院的数据
   * @param targetHospitalId 目标医院ID
   * @param isPublic 数据是否为公开
   * @param permissions 授权矩阵（从 Settings.vue 读取）
   */
  function canAccessHospital(
    targetHospitalId: string,
    isPublic: boolean,
    permissions?: Record<string, Record<string, boolean>>
  ): { accessible: boolean; reason: string } {
    // 跨平台授权管理员：只能看公开数据
    if (isCrossPlatformAdmin.value) {
      if (isPublic) {
        return { accessible: true, reason: '公开数据' }
      }
      return { accessible: false, reason: '跨平台授权管理员无权查看非公开数据' }
    }

    // 医院管理员和医院用户
    if (!hasHospital.value) {
      return { accessible: false, reason: '用户未绑定医院' }
    }

    const currentId = userHospitalId.value
    if (!currentId) {
      return { accessible: false, reason: '未找到当前医院信息' }
    }

    // 本院数据：完全可访问
    if (targetHospitalId === currentId) {
      return { accessible: true, reason: '本院数据' }
    }

    // 公开数据：所有医院用户可访问
    if (isPublic) {
      return { accessible: true, reason: '公开数据' }
    }

    // 他院数据：检查授权矩阵
    if (permissions && permissions[currentId]?.[targetHospitalId]) {
      return { accessible: true, reason: '已授权医院' }
    }

    return { accessible: false, reason: '未授权医院' }
  }

  /**
   * 获取角色显示名称
   */
  function getRoleDisplayName(role: UserRole): string {
    const roleNames: Record<UserRole, string> = {
      cross_platform_admin: '跨平台授权管理员',
      hospital_admin: '医院管理员',
      hospital_user: '医院用户'
    }
    return roleNames[role] || '未知角色'
  }

  // 初始化时尝试恢复用户信息
  restoreUser()

  return {
    // 状态
    currentUser,
    isLoggedIn,

    // 计算属性
    userRole,
    isCrossPlatformAdmin,
    isHospitalAdmin,
    isHospitalUser,
    userHospitalId,
    userHospitalName,
    hasHospital,

    // 方法
    login,
    logout,
    restoreUser,
    refreshUserInfo,
    canAccessHospital,
    getRoleDisplayName
  }
})
