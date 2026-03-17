<script setup lang="ts">
import { ref, reactive, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Select, Close, InfoFilled } from '@element-plus/icons-vue'
import { HOSPITALS, type Hospital } from '../constants/hospitals'

// 医院详情对话框
const detailDialogVisible = ref(false)
const selectedHospital = ref<typeof hospitals.value[0] | null>(null)

// 医院列表（使用统一的医院数据源）
const hospitals = ref<Hospital[]>(
  HOSPITALS.map(h => ({
    ...h,
    imageCount: h.imageCount || 0,
    textCount: h.textCount || 0,
    lastUpdate: '2026-03-03'  // 可以从数据库获取
  }))
)

// 搜索关键词
const searchKeyword = ref('')

// 过滤后的医院列表
const filteredHospitals = computed(() => {
  if (!searchKeyword.value.trim()) {
    return hospitals.value
  }
  const keyword = searchKeyword.value.toLowerCase()
  return hospitals.value.filter(h =>
    h.name.toLowerCase().includes(keyword) ||
    h.id.toLowerCase().includes(keyword)
  )
})

// 计算统计数据
const totalAuths = computed(() => {
  let count = 0
  hospitals.value.forEach(hospital => {
    hospitals.value.forEach(target => {
      if (hospital.id !== target.id && permissions[hospital.id][target.id]) {
        count++
      }
    })
  })
  return count
})

const averageAuths = computed(() => {
  return (totalAuths.value / hospitals.value.length).toFixed(1)
})

const mostOpenHospital = computed(() => {
  let maxAuths = 0
  let maxHospital = '无'

  hospitals.value.forEach(hospital => {
    let authCount = 0
    hospitals.value.forEach(target => {
      if (hospital.id !== target.id && permissions[hospital.id][target.id]) {
        authCount++
      }
    })

    if (authCount > maxAuths) {
      maxAuths = authCount
      maxHospital = hospital.value.name.split(' ')[0] + '...'
    }
  })

  return maxHospital
})

// 查看医院详情
const showHospitalDetail = (hospitalId: string) => {
  selectedHospital.value = hospitals.value.find(h => h.id === hospitalId) || null
  detailDialogVisible.value = true
}

// 获取某个医院的授权详情
const getHospitalDetail = (hospitalId: string) => {
  const canAccess: string[] = []
  const canBeAccessed: string[] = []

  hospitals.value.forEach(target => {
    if (hospitalId === target.id) return // 跳过自己

    // 该医院可以访问哪些医院
    if (permissions[hospitalId][target.id]) {
      canAccess.push(target.name)
    }

    // 该医院被哪些医院授权
    if (permissions[target.id][hospitalId]) {
      canBeAccessed.push(target.name)
    }
  })

  return { canAccess, canBeAccessed }
}

// 授权关系矩阵
// permissions[hospitalId][targetHospitalId] = true/false
const permissions = reactive<Record<string, Record<string, boolean>>>({})

// 初始化授权关系
const initPermissions = () => {
  hospitals.value.forEach(hospital => {
    permissions[hospital.id] = {}
    hospitals.value.forEach(target => {
      // 本医院默认授权给自己
      permissions[hospital.id][target.id] = hospital.id === target.id
    })
  })
}

// 初始化
initPermissions()

// 切换授权状态
const togglePermission = (hospitalId: string, targetId: string) => {
  // 不能修改对自己的授权（总是 true）
  if (hospitalId === targetId) return

  permissions[hospitalId][targetId] = !permissions[hospitalId][targetId]
}

// 获取单元格状态
const getCellStatus = (hospitalId: string, targetId: string) => {
  if (hospitalId === targetId) return 'self'
  return permissions[hospitalId][targetId] ? 'authorized' : 'unauthorized'
}

// 保存配置
const handleSave = () => {
  // TODO: 这里替换为真实的 API 调用
  console.log('保存的授权关系:', permissions)

  // 模拟保存
  localStorage.setItem('hospitalPermissions', JSON.stringify(permissions))

  ElMessage.success('授权配置已保存')
}

