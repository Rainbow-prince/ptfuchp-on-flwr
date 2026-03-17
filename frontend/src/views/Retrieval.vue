<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { useRetrievalStore } from '../stores/retrieval'
import { useUserStore } from '../stores/user'
import type { DataRecord } from '../stores/data'
import type { RetrievalResultItem } from '../stores/retrieval'
import { ElMessage } from 'element-plus'
import {
  Picture,
  Document,
  Search,
  Upload,
  Loading,
  Lock,
  Filter
} from '@element-plus/icons-vue'
import ResultCard from '../components/ResultCard.vue'
import DataDetail from '../components/DataDetail.vue'

// Store
const retrievalStore = useRetrievalStore()
const userStore = useUserStore()

// 组件挂载时刷新当前医院信息
onMounted(() => {
  userStore.refreshUserInfo()
})

// 本地状态
const fileInputRef = ref<HTMLInputElement | null>(null)
const isDragging = ref(false)
const previewImageUrl = ref<string>('')

// 详情对话框状态
const detailDialogVisible = ref(false)
const selectedResult = ref<RetrievalResultItem | null>(null)

// 计算属性
const hasQueryContent = computed(() => {
  if (retrievalStore.activeTab === 'I2T') {
    return !!retrievalStore.queryImage
  }
  return !!retrievalStore.queryText?.trim()
})

// 全选状态
const isAllSelected = computed(() => {
  return retrievalStore.selectedHospitals.length === retrievalStore.allHospitals.length
})

const isIndeterminate = computed(() => {
  const len = retrievalStore.selectedHospitals.length
  return len > 0 && len < retrievalStore.allHospitals.length
})

// 监听医院选择变化
watch(() => retrievalStore.selectedHospitals, () => {
  // 如果需要，可以在这里添加额外的逻辑
}, { deep: true })

// ==================== 图像处理 ====================

// 处理文件选择
function handleFileSelect(event: Event) {
  const target = event.target as HTMLInputElement
  const files = target.files
  if (files && files.length > 0) {
    processImageFile(files[0])
  }
}

// 处理拖拽上传
function handleDrop(event: DragEvent) {
  event.preventDefault()
  isDragging.value = false

  const files = event.dataTransfer?.files
  if (files && files.length > 0) {
    const file = files[0]
    if (file.type.startsWith('image/')) {
      processImageFile(file)
    } else {
      ElMessage.warning('请上传图像文件')
    }
  }
}

function handleDragOver(event: DragEvent) {
  event.preventDefault()
  isDragging.value = true
}

function handleDragLeave() {
  isDragging.value = false
}

// 处理图像文件
function processImageFile(file: File) {
  // 检查文件大小（限制为 10MB）
  if (file.size > 10 * 1024 * 1024) {
    ElMessage.error('图像文件大小不能超过 10MB')
    return
  }

  const reader = new FileReader()
  reader.onload = (e) => {
    const result = e.target?.result as string
    previewImageUrl.value = result
    // 这里我们将 base64 数据存储到 store，实际生产中应该上传到服务器
    retrievalStore.queryImage = result
  }
  reader.onerror = () => {
    ElMessage.error('图像读取失败')
  }
  reader.readAsDataURL(file)
}

// 移除图像
function removeImage() {
  previewImageUrl.value = ''
  retrievalStore.queryImage = null
  if (fileInputRef.value) {
    fileInputRef.value.value = ''
  }
}

// ==================== 检索操作 ====================

// 执行检索
async function performSearch() {
  // 验证输入
  if (retrievalStore.activeTab === 'I2T') {
    if (!retrievalStore.queryImage) {
      ElMessage.warning('请先上传图像')
      return
    }
    await retrievalStore.performImageSearch(retrievalStore.queryImage)
  } else {
    const text = retrievalStore.queryText?.trim()
    if (!text) {
      ElMessage.warning('请输入检索文本')
      return
    }
    if (text.length < 3) {
      ElMessage.warning('检索文本至少需要 3 个字符')
      return
    }
    await retrievalStore.performTextSearch(text)
  }

  ElMessage.success('检索完成')
}

// 清空检索
function clearSearch() {
  retrievalStore.reset()
  previewImageUrl.value = ''
  retrievalStore.queryText = ''
}

