<script setup lang="ts">
import { computed } from 'vue'
import { useUserStore, type PermissionLevel } from '../stores/user'
import { useDataStore, type DataRecord } from '../stores/data'
import { getHospitalById } from '../constants/hospitals'

// Props 定义
interface Props {
  visible?: boolean
  record?: DataRecord | null
}

const props = withDefaults(defineProps<Props>(), {
  visible: false,
  record: null
})

// Emits 定义
interface Emits {
  (e: 'update:visible', value: boolean): void
}

const emit = defineEmits<Emits>()

// Store
const userStore = useUserStore()
const dataStore = useDataStore()

// ==================== 计算属性 ====================

/**
 * 对话框显示状态（双向绑定）
 */
const dialogVisible = computed({
  get: () => props.visible,
  set: (value) => emit('update:visible', value)
})

/**
 * 获取医院名称
 */
const hospitalName = computed(() => {
  if (!props.record) return '-'
  const hospital = getHospitalById(props.record.hospitalId)
  return hospital?.name || props.record.hospitalId
})

/**
 * 获取科室名称
 */
const departmentName = computed(() => {
  if (!props.record?.departmentId) return '未指定'

  const deptMap: Record<string, string> = {
    radiology: '放射科',
    pathology: '病理科',
    ultrasound: '超声科',
    nuclear: '核医学科',
    laboratory: '检验科',
    emergency: '急诊科',
    other: '其他'
  }

  return deptMap[props.record.departmentId] || props.record.departmentId
})

/**
 * 获取敏感级别配置
 */
const sensitivityConfig = computed(() => {
  if (!props.record) return null

  const configs: Record<PermissionLevel, { label: string; type: 'success' | 'warning' | 'danger' }> = {
    public: { label: '公开', type: 'success' },
    internal: { label: '内部', type: 'warning' },
    confidential: { label: '机密', type: 'danger' }
  }

  return configs[props.record.sensitivity]
})

/**
 * 是否可以查看哈希码
 */
const canViewHashCodes = computed(() => {
  if (!props.record) return false
  return dataStore.canViewHash(props.record)
})

/**
 * 获取配对记录
 */
const pairedRecord = computed(() => {
  if (!props.record?.pairedWith) return null
  return dataStore.localRecords.find(r => r.id === props.record!.pairedWith)
})

/**
 * 是否为图文对
 */
const isPairedRecord = computed(() => {
  return props.record?.imageData && props.record?.textData
})

/**
 * 格式化日期时间
 */
const formatDateTime = (dateString: string) => {
  if (!dateString) return '-'
  return new Date(dateString).toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  })
}

/**
 * 格式化日期
 */
const formatDate = (dateString: string) => {
  if (!dateString) return '-'
  return new Date(dateString).toLocaleDateString('zh-CN')
}
</script>

