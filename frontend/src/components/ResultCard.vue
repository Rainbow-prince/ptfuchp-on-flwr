<script setup lang="ts">
import { computed } from 'vue'
import type { RetrievalResultItem, RetrievalMode } from '../stores/retrieval'
import { Lock, Unlock, View, Hide } from '@element-plus/icons-vue'

// Props 定义
interface Props {
  result: RetrievalResultItem
  mode: RetrievalMode
}

const props = defineProps<Props>()

// Emits 定义
interface Emits {
  (e: 'viewDetail', result: RetrievalResultItem): void
}

const emit = defineEmits<Emits>()

// 计算相似度颜色
const similarityColor = computed(() => {
  const sim = props.result.similarity
  if (sim >= 0.8) return '#67c23a' // 绿色
  if (sim >= 0.6) return '#e6a23c' // 橙色
  return '#f56c6c' // 红色
})

// 计算相似度等级
const similarityLevel = computed(() => {
  const sim = props.result.similarity
  if (sim >= 0.8) return '高'
  if (sim >= 0.6) return '中'
  return '低'
})

// 敏感级别配置
const sensitivityConfig = computed(() => {
  const configs = {
    public: { label: '公开', color: '#67c23a', icon: View },
    internal: { label: '内部', color: '#e6a23c', icon: Lock },
    confidential: { label: '机密', color: '#f56c6c', icon: Hide }
  }
  return configs[props.result.sensitivity]
})

// 格式化标签显示
const formattedTags = computed(() => {
  return props.result.content.tags?.slice(0, 5) || []
})

// 查看详情
function handleViewDetail() {
  emit('viewDetail', props.result)
}
</script>

<template>
  <div
    class="result-card"
    :class="{
      authorized: result.isAccessible,
      unauthorized: !result.isAccessible,
      'own-hospital': result.isOwnHospital
    }"
  >
    <!-- 结果头部 -->
    <div class="result-header">
      <div class="hospital-info">
        <span class="hospital-name">{{ result.hospitalName }}</span>
        <el-tag
          v-if="result.isOwnHospital"
          type="success"
          size="small"
          effect="dark"
        >
          本院
        </el-tag>
        <el-tag
          v-else-if="result.isAccessible"
          type="primary"
          size="small"
        >
          已授权
        </el-tag>
        <!-- 敏感级别标签 -->
        <el-tag
          :style="{
            backgroundColor: sensitivityConfig.color + '20',
            borderColor: sensitivityConfig.color,
            color: sensitivityConfig.color
          }"
          size="small"
        >
          <el-icon style="margin-right: 2px; vertical-align: -2px">
            <component :is="sensitivityConfig.icon" />
          </el-icon>
          {{ sensitivityConfig.label }}
        </el-tag>
      </div>

      <div class="ranking-info">
        <span class="rank-badge">#{{ result.rank }}</span>
        <div class="similarity-info">
          <span
            class="similarity-value"
            :style="{ color: similarityColor }"
          >
            {{ (result.similarity * 100).toFixed(1) }}%
          </span>
          <span class="similarity-label">{{ similarityLevel }}相似</span>
        </div>
      </div>
    </div>

    <!-- 相似度进度条 -->
    <div class="similarity-bar-container">
      <div class="similarity-bar">
        <div
          class="similarity-fill"
          :style="{ width: `${result.similarity * 100}%`, backgroundColor: similarityColor }"
        ></div>
      </div>
    </div>

    <!-- 授权状态：显示完整内容 -->
    <div v-if="result.isAuthorized" class="result-content">
      <!-- 统一显示完整病例预览（图像 + 文本） -->
      <div class="case-preview-container">
        <!-- 左侧：图像预览 -->
        <div class="preview-image-section">
          <img :src="result.content.imageUrl" alt="医学影像" class="preview-image" />
        </div>

        <!-- 右侧：文本预览 -->
        <div class="preview-text-section">
          <div class="text-content">
            <pre class="report-text-preview">{{ result.content.text }}</pre>
          </div>
          <!-- 标签 -->
          <div v-if="formattedTags.length > 0" class="tags-container">
            <el-tag
              v-for="tag in formattedTags"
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

      <!-- 元数据 -->
      <div v-if="result.content.metadata" class="metadata">
        <div class="metadata-item">
          <span class="metadata-label">检查类型:</span>
          <span class="metadata-value">{{ result.content.metadata.modality }}</span>
        </div>
        <div class="metadata-item">
          <span class="metadata-label">检查部位:</span>
          <span class="metadata-value">{{ result.content.metadata.bodyPart }}</span>
        </div>
        <div class="metadata-item">
          <span class="metadata-label">检查日期:</span>
          <span class="metadata-value">{{ result.content.metadata.date }}</span>
        </div>
      </div>

      <!-- 操作按钮 -->
      <div v-if="result.isAccessible && result.isAuthorized" class="result-actions">
        <el-button type="primary" size="small" @click="handleViewDetail">
          <el-icon><View /></el-icon>
          查看详情
        </el-button>
      </div>
    </div>

    <!-- 未授权状态：仅显示占位信息 -->
    <div v-else class="result-placeholder">
      <el-icon class="lock-icon" :size="48">
        <Lock />
      </el-icon>
      <p class="placeholder-text">{{ result.accessReason }}</p>
      <div class="placeholder-stats">
        <p class="match-count">
          匹配 <strong>{{ result.stats.matchCount }}</strong> 条相关记录
        </p>
        <p class="total-records">
          该医院共有 <strong>{{ result.stats.totalRecords.toLocaleString() }}</strong> 条记录
        </p>
      </div>
      <el-button v-if="result.sensitivity !== 'public'" type="primary" text size="small">
        申请访问权限
      </el-button>
    </div>
  </div>