// ==================== 医院筛选 ====================

// 切换全选
function toggleSelectAll() {
  if (isAllSelected.value) {
    retrievalStore.toggleAllHospitals(false)
  } else {
    retrievalStore.toggleAllHospitals(true)
  }
}

// ==================== 分页 ====================

function handlePageChange(page: number) {
  retrievalStore.currentPage = page
}

function handleSizeChange(size: number) {
  retrievalStore.pageSize = size
  retrievalStore.currentPage = 1
}

// ==================== 标签页切换 ====================

function handleTabChange(tabName: string) {
  if (tabName !== retrievalStore.activeTab) {
    retrievalStore.switchTab(tabName as 'I2T' | 'T2I')
    previewImageUrl.value = ''
  }
}

// ==================== 详情查看 ====================

/**
 * 处理查看详情事件
 */
function handleViewDetail(result: RetrievalResultItem) {
  selectedResult.value = result
  detailDialogVisible.value = true
}

/**
 * 将检索结果转换为 DataRecord 格式
 *
 * 注意：由于检索结果是 mock 数据，这里构造了完整的 DataRecord 对象。
 * 在实际生产环境中，应该通过 API 从后端获取完整的记录数据。
 *
 * TODO(human): 替换为实际的后端 API 调用
 * 当用户点击"查看详情"时，应该调用后端 API 获取完整的病例记录，
 * 而不是使用前端构造的数据。后端 API 应该返回包含完整图像、文本、
 * 元数据和其他相关信息的 DataRecord 对象。
 */
function convertResultToRecord(result: RetrievalResultItem | null): DataRecord | null {
  if (!result) return null

  return {
    id: result.id,
    hospitalId: result.hospitalId,
    uploaderId: 'system', // 检索结果中没有上传者信息
    uploadTime: result.content.metadata?.date || new Date().toISOString(),
    lastModified: result.content.metadata?.date || new Date().toISOString(),

    // 内容 - 图文对时同时包含图像和文本
    imageData: result.content.imageUrl || undefined,
    textData: result.content.text || undefined,
    sensitivity: result.sensitivity,

    // 元数据
    metadata: {
      modality: result.content.metadata?.modality,
      bodyPart: result.content.metadata?.bodyPart,
      examDate: result.content.metadata?.date,
      tags: result.content.tags
    },

    // 状态
    isProcessed: true, // 假设检索结果都是已处理的
    hashCodes: {
      imageHash: result.id + '-img-hash',
      textHash: result.id + '-text-hash'
    }
  }
}
</script>