<template>
  <el-dialog
    v-model="dialogVisible"
    title="数据详情"
    width="70%"
    :close-on-click-modal="false"
  >
    <div v-if="record" class="data-detail">
      <!-- 基本信息卡片 -->
      <el-card class="detail-card" shadow="never">
        <template #header>
          <div class="card-header">
            <span class="card-title">基本信息</span>
            <el-tag
              v-if="sensitivityConfig"
              :type="sensitivityConfig.type"
              size="small"
            >
              {{ sensitivityConfig.label }}
            </el-tag>
          </div>
        </template>

        <el-descriptions :column="2" border>
          <el-descriptions-item label="记录ID">
            <span class="record-id">{{ record.id }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="所属医院">
            {{ hospitalName }}
          </el-descriptions-item>
          <el-descriptions-item label="所属科室">
            {{ departmentName }}
          </el-descriptions-item>
          <el-descriptions-item label="数据类型">
            <el-tag v-if="isPairedRecord" type="primary" size="small">图文对</el-tag>
            <el-tag v-else-if="record.imageData" type="success" size="small">图像</el-tag>
            <el-tag v-else-if="record.textData" type="info" size="small">文本</el-tag>
            <el-tag v-else type="warning" size="small">未知</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="上传时间">
            {{ formatDateTime(record.uploadTime) }}
          </el-descriptions-item>
          <el-descriptions-item label="最后修改">
            {{ formatDateTime(record.lastModified) }}
          </el-descriptions-item>
          <el-descriptions-item label="上传用户ID">
            {{ record.uploaderId || '-' }}
          </el-descriptions-item>
          <!-- 仅对单模态记录显示配对状态 -->
          <el-descriptions-item v-if="!isPairedRecord" label="配对状态">
            <el-tag v-if="record.pairedWith" type="success" size="small">
              已配对
            </el-tag>
            <el-tag v-else type="info" size="small">
              未配对
            </el-tag>
          </el-descriptions-item>
        </el-descriptions>
      </el-card>

      <!-- 完整病例卡片（同时有图像和文本时显示） -->
      <el-card v-if="isPairedRecord" class="detail-card complete-case-card" shadow="never">
        <template #header>
          <div class="card-header">
            <span class="card-title">完整病例</span>
            <el-tag type="primary" size="small">图文对照</el-tag>
          </div>
        </template>

        <div class="complete-case-container">
          <!-- 左侧：医学影像 -->
          <div class="case-section case-image-section">
            <div class="section-header">
              <span class="section-title">医学影像</span>
            </div>
            <div class="image-content">
              <img :src="record.imageData" alt="医学影像" class="medical-image-complete" />
            </div>
            <!-- 图像元数据 -->
            <div v-if="record.metadata" class="section-metadata">
              <div v-if="record.metadata.modality" class="metadata-item-inline">
                <span class="metadata-label">类型：</span>
                <span class="metadata-value">{{ record.metadata.modality }}</span>
              </div>
              <div v-if="record.metadata.bodyPart" class="metadata-item-inline">
                <span class="metadata-label">部位：</span>
                <span class="metadata-value">{{ record.metadata.bodyPart }}</span>
              </div>
              <div v-if="record.metadata.examDate" class="metadata-item-inline">
                <span class="metadata-label">日期：</span>
                <span class="metadata-value">{{ formatDate(record.metadata.examDate) }}</span>
              </div>
            </div>
          </div>

          <!-- 分隔线 -->
          <el-divider direction="vertical" class="case-divider" />

          <!-- 右侧：检查报告 -->
          <div class="case-section case-text-section">
            <div class="section-header">
              <span class="section-title">检查报告/诊断描述</span>
            </div>
            <div class="text-content-complete">
              <pre class="report-text-complete">{{ record.textData }}</pre>
            </div>
            <!-- 标签 -->
            <div v-if="record.metadata?.tags && record.metadata.tags.length > 0" class="tags-section-complete">
              <span class="tags-label">标签：</span>
              <el-tag
                v-for="tag in record.metadata.tags"
                :key="tag"
                size="small"
                type="info"
                class="tag-item"
              >
                {{ tag }}
              </el-tag>
            </div>
          </div>
        </div>
      </el-card>

      <!-- 图像内容卡片（仅图像时显示） -->
      <el-card v-if="record.imageData && !record.textData" class="detail-card" shadow="never">
        <template #header>
          <span class="card-title">医学影像</span>
        </template>

        <div class="image-content">
          <img :src="record.imageData" alt="医学影像" class="medical-image" />
        </div>

        <!-- 图像元数据 -->
        <div v-if="record.metadata" class="image-metadata">
          <div class="metadata-grid">
            <div v-if="record.metadata.modality" class="metadata-item">
              <span class="metadata-label">影像类型：</span>
              <span class="metadata-value">{{ record.metadata.modality }}</span>
            </div>
            <div v-if="record.metadata.bodyPart" class="metadata-item">
              <span class="metadata-label">检查部位：</span>
              <span class="metadata-value">{{ record.metadata.bodyPart }}</span>
            </div>
            <div v-if="record.metadata.examDate" class="metadata-item">
              <span class="metadata-label">检查日期：</span>
              <span class="metadata-value">{{ formatDate(record.metadata.examDate) }}</span>
            </div>
          </div>
        </div>
      </el-card>

      <!-- 文本内容卡片（仅文本时显示） -->
      <el-card v-if="record.textData && !record.imageData" class="detail-card" shadow="never">
        <template #header>
          <span class="card-title">检查报告/诊断描述</span>
        </template>

        <div class="text-content">
          <pre class="report-text">{{ record.textData }}</pre>
        </div>

        <!-- 文本标签 -->
        <div v-if="record.metadata?.tags && record.metadata.tags.length > 0" class="tags-section">
          <span class="tags-label">标签：</span>
          <el-tag
            v-for="tag in record.metadata.tags"
            :key="tag"
            size="small"
            type="info"
            class="tag-item"
          >
            {{ tag }}
          </el-tag>
        </div>
      </el-card>

      <!-- 配对信息卡片 -->
      <el-card v-if="pairedRecord" class="detail-card" shadow="never">
        <template #header>
          <span class="card-title">配对记录</span>
        </template>

        <el-descriptions :column="1" border>
          <el-descriptions-item label="配对记录ID">
            <span class="record-id">{{ pairedRecord.id }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="配对记录类型">
            <el-tag v-if="pairedRecord.imageData" type="success" size="small">图像记录</el-tag>
            <el-tag v-else-if="pairedRecord.textData" type="info" size="small">文本记录</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="配对记录预览">
            <div v-if="pairedRecord.imageData" class="pair-preview">
              <img :src="pairedRecord.imageData" alt="配对图像" class="pair-image" />
            </div>
            <div v-else-if="pairedRecord.textData" class="pair-preview">
              <p class="pair-text">{{ pairedRecord.textData.substring(0, 200) }}...</p>
            </div>
          </el-descriptions-item>
        </el-descriptions>
      </el-card>

      <!-- 哈希码信息卡片（仅管理员可见） -->
      <el-card v-if="canViewHashCodes" class="detail-card" shadow="never">
        <template #header>
          <div class="card-header">
            <span class="card-title">哈希码信息</span>
            <el-tag type="info" size="small">管理员可见</el-tag>
          </div>
        </template>

        <div class="hash-section">
          <div class="hash-item">
            <span class="hash-label">处理状态：</span>
            <el-tag v-if="record.isProcessed" type="success" size="small">
              已生成
            </el-tag>
            <el-tag v-else type="warning" size="small">
              未生成
            </el-tag>
          </div>

          <div v-if="record.hashCodes" class="hash-codes">
            <div v-if="record.hashCodes.imageHash" class="hash-item">
              <span class="hash-label">图像哈希码：</span>
              <span class="hash-value">{{ record.hashCodes.imageHash }}</span>
            </div>
            <div v-if="record.hashCodes.textHash" class="hash-item">
              <span class="hash-label">文本哈希码：</span>
              <span class="hash-value">{{ record.hashCodes.textHash }}</span>
            </div>
          </div>

          <el-alert
            v-if="!record.isProcessed"
            title="哈希码尚未生成"
            type="info"
            :closable="false"
            show-icon
          >
            数据上传后需要经过模型处理生成哈希码，处理完成后即可用于跨模态检索。
          </el-alert>
        </div>
      </el-card>
    </div>

    <!-- 空状态 -->
    <el-empty v-else description="未选择数据记录" />

    <template #footer>
      <el-button @click="dialogVisible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.data-detail {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.detail-card {
  margin: 0;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.card-title {
  font-weight: 600;
  color: #303133;
}

.record-id {
  font-family: 'Courier New', monospace;
  font-size: 12px;
  color: #606266;
  background-color: #f5f7fa;
  padding: 2px 8px;
  border-radius: 4px;
}

/* 图像内容样式 */
.image-content {
  text-align: center;
  margin-bottom: 16px;
}

.medical-image {
  max-width: 100%;
  max-height: 500px;
  border-radius: 8px;
  border: 1px solid #e4e7ed;
}

.image-metadata {
  padding-top: 16px;
  border-top: 1px solid #ebeef5;
}

.metadata-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
}

.metadata-item {
  display: flex;
  gap: 4px;
  font-size: 14px;
}

.metadata-label {
  color: #909399;
  font-weight: 500;
}

.metadata-value {
  color: #303133;
}

/* 完整病例卡片样式 */
.complete-case-card {
  border: 2px solid #409eff;
  background: linear-gradient(135deg, #f0f9ff 0%, #ffffff 100%);
}

.complete-case-container {
  display: flex;
  gap: 24px;
  align-items: stretch;
}

.case-section {
  flex: 1;
  display: flex;
  flex-direction: column;
}

.case-divider {
  height: auto;
  margin: 0;
}

.section-header {
  margin-bottom: 12px;
  padding-bottom: 8px;
  border-bottom: 2px solid #e4e7ed;
}

.section-title {
  font-weight: 600;
  color: #409eff;
  font-size: 15px;
}

/* 完整病例 - 图像部分 */
.case-image-section .image-content {
  text-align: center;
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: #f5f7fa;
  border-radius: 8px;
  padding: 16px;
}

.medical-image-complete {
  max-width: 100%;
  max-height: 400px;
  border-radius: 6px;
  border: 1px solid #e4e7ed;
  object-fit: contain;
}

.section-metadata {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed #e4e7ed;
}

.metadata-item-inline {
  display: flex;
  gap: 4px;
  font-size: 13px;
}

/* 完整病例 - 文本部分 */
.case-text-section {
  min-width: 0; /* 防止内容溢出 */
}

.text-content-complete {
  flex: 1;
  background-color: #f9fafb;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 12px;
  overflow: auto;
}

.report-text-complete {
  margin: 0;
  white-space: pre-wrap;
  word-wrap: break-word;
  font-family: 'Microsoft YaHei', sans-serif;
  font-size: 13px;
  line-height: 1.8;
  color: #606266;
}

.tags-section-complete {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding-top: 8px;
}

.tags-section-complete .tags-label {
  font-size: 13px;
  color: #606266;
  font-weight: 500;
}

/* 响应式：小屏幕时上下排列 */
@media (max-width: 768px) {
  .complete-case-container {
    flex-direction: column;
  }

  .case-divider {
    display: none;
  }

  .medical-image-complete {
    max-height: 300px;
  }
}

/* 文本内容样式 */
.text-content {
  background-color: #f9fafb;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
}

.report-text {
  margin: 0;
  white-space: pre-wrap;
  word-wrap: break-word;
  font-family: 'Microsoft YaHei', sans-serif;
  font-size: 14px;
  line-height: 1.8;
  color: #606266;
  max-height: 400px;
  overflow-y: auto;
}

.tags-section {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding-top: 12px;
  border-top: 1px solid #ebeef5;
}

.tags-label {
  font-size: 14px;
  color: #606266;
  font-weight: 500;
}

.tag-item {
  margin: 0;
}

/* 配对信息样式 */
.pair-preview {
  padding: 12px;
  background-color: #f5f7fa;
  border-radius: 4px;
}

.pair-image {
  max-width: 200px;
  max-height: 200px;
  border-radius: 4px;
  border: 1px solid #e4e7ed;
}

.pair-text {
  margin: 0;
  color: #606266;
  font-size: 13px;
  line-height: 1.6;
}

/* 哈希码样式 */
.hash-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.hash-item {
  display: flex;
  gap: 8px;
  align-items: center;
  font-size: 14px;
}

.hash-label {
  color: #909399;
  font-weight: 500;
  min-width: 100px;
}

.hash-value {
  font-family: 'Courier New', monospace;
  color: #303133;
  word-break: break-all;
}

.hash-codes {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  background-color: #f5f7fa;
  border-radius: 4px;
}
</style>