// 重置所有授权（除了自己对自己）
const handleReset = () => {
  ElMessageBox.confirm('确定要重置所有授权关系吗？这将清除所有跨医院授权。', '确认重置', {
    confirmButtonText: '确定',
    cancelButtonText: '取消',
    type: 'warning'
  })
    .then(() => {
      // 重置为只授权给自己
      hospitals.value.forEach(hospital => {
        hospitals.value.forEach(target => {
          permissions[hospital.id][target.id] = hospital.id === target.id
        })
      })

      ElMessage.success('已重置所有授权关系')
    })
    .catch(() => {
      // 用户取消
    })
}

// 批量授权
const handleBatchAuthorize = (authorize: boolean) => {
  const action = authorize ? '授权' : '取消授权'
  ElMessageBox.confirm(
    `确定要${action}所有跨医院访问权限吗？`,
    `批量${action}`,
    {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    }
  )
    .then(() => {
      // 批量操作
      hospitals.value.forEach(hospital => {
        hospitals.value.forEach(target => {
          if (hospital.id !== target.id) {
            permissions[hospital.id][target.id] = authorize
          }
        })
      })

      ElMessage.success(`已${action}所有跨医院访问权限`)
    })
    .catch(() => {
      // 用户取消
    })
}
</script>

<template>
  <div class="settings-page">
    <!-- 页面标题 -->
    <div class="page-header">
      <h2>医院授权配置</h2>
      <p class="description">配置医院间的数据访问权限。已授权的医院可以访问对方医院的数据。</p>
    </div>

    <!-- 说明卡片 -->
    <el-card class="info-card" shadow="never">
      <div class="info-content">
        <el-icon class="info-icon" color="#409eff"><InfoFilled /></el-icon>
        <div class="info-text">
          <p><strong>授权关系说明：</strong></p>
          <ul>
            <li>✅ 已授权：该医院可以访问对方医院的数据</li>
            <li>❌ 未授权：该医院无法访问对方医院的数据（检索时显示统一模板）</li>
            <li>本院：默认始终对自己有完全访问权限</li>
          </ul>
        </div>
      </div>
    </el-card>

    <!-- 医院查询 -->
    <el-card class="query-card" shadow="never">
      <template #header>
        <div class="card-header">
          <span>医院查询</span>
          <el-input
            v-model="searchKeyword"
            placeholder="搜索医院名称或ID"
            prefix-icon="Search"
            size="small"
            style="width: 250px"
            clearable
          />
        </div>
      </template>

      <!-- 医院列表表格 -->
      <el-table :data="filteredHospitals" style="width: 100%" stripe>
        <el-table-column prop="id" label="医院ID" width="120" />
        <el-table-column prop="name" label="医院名称" width="200" />
        <el-table-column prop="imageCount" label="图像数量" width="120" align="right">
          <template #default="{ row }">
            {{ row.imageCount.toLocaleString() }}
          </template>
        </el-table-column>
        <el-table-column prop="textCount" label="文本报告数" width="120" align="right">
          <template #default="{ row }">
            {{ row.textCount.toLocaleString() }}
          </template>
        </el-table-column>
        <el-table-column prop="lastUpdate" label="最后更新" width="120" />
        <el-table-column label="可访问医院数" width="120" align="center">
          <template #default="{ row }">
            {{ getHospitalDetail(row.id).canAccess.length }} / {{ hospitals.length - 1 }}
          </template>
        </el-table-column>
        <el-table-column label="被授权医院数" width="120" align="center">
          <template #default="{ row }">
            {{ getHospitalDetail(row.id).canBeAccessed.length }} / {{ hospitals.length - 1 }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="100" align="center">
          <template #default="{ row }">
            <el-button type="primary" text size="small" @click="showHospitalDetail(row.id)">
              查看详情
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <!-- 搜索结果统计 -->
      <div v-if="searchKeyword" class="search-summary">
        找到 <strong>{{ filteredHospitals.length }}</strong> 家医院
      </div>
    </el-card>

    <!-- 授权矩阵 -->
    <el-card class="matrix-card" shadow="never">
      <template #header>
        <div class="card-header">
          <span>授权关系矩阵</span>
          <div class="header-actions">
            <el-button size="small" @click="handleBatchAuthorize(true)">全部授权</el-button>
            <el-button size="small" @click="handleBatchAuthorize(false)">全部取消</el-button>
            <el-button size="small" type="warning" @click="handleReset">重置</el-button>
            <el-button size="small" type="primary" @click="handleSave">保存配置</el-button>
          </div>
        </div>
      </template>

      <!-- 矩阵表格 -->
      <div class="matrix-table">
        <table class="authorization-matrix">
          <thead>
            <tr>
              <th class="corner-cell"></th>
              <th v-for="target in hospitals" :key="target.id" class="header-cell">
                {{ target.name }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="hospital in hospitals" :key="hospital.id">
              <th class="row-header hospital-name" @click="showHospitalDetail(hospital.id)">
                {{ hospital.name }}
                <span class="view-hint">查看详情 →</span>
              </th>
              <td
                v-for="target in hospitals"
                :key="`${hospital.id}-${target.id}`"
                :class="getCellStatus(hospital.id, target.id)"
                @click="togglePermission(hospital.id, target.id)"
              >
                <span v-if="hospital.id === target.id">本院</span>
                <el-icon v-else-if="permissions[hospital.id][target.id]" color="#67c23a">
                  <Select />
                </el-icon>
                <el-icon v-else color="#f56c6c">
                  <Close />
                </el-icon>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </el-card>

    <!-- 当前授权统计 -->
    <el-card class="stats-card" shadow="never">
      <h3>当前授权统计</h3>
      <div class="stats-grid">
        <div class="stat-item">
          <div class="stat-label">总医院数</div>
          <div class="stat-value">{{ hospitals.length }}</div>
        </div>
        <div class="stat-item">
          <div class="stat-label">跨医院授权关系</div>
          <div class="stat-value">
            {{ totalAuths }}
          </div>
        </div>
        <div class="stat-item">
          <div class="stat-label">平均每家医院被授权</div>
          <div class="stat-value">
            {{ averageAuths }}
          </div>
        </div>
        <div class="stat-item">
          <div class="stat-label">最开放的医院</div>
          <div class="stat-value">
            {{ mostOpenHospital }}
          </div>
        </div>
      </div>
    </el-card>

    <!-- 医院详情对话框 -->
    <el-dialog
      v-model="detailDialogVisible"
      :title="`${selectedHospital?.name || ''} - 医院详情`"
      width="600px"
    >
      <div v-if="selectedHospital" class="hospital-detail">
        <!-- 数据统计 -->
        <div class="detail-section">
          <h4>
            <el-icon><InfoFilled /></el-icon>
            数据统计
          </h4>
          <el-descriptions :column="3" border>
            <el-descriptions-item label="图像数量">
              {{ selectedHospital.imageCount.toLocaleString() }}
            </el-descriptions-item>
            <el-descriptions-item label="文本报告数">
              {{ selectedHospital.textCount.toLocaleString() }}
            </el-descriptions-item>
            <el-descriptions-item label="最后更新">
              {{ selectedHospital.lastUpdate }}
            </el-descriptions-item>
          </el-descriptions>
        </div>

        <!-- 授权情况 -->
        <div class="detail-section">
          <h4>
            <el-icon><Select /></el-icon>
            {{ selectedHospital.name }} 可以访问以下医院
          </h4>
          <div class="detail-list">
            <el-tag
              v-for="hospital in getHospitalDetail(selectedHospital.id).canAccess"
              :key="hospital"
              type="success"
              style="margin: 4px"
            >
              {{ hospital }}
            </el-tag>
            <span v-if="getHospitalDetail(selectedHospital.id).canAccess.length === 0" class="empty-text">
              暂无授权
            </span>
          </div>
        </div>

        <div class="detail-section">
          <h4>
            <el-icon><InfoFilled /></el-icon>
            被以下医院授权访问
          </h4>
          <div class="detail-list">
            <el-tag
              v-for="hospital in getHospitalDetail(selectedHospital.id).canBeAccessed"
              :key="hospital"
              type="primary"
              style="margin: 4px"
            >
              {{ hospital }}
            </el-tag>
            <span v-if="getHospitalDetail(selectedHospital.id).canBeAccessed.length === 0" class="empty-text">
              暂无授权
            </span>
          </div>
        </div>

        <div class="detail-summary">
          <el-descriptions :column="2" border>
            <el-descriptions-item label="可访问医院数">
              {{ getHospitalDetail(selectedHospital.id).canAccess.length }} / {{ hospitals.length - 1 }}
            </el-descriptions-item>
            <el-descriptions-item label="被授权医院数">
              {{ getHospitalDetail(selectedHospital.id).canBeAccessed.length }} / {{ hospitals.length - 1 }}
            </el-descriptions-item>
          </el-descriptions>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<style scoped>
.settings-page {
  max-width: 1200px;
  margin: 0 auto;
}

.page-header {
  margin-bottom: 20px;
}

.page-header h2 {
  margin: 0 0 10px 0;
  color: #303133;
}

.description {
  margin: 0;
  color: #606266;
  font-size: 14px;
}

.info-card {
  margin-bottom: 20px;
}

.query-card {
  margin-bottom: 20px;
}

.search-summary {
  margin-top: 16px;
  padding: 12px;
  background-color: #f5f7fa;
  border-radius: 4px;
  text-align: center;
  color: #606266;
  font-size: 14px;
}

.search-summary strong {
  color: #409eff;
  font-size: 16px;
}

.info-content {
  display: flex;
  gap: 12px;
}

.info-icon {
  font-size: 20px;
  color: #409eff;
  flex-shrink: 0;
}

.info-text {
  flex: 1;
}

.info-text p {
  margin: 0 0 8px 0;
}

.info-text ul {
  margin: 0;
  padding-left: 20px;
}

.info-text li {
  margin-bottom: 4px;
  color: #606266;
}

.matrix-card {
  margin-bottom: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.header-actions {
  display: flex;
  gap: 8px;
}

.matrix-table {
  overflow-x: auto;
}

.authorization-matrix {
  width: 100%;
  border-collapse: collapse;
}

.authorization-matrix th,
.authorization-matrix td {
  border: 1px solid #dcdfe6;
  text-align: center;
  padding: 12px;
  min-width: 80px;
}

.authorization-matrix th {
  background-color: #f5f7fa;
  font-weight: 600;
  color: #303133;
}

.authorization-matrix .corner-cell {
  background-color: #fafafa;
  border: none;
}

.authorization-matrix .row-header {
  background-color: #f5f7fa;
  font-weight: 600;
  color: #303133;
}

.hospital-name {
  cursor: pointer;
  transition: all 0.2s;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
}

.hospital-name:hover {
  background-color: #e6f7ff;
  color: #409eff;
}

.view-hint {
  font-size: 11px;
  color: #909399;
  font-weight: normal;
}

.hospital-name:hover .view-hint {
  color: #409eff;
}

.authorization-matrix td.self {
  background-color: #e8f4ff;
  color: #909399;
  font-weight: 500;
  cursor: not-allowed;
}

.authorization-matrix td.authorized {
  background-color: #a5d6a7;
  color: #1b5e20;
  cursor: pointer;
  transition: all 0.2s;
}

.authorization-matrix td.authorized:hover {
  background-color: #81c784;
  color: #1b5e20;
}

.authorization-matrix td.unauthorized {
  background-color: #f5f5f5;
  color: #9e9e9e;
  cursor: pointer;
  transition: all 0.2s;
}

.authorization-matrix td.unauthorized:hover {
  background-color: #eeeeee;
  color: #757575;
}

.stats-card h3 {
  margin: 0 0 16px 0;
  color: #303133;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 16px;
}

.stat-item {
  text-align: center;
  padding: 16px;
  background-color: #f5f7fa;
  border-radius: 4px;
}

.stat-label {
  font-size: 12px;
  color: #909399;
  margin-bottom: 8px;
}

.stat-value {
  font-size: 24px;
  font-weight: 600;
  color: #409eff;
}

/* 医院详情对话框样式 */
.hospital-detail {
  padding: 10px 0;
}

.detail-section {
  margin-bottom: 24px;
}

.detail-section h4 {
  margin: 0 0 12px 0;
  color: #303133;
  display: flex;
  align-items: center;
  gap: 8px;
}

.detail-section h4 .el-icon {
  color: #409eff;
}

.detail-list {
  min-height: 40px;
  padding: 8px 0;
}

.empty-text {
  color: #909399;
  font-style: italic;
}

.detail-summary {
  margin-top: 24px;
  padding-top: 16px;
  border-top: 1px solid #ebeef5;
}
</style>