<template>
  <div class="retrieval-page">
    <!-- 页面标题 -->
    <div class="page-header">
      <h2>
        <el-icon><Search /></el-icon>
        跨模态检索
      </h2>
      <p class="description">支持图像检索文本（I2T）和文本检索图像（T2I）两种模式</p>
    </div>

    <!-- 主内容卡片 -->
    <el-card class="main-card" shadow="never">
      <!-- 检索模式切换 -->
      <el-tabs
        v-model="retrievalStore.activeTab"
        @tab-change="handleTabChange"
        class="retrieval-tabs"
      >
        <!-- 图像检索文本 -->
        <el-tab-pane name="I2T">
          <template #label>
            <span class="tab-label">
              <el-icon><Picture /></el-icon>
              图像检索文本
            </span>
          </template>

          <div class="tab-content">
            <!-- 图像上传区域 -->
            <div
              class="upload-area"
              :class="{ 'is-dragging': isDragging, 'has-image': previewImageUrl }"
              @drop="handleDrop"
              @dragover="handleDragOver"
              @dragleave="handleDragLeave"
            >
              <input
                ref="fileInputRef"
                type="file"
                accept="image/*"
                style="display: none"
                @change="handleFileSelect"
              />

              <div v-if="!previewImageUrl" class="upload-placeholder">
                <el-icon class="upload-icon" :size="48">
                  <Upload />
                </el-icon>
                <p class="upload-text">拖拽图像到此处，或</p>
                <el-button
                  type="primary"
                  @click="fileInputRef?.click()"
                >
                  选择文件
                </el-button>
                <p class="upload-hint">支持 JPG、PNG、GIF 格式，最大 10MB</p>
              </div>

              <div v-else class="image-preview">
                <img :src="previewImageUrl" alt="预览图像" />
                <div class="preview-actions">
                  <el-button
                    type="danger"
                    size="small"
                    @click="removeImage"
                  >
                    移除
                  </el-button>
                  <el-button
                    type="primary"
                    size="small"
                    @click="fileInputRef?.click()"
                  >
                    更换
                  </el-button>
                </div>
              </div>
            </div>

            <!-- 检索按钮 -->
            <div class="action-bar">
              <el-button
                type="primary"
                size="large"
                :disabled="!retrievalStore.queryImage"
                :loading="retrievalStore.loading"
                @click="performSearch"
              >
                <el-icon v-if="!retrievalStore.loading"><Search /></el-icon>
                开始检索
              </el-button>
              <el-button
                v-if="retrievalStore.hasSearched"
                size="large"
                @click="clearSearch"
              >
                清空
              </el-button>
            </div>
          </div>
        </el-tab-pane>

        <!-- 文本检索图像 -->
        <el-tab-pane name="T2I">
          <template #label>
            <span class="tab-label">
              <el-icon><Document /></el-icon>
              文本检索图像
            </span>
          </template>

          <div class="tab-content">
            <!-- 文本输入区域 -->
            <div class="text-input-area">
              <el-input
                v-model="retrievalStore.queryText"
                type="textarea"
                :rows="6"
                placeholder="请输入检索文本，例如：患者检查报告描述、症状描述、医学关键词等..."
                maxlength="500"
                show-word-limit
                :disabled="retrievalStore.loading"
              />
            </div>

            <!-- 检索按钮 -->
            <div class="action-bar">
              <el-button
                type="primary"
                size="large"
                :disabled="!retrievalStore.queryText?.trim()"
                :loading="retrievalStore.loading"
                @click="performSearch"
              >
                <el-icon v-if="!retrievalStore.loading"><Search /></el-icon>
                开始检索
              </el-button>
              <el-button
                v-if="retrievalStore.hasSearched"
                size="large"
                @click="clearSearch"
              >
                清空
              </el-button>
            </div>
          </div>
        </el-tab-pane>
      </el-tabs>

      <!-- 医院筛选器 -->
      <el-divider />
      <div class="hospital-filter">
        <div class="filter-header">
          <span class="filter-title">
            <el-icon><Filter /></el-icon>
            医院筛选
          </span>
          <div class="filter-actions">
            <span class="filter-count">
              已选择 <strong>{{ retrievalStore.selectedHospitalCount }}</strong> 家医院
            </span>
            <el-checkbox
              :model-value="isAllSelected"
              :indeterminate="isIndeterminate"
              @change="toggleSelectAll"
            >
              全选
            </el-checkbox>
            <el-button
              v-if="retrievalStore.selectedHospitalCount > 0"
              type="info"
              size="small"
              text
              @click="retrievalStore.toggleAllHospitals(false)"
            >
              清空筛选
            </el-button>
          </div>
        </div>

        <el-checkbox-group v-model="retrievalStore.selectedHospitals" class="hospital-checkboxes">
          <el-checkbox
            v-for="hospital in retrievalStore.allHospitals"
            :key="hospital.id"
            :label="hospital.id"
            :class="{
              'own-hospital': hospital.id === retrievalStore.currentHospitalId,
              'authorized': hospital.isAuthorized,
              'unauthorized': !hospital.isAuthorized && hospital.id !== retrievalStore.currentHospitalId
            }"
          >
            <span class="hospital-checkbox-label">
              <span>{{ hospital.name }}</span>
              <el-icon v-if="hospital.id === retrievalStore.currentHospitalId" color="#67c23a">
                <Select />
              </el-icon>
              <el-icon v-else-if="hospital.isAuthorized" color="#409eff">
                <Select />
              </el-icon>
              <el-icon v-else color="#c0c4cc">
                <Lock />
              </el-icon>
            </span>
          </el-checkbox>
        </el-checkbox-group>
      </div>
    </el-card>

    <!-- 检索结果区域 -->
    <el-card class="results-card" shadow="never">
      <template #header>
        <div class="results-header">
          <span class="results-title">检索结果</span>
          <span v-if="retrievalStore.hasSearched" class="results-count">
            找到 <strong>{{ retrievalStore.filteredTotal }}</strong> 条相关结果
            <span v-if="retrievalStore.selectedHospitalCount > 0" class="filter-hint">
              （已筛选 {{ retrievalStore.selectedHospitalCount }} 家医院）
            </span>
          </span>
        </div>
      </template>

      <!-- 加载状态 -->
      <div v-if="retrievalStore.loading" class="loading-state">
        <el-icon class="is-loading" :size="48">
          <Loading />
        </el-icon>
        <p>正在检索中，请稍候...</p>
      </div>

      <!-- 空状态（未检索） -->
      <div v-else-if="!retrievalStore.hasSearched" class="empty-state">
        <el-icon :size="64" color="#c0c4cc">
          <Search />
        </el-icon>
        <p class="empty-text">请输入查询内容并点击检索按钮</p>
        <p class="empty-hint">支持图像检索文本和文本检索图像两种模式</p>
      </div>

      <!-- 空状态（无结果） -->
      <div v-else-if="!retrievalStore.hasResults" class="empty-state">
        <el-icon :size="64" color="#c0c4cc">
          <Document />
        </el-icon>
        <p class="empty-text">未找到相关结果</p>
        <p v-if="retrievalStore.selectedHospitalCount > 0" class="empty-hint">
          已筛选 {{ retrievalStore.selectedHospitalCount }} 家医院，尝试选择更多医院或调整检索条件
        </p>
        <p v-else class="empty-hint">请尝试调整检索条件</p>
      </div>

      <!-- 结果列表 -->
      <div v-else class="results-container">
        <div class="results-list">
          <ResultCard
            v-for="result in retrievalStore.paginatedResults"
            :key="result.id"
            :result="result"
            :mode="retrievalStore.activeTab"
            @view-detail="handleViewDetail"
          />
        </div>

        <!-- 分页 -->
        <div class="pagination-container">
          <el-pagination
            v-model:current-page="retrievalStore.currentPage"
            v-model:page-size="retrievalStore.pageSize"
            :page-sizes="[10, 20, 50, 100]"
            :total="retrievalStore.filteredTotal"
            layout="total, sizes, prev, pager, next, jumper"
            @current-change="handlePageChange"
            @size-change="handleSizeChange"
          />
        </div>
      </div>
    </el-card>

    <!-- 当前用户信息提示 -->
    <el-card class="info-card" shadow="never">
      <div class="info-content">
        <el-icon color="#409eff" :size="20">
          <InfoFilled />
        </el-icon>
        <div class="info-text">
          <p>
            当前身份：<strong>{{ userStore.getRoleDisplayName(userStore.userRole) }}</strong>
            <span v-if="userStore.hasHospital">
              - {{ retrievalStore.currentHospitalName }}
            </span>
          </p>
          <p class="info-hint">
            <template v-if="userStore.isCrossPlatformAdmin">
              跨平台授权管理员只能查看公开数据，非公开数据需要医院授权
            </template>
            <template v-else>
              您可以查看本院数据和已授权医院的数据，以及所有公开数据
            </template>
          </p>
        </div>
      </div>
    </el-card>

    <!-- 数据详情对话框 -->
    <DataDetail
      v-model:visible="detailDialogVisible"
      :record="convertResultToRecord(selectedResult)"
    />
  </div>