</template>

<script lang="ts">
import { Lock, Unlock, View, Hide } from '@element-plus/icons-vue'

export default {
  components: { Lock, Unlock, View, Hide }
}
</script>

<style scoped>
.result-card {
  border: 1px solid #e4e7ed;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
  transition: all 0.3s;
  background-color: #fff;
}

.result-card:hover {
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.1);
}

.result-card.authorized {
  border-left: 4px solid #67c23a;
}

.result-card.unauthorized {
  border-left: 4px solid #909399;
  background-color: #f5f7fa;
}

.result-card.own-hospital {
  border-left: 4px solid #409eff;
}

.result-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.hospital-info {
  display: flex;
  align-items: center;
  gap: 8px;
}

.hospital-name {
  font-weight: 600;
  font-size: 15px;
  color: #303133;
}

.ranking-info {
  display: flex;
  align-items: center;
  gap: 12px;
}

.rank-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  background-color: #f5f7fa;
  border-radius: 50%;
  font-size: 12px;
  font-weight: 600;
  color: #909399;
}

.similarity-info {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}

.similarity-value {
  font-size: 18px;
  font-weight: 700;
}

.similarity-label {
  font-size: 11px;
  color: #909399;
}

.similarity-bar-container {
  margin-bottom: 12px;
}

.similarity-bar {
  height: 4px;
  background-color: #e4e7ed;
  border-radius: 2px;
  overflow: hidden;
}

.similarity-fill {
  height: 100%;
  transition: width 0.6s ease;
}

.result-content {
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

/* 统一病例预览样式 */
.case-preview-container {
  display: flex;
  gap: 12px;
  margin-bottom: 12px;
}

.preview-image-section {
  flex-shrink: 0;
  width: 120px;
}

.preview-image {
  width: 100%;
  height: 120px;
  object-fit: cover;
  border-radius: 6px;
  border: 1px solid #e4e7ed;
}

.preview-text-section {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.preview-text-section .text-content {
  flex: 1;
  background-color: #f9fafb;
  border-radius: 6px;
  padding: 10px;
  margin-bottom: 8px;
}

.preview-text-section .tags-container {
  margin-top: 0;
}

.report-text-preview {
  margin: 0;
  white-space: pre-wrap;
  word-wrap: break-word;
  font-family: 'Microsoft YaHei', sans-serif;
  font-size: 12px;
  line-height: 1.6;
  color: #606266;
  max-height: 100px;
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 5;
  -webkit-box-orient: vertical;
}

/* 文本内容样式 */
.text-content {
  background-color: #f9fafb;
  border-radius: 6px;
  padding: 12px;
  margin-bottom: 12px;
}

.report-text {
  margin: 0;
  white-space: pre-wrap;
  word-wrap: break-word;
  font-family: 'Microsoft YaHei', sans-serif;
  font-size: 13px;
  line-height: 1.8;
  color: #606266;
}

.tags-container {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.tag-item {
  margin: 0;
}

/* 图像内容样式 */
.image-content {
  text-align: center;
  margin-bottom: 12px;
}

.image-content img {
  max-width: 100%;
  max-height: 300px;
  border-radius: 6px;
  border: 1px solid #e4e7ed;
}

/* 元数据样式 */
.metadata {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  padding-top: 12px;
  border-top: 1px dashed #e4e7ed;
}

.metadata-item {
  display: flex;
  gap: 4px;
  font-size: 12px;
}

.metadata-label {
  color: #909399;
}

.metadata-value {
  color: #606266;
  font-weight: 500;
}

/* 操作按钮样式 */
.result-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid #e4e7ed;
}

/* 占位内容样式（未授权） */
.result-placeholder {
  text-align: center;
  padding: 24px 16px;
  animation: fadeIn 0.3s ease;
}

.lock-icon {
  color: #c0c4cc;
  margin-bottom: 12px;
}

.placeholder-text {
  margin: 0 0 16px 0;
  color: #606266;
  font-size: 14px;
}

.placeholder-stats {
  margin-bottom: 16px;
}

.placeholder-stats p {
  margin: 4px 0;
  font-size: 13px;
  color: #909399;
}

.placeholder-stats strong {
  color: #409eff;
  font-size: 15px;
}

.match-count {
  margin-bottom: 8px !important;
}

.total-records {
  font-size: 12px !important;
}

/* 响应式：小屏幕时预览布局调整 */
@media (max-width: 480px) {
  .case-preview-container {
    flex-direction: column;
  }

  .preview-image-section {
    width: 100%;
    display: flex;
    justify-content: center;
  }

  .preview-image {
    width: 100px;
    height: 100px;
  }

  .report-text-preview {
    max-height: 80px;
    -webkit-line-clamp: 4;
  }
}
</style>
