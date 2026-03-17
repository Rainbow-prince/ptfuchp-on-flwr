<script setup lang="ts">
import { ref, reactive, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { HOSPITALS, getHospitalById, getHospitalsByRegion } from '../constants/hospitals'
import { useUserStore } from '../stores/user'
import type { UserRole } from '../stores/user'

const router = useRouter()
const userStore = useUserStore()

// 登录表单数据
const loginForm = reactive({
  hospitalId: '',
  username: '',
  password: '',
  role: 'hospital_user' as UserRole  // 默认为医院用户
})

// 按地区分组的医院列表
const groupedHospitals = computed(() => getHospitalsByRegion())

// 角色选项
const roleOptions = [
  { label: '医院用户', value: 'hospital_user', description: '普通医生用户，基于授权矩阵访问数据' },
  { label: '医院管理员', value: 'hospital_admin', description: '医院管理角色，完全访问本院数据' },
  { label: '跨平台授权管理员', value: 'cross_platform_admin', description: '负责管理医院间的授权关系，配置授权矩阵' }
]

// 监听角色变化
const handleRoleChange = (newRole: UserRole) => {
  // 跨平台授权管理员不需要选择医院
  if (newRole === 'cross_platform_admin') {
    loginForm.hospitalId = ''
  }
}

// 表单验证规则（动态生成，根据角色调整）
const rules = computed(() => ({
  hospitalId: loginForm.role !== 'cross_platform_admin'
    ? [{ required: true, message: '请选择医院', trigger: 'change' }]
    : [],
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }]
}))

const loginFormRef = ref()
const loading = ref(false)

// 处理登录
const handleLogin = async () => {
  // 验证表单
  const valid = await loginFormRef.value?.validate().catch(() => false)
  if (!valid) return

  loading.value = true

  try {
    // TODO: 这里替换为真实的 API 调用
    // 模拟登录请求
    await new Promise((resolve) => setTimeout(resolve, 1000))

    // 获取选中的医院信息（跨平台授权管理员没有医院）
    const hospital = loginForm.role !== 'cross_platform_admin'
      ? getHospitalById(loginForm.hospitalId)
      : null

    // 构建用户对象
    const user = {
      id: `user-${loginForm.username}`,
      username: loginForm.username,
      role: loginForm.role,
      ...(hospital ? {
        hospitalId: hospital.id,
        hospitalName: hospital.name
      } : {})
    }

    // 使用 userStore 登录
    userStore.login(user)

    const roleName = userStore.getRoleDisplayName(loginForm.role)
    const hospitalInfo = hospital ? ` - ${hospital.name}` : ''
    ElMessage.success(`登录成功！${roleName}${hospitalInfo}`)

    // 根据角色跳转到不同页面
    if (loginForm.role === 'cross_platform_admin') {
      await router.push('/settings')  // 跨平台授权管理员进入授权设置页
    } else if (loginForm.role === 'hospital_admin') {
      await router.push('/settings')  // 医院管理员进入设置页
    } else {
      await router.push('/data')      // 医院用户进入数据管理页
    }
  } catch (error) {
    ElMessage.error('登录失败，请检查用户名和密码')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-container">
    <div class="login-box">
      <!-- Logo 和标题 -->
      <div class="login-header">
        <div class="logo">🏥</div>
        <h1>PT-FUCH-P</h1>
        <p>联邦医学图文检索系统</p>
      </div>

      <!-- 登录表单 -->
      <el-form
        ref="loginFormRef"
        :model="loginForm"
        :rules="rules"
        label-position="top"
        size="large"
      >
        <el-form-item label="角色" prop="role">
          <el-radio-group v-model="loginForm.role" @change="handleRoleChange">
            <el-radio value="hospital_user">医院用户</el-radio>
            <el-radio value="hospital_admin">医院管理员</el-radio>
            <el-radio value="cross_platform_admin">跨平台授权管理员</el-radio>
          </el-radio-group>
          <div class="form-hint">
            {{ roleOptions.find(r => r.value === loginForm.role)?.description }}
          </div>
        </el-form-item>

        <el-form-item label="选择医院" prop="hospitalId">
          <el-select
            v-model="loginForm.hospitalId"
            placeholder="请选择医院"
            style="width: 100%"
            filterable
            :disabled="loginForm.role === 'cross_platform_admin'"
          >
            <el-option-group
              v-for="(hospitals, region) in groupedHospitals"
              :key="region"
              :label="region"
            >
              <el-option
                v-for="hospital in hospitals"
                :key="hospital.id"
                :label="hospital.name"
                :value="hospital.id"
              >
                <span>{{ hospital.name }}</span>
                <span style="color: #909399; font-size: 12px; margin-left: 8px">
                  {{ hospital.city }}
                </span>
              </el-option>
            </el-option-group>
          </el-select>
          <div v-if="loginForm.role === 'cross_platform_admin'" class="form-hint">
            跨平台授权管理员无需选择医院
          </div>
        </el-form-item>

        <el-form-item label="用户名" prop="username">
          <el-input
            v-model="loginForm.username"
            placeholder="请输入用户名"
            :prefix-icon="'User'"
          />
        </el-form-item>

        <el-form-item label="密码" prop="password">
          <el-input
            v-model="loginForm.password"
            type="password"
            placeholder="请输入密码"
            :prefix-icon="'Lock'"
            show-password
            @keyup.enter="handleLogin"
          />
        </el-form-item>

        <el-form-item>
          <el-button
            type="primary"
            style="width: 100%"
            :loading="loading"
            @click="handleLogin"
          >
            登录
          </el-button>
        </el-form-item>
      </el-form>

      <!-- 底部链接 -->
      <div class="login-footer">
        <el-link type="primary">注册申请</el-link>
        <el-link type="info">忘记密码？</el-link>
      </div>
    </div>
  </div>
</template>

<style scoped>
.login-container {
  display: flex;
  justify-content: center;
  align-items: center;
  width: 100%;
  height: 100vh;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
}

.login-box {
  width: 400px;
  padding: 40px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.1);
}

.login-header {
  text-align: center;
  margin-bottom: 30px;
}

.logo {
  font-size: 48px;
  margin-bottom: 10px;
}

.login-header h1 {
  margin: 0 0 10px 0;
  font-size: 24px;
  color: #303133;
}

.login-header p {
  margin: 0;
  font-size: 14px;
  color: #909399;
}

.login-footer {
  display: flex;
  justify-content: space-between;
  margin-top: 20px;
}

.form-hint {
  margin-top: 4px;
  font-size: 12px;
  color: #909399;
}
</style>