</template>

<script lang="ts">
import { Select, Lock, InfoFilled } from '@element-plus/icons-vue'

export default {
  components: { Select, Lock, InfoFilled }
}
</script>

<style scoped>
.retrieval-page {
  max-width: 1200px;
  margin: 0 auto;
}

.page-header {
  margin-bottom: 20px;
}

.page-header h2 {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 8px 0;
  color: #303133;
}

.description {
  margin: 0;
  color: #909399;
  font-size: 14px;
}

.main-card {
  margin-bottom: 20px;
}

.retrieval-tabs {
  margin-top: -10px;
}

.tab-label {
  display: flex;
  align-items: center;
  gap: 4px;
}

.tab-content {
  padding: 20px 0;
}

/* 上传区域样式 */
.upload-area {
  border: 2px dashed #dcdfe6;
  border-radius: 8px;
  padding: 40px 20px;
  text-align: center;
  transition: all 0.3s;
  background-color: #fafafa;
}

.upload-area:hover,
.upload-area.is-dragging {
  border-color: #409eff;
  background-color: #ecf5ff;
}

.upload-area.has-image {
  padding: 20px;
  border-style: solid;
}

.upload-placeholder .upload-icon {
  color: #c0c4cc;
  margin-bottom: 16px;
}

.upload-text {
  margin: 0 0 16px 0;
  color: #606266;
  font-size: 14px;
}

.upload-hint {
  margin: 12px 0 0 0;
  color: #909399;
  font-size: 12px;
}

.image-preview {
  display: inline-block;
  position: relative;
}

.image-preview img {
  max-width: 100%;
  max-height: 400px;
  border-radius: 6px;
  display: block;
  margin: 0 auto;
}

.preview-actions {
  margin-top: 16px;
  display: flex;
  justify-content: center;
  gap: 8px;
}

/* 文本输入区域 */
.text-input-area {
  margin-bottom: 16px;
}

.action-bar {
  display: flex;
  justify-content: center;
  gap: 12px;
  padding: 16px 0;
}

/* 医院筛选器 */
.hospital-filter {
  padding: 16px 0;
}

.filter-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.filter-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
  color: #303133;
}

.filter-actions {
  display: flex;
  align-items: center;
  gap: 16px;
}

.filter-count {
  font-size: 13px;
  color: #606266;
}

.filter-count strong {
  color: #409eff;
  font-size: 15px;
}

.hospital-checkboxes {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 8px;
  padding: 12px;
  background-color: #f5f7fa;
  border-radius: 6px;
}

.hospital-checkboxes :deep(.el-checkbox) {
  margin: 0;
  padding: 8px 12px;
  border-radius: 4px;
  transition: all 0.2s;
}

.hospital-checkboxes :deep(.el-checkbox:hover) {
  background-color: #e4e7ed;
}

.hospital-checkboxes :deep(.el-checkbox.own-hospital) {
  background-color: #e8f4ff;
  border: 1px solid #91caff;
}

.hospital-checkboxes :deep(.el-checkbox.authorized) {
  background-color: #f0f9ff;
}

.hospital-checkboxes :deep(.el-checkbox.unauthorized) {
  opacity: 0.7;
}

.hospital-checkbox-label {
  display: flex;
  align-items: center;
  gap: 4px;
}

/* 结果卡片 */
.results-card {
  min-height: 400px;
}

.results-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.results-title {
  font-weight: 600;
  color: #303133;
}

.results-count {
  font-size: 14px;
  color: #606266;
}

.results-count strong {
  color: #409eff;
  font-size: 16px;
}

.filter-hint {
  margin-left: 8px;
  font-size: 12px;
  color: #909399;
  font-weight: normal;
}

.loading-state,
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 60px 20px;
  color: #909399;
}

.loading-state p,
.empty-text {
  margin: 16px 0 0 0;
  font-size: 16px;
  color: #606266;
}

.empty-hint {
  margin: 8px 0 0 0;
  font-size: 14px;
  color: #c0c4cc;
}

.results-container {
  animation: fadeIn 0.3s ease;
}

@keyframes fadeIn {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}

.results-list {
  display: flex;
  flex-direction: column;
}

/* 统一使用垂直列表布局（所有结果都包含完整病例预览） */
/* 移除了模式特定的布局，因为现在所有检索结果都包含图像和文本 */

.pagination-container {
  display: flex;
  justify-content: center;
  margin-top: 24px;
  padding-top: 16px;
  border-top: 1px solid #e4e7ed;
}

/* 信息卡片 */
.info-card {
  margin-top: 20px;
  background: linear-gradient(135deg, #f0f9ff 0%, #e0f2fe 100%);
  border: 1px solid #91caff;
}

.info-content {
  display: flex;
  gap: 12px;
}

.info-text p {
  margin: 0;
}

.info-text strong {
  color: #409eff;
}

.info-hint {
  margin-top: 4px !important;
  font-size: 13px;
  color: #64748b;
}

/* 响应式 */
@media (max-width: 768px) {
  .hospital-checkboxes {
    grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  }

  .filter-header {
    flex-direction: column;
    align-items: flex-start;
    gap: 8px;
  }

  .page-header h2 {
    font-size: 18px;
  }
}
</style>
