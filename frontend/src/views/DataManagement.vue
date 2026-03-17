<script setup lang="ts">
import { ref, reactive, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Upload, Picture, Document, Link, InfoFilled, QuestionFilled } from '@element-plus/icons-vue'
import { useDataStore, type DataRecord, type PermissionLevel } from '../stores/data'
import { useUserStore } from '../stores/user'
import { HOSPITALS, getHospitalById } from '../constants/hospitals'
import DataDetail from '../components/DataDetail.vue'

const dataStore = useDataStore()
const userStore = useUserStore()

// ==================== 状态管理 ====================

// 当前激活的标签页
const activeTab = ref<'upload' | 'list' | 'pair'>('upload')

// 上传模式标签
const uploadMode = ref<'paired' | 'image' | 'text'>('paired')

// 上传表单数据
const uploadForm = reactive({
  // 图文对上传
  paired: {
    imageData: '',
    textData: '',
    sensitivity: 'internal' as PermissionLevel,
    departmentId: '',
    metadata: {
      modality: '',
      bodyPart: '',
      examDate: '',
      tags: [] as string[]
    }
  },
  // 仅图像上传
  image: {
    imageData: '',
    sensitivity: 'internal' as PermissionLevel,
    departmentId: '',
    metadata: {
      modality: 'CT',
      bodyPart: '',
      examDate: '',
      tags: [] as string[]
    },
    pairWithId: ''
  },
  // 仅文本上传
  text: {
    textData: '',
    sensitivity: 'internal' as PermissionLevel,
    departmentId: '',
    metadata: {
      tags: [] as string[]
    },
    pairWithId: ''
  }
})

// 临时上传的图像数据
const tempImageData = ref<string>('')

// 数据列表状态
const listLoading = ref(false)
const searchKeyword = ref('')

// 配对管理状态
const pairImageId = ref<string>('')
const pairTextId = ref<string>('')

// 详情对话框
const detailDialogVisible = ref(false)
const selectedRecord = ref<DataRecord | null>(null)

// ==================== 科室选项 ====================

const departmentOptions = [
  { label: '放射科', value: 'radiology' },
  { label: '病理科', value: 'pathology' },
  { label: '超声科', value: 'ultrasound' },
  { label: '核医学科', value: 'nuclear' },
  { label: '检验科', value: 'laboratory' },
  { label: '急诊科', value: 'emergency' },
  { label: '其他', value: 'other' }
]

// ==================== 影像模态选项 ====================

const modalityOptions = [
  { label: 'CT', value: 'CT' },
  { label: 'MRI', value: 'MRI' },
  { label: 'X-Ray', value: 'X-Ray' },
  { label: 'Ultrasound', value: 'Ultrasound' },
  { label: 'PET', value: 'PET' },
  { label: '其他', value: 'Other' }
]

// ==================== 身体部位选项 ====================

const bodyPartOptions = [
  { label: '头部', value: 'head' },
  { label: '颈部', value: 'neck' },
  { label: '胸部', value: 'chest' },
  { label: '腹部', value: 'abdomen' },
  { label: '脊柱', value: 'spine' },
  { label: '骨骼', value: 'bone' },
  { label: '心脏', value: 'heart' },
  { label: '其他', value: 'other' }
]

// ==================== 计算属性 ====================

/**
 * 过滤后的数据列表
 */
const filteredRecords = computed(() => {
  if (!searchKeyword.value.trim()) {
    return dataStore.userRecords
  }
  const keyword = searchKeyword.value.toLowerCase()
  return dataStore.userRecords.filter(record => {
    return record.id.toLowerCase().includes(keyword) ||
           record.departmentId?.toLowerCase().includes(keyword)
  })
})

/**
 * 按类型分组统计
 */
const typeStats = computed(() => {
  const stats = { paired: 0, image: 0, text: 0 }
  dataStore.userRecords.forEach(record => {
    if (record.imageData && record.textData) {
      stats.paired++
    } else if (record.imageData) {
      stats.image++
    } else if (record.textData) {
      stats.text++
    }
  })
  return stats
})

// ==================== 图像上传处理 ====================

/**
 * 处理图像选择
 */
function handleImageSelect(file: any) {
  const reader = new FileReader()
  reader.onload = (e) => {
    tempImageData.value = e.target?.result as string
  }
  reader.readAsDataURL(file.raw)
}

/**
 * 移除上传的图像
 */
function removeUploadImage() {
  tempImageData.value = ''
}

// ==================== 上传操作 ====================

/**
 * 上传图文对
 */
async function handleUploadPaired() {
  // 验证表单
  if (!tempImageData.value) {
    ElMessage.warning('请上传图像')
    return
  }
  if (!uploadForm.paired.textData.trim()) {
    ElMessage.warning('请输入文本内容')
    return
  }

  try {
    const record = await dataStore.uploadPairedData({
      imageData: tempImageData.value,
      textData: uploadForm.paired.textData,
      sensitivity: uploadForm.paired.sensitivity,
      departmentId: uploadForm.paired.departmentId || undefined,
      metadata: {
        modality: uploadForm.paired.metadata.modality || undefined,
        bodyPart: uploadForm.paired.metadata.bodyPart || undefined,
        examDate: uploadForm.paired.metadata.examDate || undefined,
        tags: uploadForm.paired.metadata.tags.length > 0 ? uploadForm.paired.metadata.tags : undefined
      }
    })

    ElMessage.success('上传成功')

    // 清空表单
    resetPairedForm()

    // 切换到列表页
    activeTab.value = 'list'
  } catch (error) {
    ElMessage.error('上传失败，请重试')
  }
}

/**
 * 上传仅图像
 */
async function handleUploadImage() {
  // 验证表单
  if (!tempImageData.value) {
    ElMessage.warning('请上传图像')
    return
  }

  try {
    const record = await dataStore.uploadImageData({
      imageData: tempImageData.value,
      sensitivity: uploadForm.image.sensitivity,
      departmentId: uploadForm.image.departmentId || undefined,
      metadata: {
        modality: uploadForm.image.metadata.modality || undefined,
        bodyPart: uploadForm.image.metadata.bodyPart || undefined,
        examDate: uploadForm.image.metadata.examDate || undefined,
        tags: uploadForm.image.metadata.tags.length > 0 ? uploadForm.image.metadata.tags : undefined
      },
      pairWithId: uploadForm.image.pairWithId || undefined
    })

    if (uploadForm.image.pairWithId) {
      ElMessage.success('上传并配对成功')
    } else {
      ElMessage.success('上传成功')
    }

    // 清空表单
    resetImageForm()

    // 切换到列表页
    activeTab.value = 'list'
  } catch (error) {
    ElMessage.error('上传失败，请重试')
  }
}

/**
 * 上传仅文本
 */
async function handleUploadText() {
  // 验证表单
  if (!uploadForm.text.textData.trim()) {
    ElMessage.warning('请输入文本内容')
    return
  }

  try {
    const record = await dataStore.uploadTextData({
      textData: uploadForm.text.textData,
      sensitivity: uploadForm.text.sensitivity,
      departmentId: uploadForm.text.departmentId || undefined,
      metadata: {
        tags: uploadForm.text.metadata.tags.length > 0 ? uploadForm.text.metadata.tags : undefined
      },
      pairWithId: uploadForm.text.pairWithId || undefined
    })

    if (uploadForm.text.pairWithId) {
      ElMessage.success('上传并配对成功')
    } else {
      ElMessage.success('上传成功')
    }

    // 清空表单
    resetTextForm()

    // 切换到列表页
    activeTab.value = 'list'
  } catch (error) {
    ElMessage.error('上传失败，请重试')
  }
}

// ==================== 表单重置 ====================

function resetPairedForm() {
  tempImageData.value = ''
  uploadForm.paired.textData = ''
  uploadForm.paired.sensitivity = 'internal'
  uploadForm.paired.departmentId = ''
  uploadForm.paired.metadata.modality = ''
  uploadForm.paired.metadata.bodyPart = ''
  uploadForm.paired.metadata.examDate = ''
  uploadForm.paired.metadata.tags = []
}

function resetImageForm() {
  tempImageData.value = ''
  uploadForm.image.sensitivity = 'internal'
  uploadForm.image.departmentId = ''
  uploadForm.image.metadata.modality = 'CT'
  uploadForm.image.metadata.bodyPart = ''
  uploadForm.image.metadata.examDate = ''
  uploadForm.image.metadata.tags = []
  uploadForm.image.pairWithId = ''
}

function resetTextForm() {
  uploadForm.text.textData = ''
  uploadForm.text.sensitivity = 'internal'
  uploadForm.text.departmentId = ''
  uploadForm.text.metadata.tags = []
  uploadForm.text.pairWithId = ''
}

// ==================== 数据列表操作 ====================

/**
 * 查看详情
 */
function viewDetail(record: DataRecord) {
  selectedRecord.value = record
  detailDialogVisible.value = true
}

/**
 * 删除记录
 */
function handleDelete(record: DataRecord) {
  if (!dataStore.canDelete(record)) {
    ElMessage.warning('您没有删除此数据的权限')
    return
  }

  ElMessageBox.confirm(
    '确定要删除此数据吗？删除后无法恢复。',
    '确认删除',
    {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    }
  )
    .then(() => {
      const success = dataStore.deleteRecord(record.id)
      if (success) {
        ElMessage.success('删除成功')
      } else {
        ElMessage.error('删除失败')
      }
    })
    .catch(() => {
      // 用户取消
    })
}

/**
 * 获取数据类型标签
 */
function getRecordType(record: DataRecord): string {
  if (record.imageData && record.textData) return '图文对'
  if (record.imageData) return '图像'
  if (record.textData) return '文本'
  return '未知'
}

/**
 * 获取数据类型标签类型
 */
function getRecordTypeTagType(record: DataRecord): '' | 'success' | 'info' | 'warning' {
  if (record.imageData && record.textData) return ''
  if (record.imageData) return 'success'
  if (record.textData) return 'info'
  return 'warning'
}

/**
 * 获取敏感级别标签类型
 */
function getSensitivityType(sensitivity: PermissionLevel): 'success' | 'warning' | 'danger' {
  const types: Record<PermissionLevel, 'success' | 'warning' | 'danger'> = {
    public: 'success',
    internal: 'warning',
    confidential: 'danger'
  }
  return types[sensitivity]
}

/**
 * 获取敏感级别显示文本
 */
function getSensitivityLabel(sensitivity: PermissionLevel): string {
  const labels: Record<PermissionLevel, string> = {
    public: '公开',
    internal: '内部',
    confidential: '机密'
  }
  return labels[sensitivity]
}

// ==================== 配对操作 ====================

/**
 * 建立配对
 */
async function handleEstablishPairing() {
  if (!pairImageId.value || !pairTextId.value) {
    ElMessage.warning('请选择要配对的图像和文本')
    return
  }

  const imageRecord = dataStore.userRecords.find(r => r.id === pairImageId.value)
  const textRecord = dataStore.userRecords.find(r => r.id === pairTextId.value)

  // 验证是否为同一医院
  if (imageRecord && textRecord && imageRecord.hospitalId !== textRecord.hospitalId) {
    ElMessage.warning('只能配对同一医院的数据')
    return
  }

  const success = await dataStore.establishPairing(pairImageId.value, pairTextId.value)

  if (success) {
    ElMessage.success('配对成功')
    pairImageId.value = ''
    pairTextId.value = ''
  } else {
    ElMessage.error('配对失败，请检查选择是否正确')
  }
}

/**
 * 取消配对
 */
async function handleCancelPairing(record: DataRecord) {
  if (!record.pairedWith) return

  ElMessageBox.confirm(
    '确定要取消配对吗？',
    '确认取消',
    {
      confirmButtonText: '确定',
      cancelButtonText: '取消',
      type: 'warning'
    }
  )
    .then(() => {
      const pairedRecord = dataStore.localRecords.find(r => r.id === record.pairedWith)
      const currentRecord = dataStore.localRecords.find(r => r.id === record.id)

      if (currentRecord) {
        currentRecord.pairedWith = undefined
        currentRecord.lastModified = new Date().toISOString()
      }
      if (pairedRecord) {
        pairedRecord.pairedWith = undefined
        pairedRecord.lastModified = new Date().toISOString()
      }

      dataStore.saveToLocalStorage()
      ElMessage.success('已取消配对')
    })
    .catch(() => {
      // 用户取消
    })
}
</script>

<template>
  <div class="data-management-page">
    <!-- 页面标题 -->
    <div class="page-header">
      <h2>数据管理</h2>
      <p class="description">上传、管理和查看医疗数据。支持图像、文本及图文对上传。</p>
    </div>

    <!-- 说明卡片 -->
    <el-card class="info-card" shadow="never">
      <div class="info-content">
        <el-icon class="info-icon" color="#409eff"><InfoFilled /></el-icon>
        <div class="info-text">
          <p><strong>权限说明：</strong></p>
          <ul>
            <li v-if="userStore.isCrossPlatformAdmin">跨平台授权管理员：只能查看公开数据</li>
            <li v-if="userStore.isHospitalAdmin">医院管理员：可以查看、上传和删除本院所有数据</li>
            <li v-if="userStore.isHospitalUser">医院用户：可以查看和上传本院数据，不能删除</li>
            <li>科室字段仅作为元数据记录，不影响数据访问权限</li>
          </ul>
        </div>
      </div>
    </el-card>

    <!-- 主标签页 -->
    <el-card shadow="never">
      <el-tabs v-model="activeTab">
        <!-- 上传标签页 -->
        <el-tab-pane label="数据上传" name="upload">
          <div class="upload-container">
            <!-- 上传模式切换 -->
            <el-radio-group v-model="uploadMode" class="upload-mode-selector">
              <el-radio-button value="paired">
                <el-icon><Link /></el-icon>
                图文对上传
              </el-radio-button>
              <el-radio-button value="image">
                <el-icon><Picture /></el-icon>
                仅图像上传
              </el-radio-button>
              <el-radio-button value="text">
                <el-icon><Document /></el-icon>
                仅文本上传
              </el-radio-button>
            </el-radio-group>

            <!-- 图文对上传面板 -->
            <div v-if="uploadMode === 'paired'" class="upload-panel">
              <h3>上传图文对</h3>

              <!-- 图像上传区域 -->
              <div class="form-section">
                <label class="form-label">医学影像 *</label>
                <el-upload
                  class="image-uploader"
                  drag
                  :auto-upload="false"
                  :show-file-list="false"
                  :on-change="handleImageSelect"
                  accept="image/*"
                >
                  <img v-if="tempImageData" :src="tempImageData" class="uploaded-image" />
                  <div v-else class="upload-placeholder">
                    <el-icon class="upload-icon"><Upload /></el-icon>
                    <p>拖拽图像到此处或点击上传</p>
                    <p class="upload-hint">支持 JPG、PNG、DICOM 格式</p>
                  </div>
                </el-upload>
                <el-button
                  v-if="tempImageData"
                  type="danger"
                  text
                  size="small"
                  @click="removeUploadImage"
                >
                  移除图像
                </el-button>
              </div>

              <!-- 文本输入区域 -->
              <div class="form-section">
                <label class="form-label">检查报告/诊断描述 *</label>
                <el-input
                  v-model="uploadForm.paired.textData"
                  type="textarea"
                  placeholder="请输入检查报告或诊断描述..."
                  :rows="6"
                  maxlength="5000"
                  show-word-limit
                />
              </div>

              <!-- 元数据表单 -->
              <div class="form-section">
                <label class="form-label">元数据信息</label>
                <div class="metadata-form">
                  <el-form-item label="敏感级别">
                    <el-radio-group v-model="uploadForm.paired.sensitivity">
                      <el-radio label="public">公开</el-radio>
                      <el-radio label="internal">内部</el-radio>
                      <el-radio label="confidential">机密</el-radio>
                    </el-radio-group>
                  </el-form-item>

                  <el-form-item label="所属科室">
                    <el-select v-model="uploadForm.paired.departmentId" placeholder="请选择科室">
                      <el-option
                        v-for="dept in departmentOptions"
                        :key="dept.value"
                        :label="dept.label"
                        :value="dept.value"
                      />
                    </el-select>
                  </el-form-item>

                  <el-form-item label="影像类型">
                    <el-select v-model="uploadForm.paired.metadata.modality" placeholder="请选择">
                      <el-option
                        v-for="modality in modalityOptions"
                        :key="modality.value"
                        :label="modality.label"
                        :value="modality.value"
                      />
                    </el-select>
                  </el-form-item>

                  <el-form-item label="检查部位">
                    <el-select v-model="uploadForm.paired.metadata.bodyPart" placeholder="请选择">
                      <el-option
                        v-for="part in bodyPartOptions"
                        :key="part.value"
                        :label="part.label"
                        :value="part.value"
                      />
                    </el-select>
                  </el-form-item>

                  <el-form-item label="检查日期">
                    <el-date-picker
                      v-model="uploadForm.paired.metadata.examDate"
                      type="date"
                      placeholder="选择日期"
                      value-format="YYYY-MM-DD"
                    />
                  </el-form-item>
                </div>
              </div>

              <!-- 上传按钮 -->
              <div class="form-actions">
                <el-button type="primary" :loading="dataStore.uploading" @click="handleUploadPaired">
                  上传图文对
                </el-button>
                <el-button @click="resetPairedForm">重置</el-button>
              </div>
            </div>

            <!-- 仅图像上传面板 -->
            <div v-else-if="uploadMode === 'image'" class="upload-panel">
              <h3>上传仅图像</h3>

              <!-- 图像上传区域 -->
              <div class="form-section">
                <label class="form-label">医学影像 *</label>
                <el-upload
                  class="image-uploader"
                  drag
                  :auto-upload="false"
                  :show-file-list="false"
                  :on-change="handleImageSelect"
                  accept="image/*"
                >
                  <img v-if="tempImageData" :src="tempImageData" class="uploaded-image" />
                  <div v-else class="upload-placeholder">
                    <el-icon class="upload-icon"><Upload /></el-icon>
                    <p>拖拽图像到此处或点击上传</p>
                  </div>
                </el-upload>
                <el-button
                  v-if="tempImageData"
                  type="danger"
                  text
                  size="small"
                  @click="removeUploadImage"
                >
                  移除图像
                </el-button>
              </div>

              <!-- 元数据表单 -->
              <div class="form-section">
                <label class="form-label">元数据信息</label>
                <div class="metadata-form">
                  <el-form-item label="敏感级别">
                    <el-radio-group v-model="uploadForm.image.sensitivity">
                      <el-radio label="public">公开</el-radio>
                      <el-radio label="internal">内部</el-radio>
                      <el-radio label="confidential">机密</el-radio>
                    </el-radio-group>
                  </el-form-item>

                  <el-form-item label="所属科室">
                    <el-select v-model="uploadForm.image.departmentId" placeholder="请选择科室">
                      <el-option
                        v-for="dept in departmentOptions"
                        :key="dept.value"
                        :label="dept.label"
                        :value="dept.value"
                      />
                    </el-select>
                  </el-form-item>

                  <el-form-item label="影像类型">
                    <el-select v-model="uploadForm.image.metadata.modality" placeholder="请选择">
                      <el-option
                        v-for="modality in modalityOptions"
                        :key="modality.value"
                        :label="modality.label"
                        :value="modality.value"
                      />
                    </el-select>
                  </el-form-item>

                  <el-form-item label="检查部位">
                    <el-select v-model="uploadForm.image.metadata.bodyPart" placeholder="请选择">
                      <el-option
                        v-for="part in bodyPartOptions"
                        :key="part.value"
                        :label="part.label"
                        :value="part.value"
                      />
                    </el-select>
                  </el-form-item>

                  <el-form-item label="检查日期">
                    <el-date-picker
                      v-model="uploadForm.image.metadata.examDate"
                      type="date"
                      placeholder="选择日期"
                      value-format="YYYY-MM-DD"
                    />
                  </el-form-item>
                </div>
              </div>

              <!-- 上传按钮 -->
              <div class="form-actions">
                <el-button type="primary" :loading="dataStore.uploading" @click="handleUploadImage">
                  上传图像
                </el-button>
                <el-button @click="resetImageForm">重置</el-button>
              </div>
            </div>

            <!-- 仅文本上传面板 -->
            <div v-else-if="uploadMode === 'text'" class="upload-panel">
              <h3>上传仅文本</h3>

              <!-- 文本输入区域 -->
              <div class="form-section">
                <label class="form-label">检查报告/诊断描述 *</label>
                <el-input
                  v-model="uploadForm.text.textData"
                  type="textarea"
                  placeholder="请输入检查报告或诊断描述..."
                  :rows="10"
                  maxlength="5000"
                  show-word-limit
                />
              </div>

              <!-- 元数据表单 -->
              <div class="form-section">
                <label class="form-label">元数据信息</label>
                <div class="metadata-form">
                  <el-form-item label="敏感级别">
                    <el-radio-group v-model="uploadForm.text.sensitivity">
                      <el-radio label="public">公开</el-radio>
                      <el-radio label="internal">内部</el-radio>
                      <el-radio label="confidential">机密</el-radio>
                    </el-radio-group>
                  </el-form-item>

                  <el-form-item label="所属科室">
                    <el-select v-model="uploadForm.text.departmentId" placeholder="请选择科室">
                      <el-option
                        v-for="dept in departmentOptions"
                        :key="dept.value"
                        :label="dept.label"
                        :value="dept.value"
                      />
                    </el-select>
                  </el-form-item>
                </div>
              </div>

              <!-- 上传按钮 -->
              <div class="form-actions">
                <el-button type="primary" :loading="dataStore.uploading" @click="handleUploadText">
                  上传文本
                </el-button>
                <el-button @click="resetTextForm">重置</el-button>
              </div>
            </div>
          </div>
        </el-tab-pane>

        <!-- 数据列表标签页 -->
        <el-tab-pane name="list">
          <template #label>
            <span>数据列表</span>
            <el-badge v-if="dataStore.userRecords.length > 0" :value="dataStore.userRecords.length" class="tab-badge" />
          </template>

          <!-- 统计信息 -->
          <div class="list-stats">
            <div class="stat-item">
              <span class="stat-label">图文对</span>
              <span class="stat-value">{{ typeStats.paired }}</span>
            </div>
            <div class="stat-item">
              <span class="stat-label">图像</span>
              <span class="stat-value">{{ typeStats.image }}</span>
            </div>
            <div class="stat-item">
              <span class="stat-label">文本</span>
              <span class="stat-value">{{ typeStats.text }}</span>
            </div>
          </div>

          <!-- 搜索框 -->
          <div class="list-search">
            <el-input
              v-model="searchKeyword"
              placeholder="搜索记录ID或科室..."
              prefix-icon="Search"
              clearable
              style="max-width: 400px"
            />
          </div>

          <!-- 数据表格 -->
          <el-table :data="filteredRecords" stripe v-loading="listLoading">
            <el-table-column prop="id" label="记录ID" width="200" />
            <el-table-column label="类型" width="100">
              <template #default="{ row }">
                <el-tag :type="getRecordTypeTagType(row)" size="small">
                  {{ getRecordType(row) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="uploadTime" label="上传时间" width="170">
              <template #default="{ row }">
                {{ new Date(row.uploadTime).toLocaleString('zh-CN') }}
              </template>
            </el-table-column>
            <el-table-column label="敏感级别" width="100">
              <template #default="{ row }">
                <el-tag :type="getSensitivityType(row.sensitivity)" size="small">
                  {{ getSensitivityLabel(row.sensitivity) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="departmentId" label="科室" width="100">
              <template #default="{ row }">
                {{ departmentOptions.find(d => d.value === row.departmentId)?.label || '-' }}
              </template>
            </el-table-column>
            <el-table-column label="配对状态" width="100">
              <template #default="{ row }">
                <!-- 图文对：同时有图像和文本 -->
                <el-tag v-if="row.imageData && row.textData" type="primary" size="small">完整病例</el-tag>
                <!-- 手动配对：有 pairedWith 字段 -->
                <el-tag v-else-if="row.pairedWith" type="success" size="small">已配对</el-tag>
                <!-- 未配对：单模态记录 -->
                <el-tag v-else type="info" size="small">未配对</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="200" fixed="right">
              <template #default="{ row }">
                <el-button size="small" @click="viewDetail(row)">
                  查看详情
                </el-button>
                <el-button
                  v-if="row.pairedWith"
                  size="small"
                  type="warning"
                  @click="handleCancelPairing(row)"
                >
                  取消配对
                </el-button>
                <el-button
                  v-if="dataStore.canDelete(row)"
                  size="small"
                  type="danger"
                  @click="handleDelete(row)"
                >
                  删除
                </el-button>
              </template>
            </el-table-column>
          </el-table>

          <!-- 空状态 -->
          <el-empty
            v-if="filteredRecords.length === 0"
            description="暂无数据，请先上传数据"
          />
        </el-tab-pane>

        <!-- 配对管理标签页 -->
        <el-tab-pane name="pair">
          <template #label>
            <span>配对管理</span>
            <el-badge
              v-if="dataStore.unpairedImages.length > 0 || dataStore.unpairedTexts.length > 0"
              :value="dataStore.unpairedImages.length + dataStore.unpairedTexts.length"
              class="tab-badge"
            />
          </template>

          <div class="pairing-container">
            <div class="pairing-header">
              <h3>图文配对</h3>
              <!-- 配对状态说明按钮 -->
              <el-popover
                placement="right"
                :width="400"
                trigger="click"
              >
                <template #reference>
                  <el-button
                    class="pairing-help-btn"
                    circle
                  >
                    <el-icon :size="20"><QuestionFilled /></el-icon>
                  </el-button>
                </template>
                <div class="pairing-status-popover">
                  <h4 class="popover-title">配对状态说明</h4>
                  <div class="status-list">
                    <div class="status-item-pop">
                      <div class="status-header">
                        <el-tag type="primary" size="small">完整病例</el-tag>
                      </div>
                      <div class="status-body">
                        <div class="status-name">图文对（完整病例）</div>
                        <div class="status-desc">同时上传图像和文本的记录，本身就是完整的病例，无需配对</div>
                      </div>
                    </div>
                    <div class="status-item-pop">
                      <div class="status-header">
                        <el-tag type="success" size="small">已配对</el-tag>
                      </div>
                      <div class="status-body">
                        <div class="status-name">手动配对</div>
                        <div class="status-desc">原本独立的图像或文本记录，通过配对操作关联在一起</div>
                      </div>
                    </div>
                    <div class="status-item-pop">
                      <div class="status-header">
                        <el-tag type="info" size="small">未配对</el-tag>
                      </div>
                      <div class="status-body">
                        <div class="status-name">单模态记录</div>
                        <div class="status-desc">只有图像或只有文本的记录，可以参与配对操作</div>
                      </div>
                    </div>
                  </div>
                </div>
              </el-popover>
            </div>
            <p class="pairing-hint">将已上传的图像和文本进行配对，创建图文对记录</p>

            <!-- 配对表单 -->
            <div class="pairing-form">
              <div class="pairing-field">
                <label class="form-label">选择图像记录</label>
                <el-select
                  v-model="pairImageId"
                  placeholder="请选择未配对的图像"
                  filterable
                  style="width: 100%"
                >
                  <el-option
                    v-for="record in dataStore.unpairedImages"
                    :key="record.id"
                    :label="`${record.id.substring(0, 20)}... - ${record.metadata?.modality || '未知类型'}`"
                    :value="record.id"
                  >
                    <div class="pairing-option">
                      <span class="option-id">{{ record.id.substring(0, 20) }}...</span>
                      <span class="option-meta">{{ record.metadata?.modality || '未知' }}</span>
                      <span class="option-date">{{ record.metadata?.examDate || '无日期' }}</span>
                    </div>
                  </el-option>
                </el-select>
                <p v-if="pairImageId" class="selected-preview">
                  已选择: {{ pairImageId }}
                </p>
              </div>

              <div class="pairing-field">
                <label class="form-label">选择文本记录</label>
                <el-select
                  v-model="pairTextId"
                  placeholder="请选择未配对的文本"
                  filterable
                  style="width: 100%"
                >
                  <el-option
                    v-for="record in dataStore.unpairedTexts"
                    :key="record.id"
                    :label="`${record.id.substring(0, 20)}... - ${record.textData?.substring(0, 30) || '无内容'}`"
                    :value="record.id"
                  >
                    <div class="pairing-option">
                      <span class="option-id">{{ record.id.substring(0, 20) }}...</span>
                      <span class="option-text">{{ record.textData?.substring(0, 30) || '无内容' }}...</span>
                    </div>
                  </el-option>
                </el-select>
                <p v-if="pairTextId" class="selected-preview">
                  已选择: {{ pairTextId }}
                </p>
              </div>

              <div class="pairing-actions">
                <el-button
                  type="primary"
                  :disabled="!pairImageId || !pairTextId"
                  @click="handleEstablishPairing"
                >
                  建立配对
                </el-button>
                <el-button @click="() => { pairImageId = ''; pairTextId = '' }">
                  清空选择
                </el-button>
              </div>
            </div>

            <!-- 未配对记录列表 -->
            <div class="unpaired-section">
              <h4>未配对记录</h4>

              <el-tabs>
                <el-tab-pane :label="`未配对图像 (${dataStore.unpairedImages.length})`">
                  <el-table :data="dataStore.unpairedImages" max-height="300">
                    <el-table-column prop="id" label="记录ID" width="200" />
                    <el-table-column label="影像类型" width="120">
                      <template #default="{ row }">
                        {{ row.metadata?.modality || '-' }}
                      </template>
                    </el-table-column>
                    <el-table-column label="检查部位" width="120">
                      <template #default="{ row }">
                        {{ row.metadata?.bodyPart || '-' }}
                      </template>
                    </el-table-column>
                    <el-table-column prop="uploadTime" label="上传时间" width="170">
                      <template #default="{ row }">
                        {{ new Date(row.uploadTime).toLocaleString('zh-CN') }}
                      </template>
                    </el-table-column>
                  </el-table>
                </el-tab-pane>

                <el-tab-pane :label="`未配对文本 (${dataStore.unpairedTexts.length})`">
                  <el-table :data="dataStore.unpairedTexts" max-height="300">
                    <el-table-column prop="id" label="记录ID" width="200" />
                    <el-table-column label="文本预览" min-width="300">
                      <template #default="{ row }">
                        {{ row.textData?.substring(0, 100) || '-' }}...
                      </template>
                    </el-table-column>
                    <el-table-column prop="uploadTime" label="上传时间" width="170">
                      <template #default="{ row }">
                        {{ new Date(row.uploadTime).toLocaleString('zh-CN') }}
                      </template>
                    </el-table-column>
                  </el-table>
                </el-tab-pane>
              </el-tabs>
            </div>
          </div>
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <!-- 数据详情对话框 -->
    <DataDetail
      v-model:visible="detailDialogVisible"
      :record="selectedRecord"
    />
  </div>
</template>

<style scoped>
.data-management-page {
  max-width: 1400px;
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

.tab-badge {
  margin-left: 8px;
}

/* 上传容器 */
.upload-container {
  padding: 20px 0;
}

.upload-mode-selector {
  margin-bottom: 24px;
  display: flex;
  gap: 8px;
}

.upload-mode-selector .el-radio-button {
  display: flex;
  align-items: center;
  gap: 4px;
}

.upload-panel {
  max-width: 800px;
  margin: 0 auto;
}

.upload-panel h3 {
  margin: 0 0 20px 0;
  color: #303133;
  font-size: 18px;
}

/* 表单区域 */
.form-section {
  margin-bottom: 24px;
}

.form-label {
  display: block;
  margin-bottom: 8px;
  font-weight: 500;
  color: #303133;
}

/* 图像上传器 */
.image-uploader {
  width: 100%;
}

.uploaded-image {
  max-width: 100%;
  max-height: 300px;
  display: block;
  margin: 0 auto;
}

.upload-placeholder {
  padding: 40px 20px;
  text-align: center;
}

.upload-icon {
  font-size: 48px;
  color: #409eff;
  margin-bottom: 12px;
}

.upload-placeholder p {
  margin: 4px 0;
}

.upload-hint {
  font-size: 12px;
  color: #909399;
}

/* 元数据表单 */
.metadata-form {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
}

.metadata-form .el-form-item {
  margin-bottom: 0;
}

/* 表单操作 */
.form-actions {
  display: flex;
  gap: 12px;
  padding-top: 16px;
  border-top: 1px solid #ebeef5;
}

/* 数据列表 */
.list-stats {
  display: flex;
  gap: 24px;
  padding: 16px;
  background-color: #f5f7fa;
  border-radius: 4px;
  margin-bottom: 16px;
}

.stat-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.stat-label {
  font-size: 12px;
  color: #909399;
}

.stat-value {
  font-size: 24px;
  font-weight: 600;
  color: #409eff;
}

.list-search {
  margin-bottom: 16px;
}

/* 配对管理 */
.pairing-container {
  padding: 20px 0;
}

.pairing-container h3 {
  margin: 0 0 8px 0;
  color: #303133;
}

.pairing-hint {
  margin: 0 0 24px 0;
  color: #909399;
  font-size: 14px;
}

/* 配对页面头部 */
.pairing-header {
  display: flex;
  align-items: center;
  gap: 12px;
}

.pairing-header h3 {
  margin: 0;
}

.pairing-help-btn {
  flex-shrink: 0;
  width: 32px;
  height: 32px;
  padding: 0;
  color: #909399;
  border-color: #e4e7ed;
}

.pairing-help-btn:hover {
  color: #409eff;
  border-color: #409eff;
  background-color: #ecf5ff;
}

/* 配对状态说明弹窗 */
.pairing-status-popover {
  padding: 8px 0;
}

.popover-title {
  margin: 0 0 12px 0;
  padding-bottom: 8px;
  border-bottom: 1px solid #e4e7ed;
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

.status-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.status-item-pop {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.status-header {
  flex-shrink: 0;
}

.status-body {
  padding-left: 4px;
}

.status-name {
  font-weight: 500;
  color: #303133;
  font-size: 13px;
  margin-bottom: 2px;
}

.status-item-pop .status-desc {
  color: #909399;
  font-size: 12px;
  line-height: 1.5;
}

.pairing-form {
  max-width: 600px;
  margin: 0 auto 32px;
  padding: 20px;
  background-color: #f5f7fa;
  border-radius: 4px;
}

.pairing-field {
  margin-bottom: 20px;
}

.pairing-option {
  display: flex;
  gap: 12px;
  align-items: center;
}

.option-id {
  font-family: monospace;
  color: #606266;
}

.option-meta {
  color: #409eff;
}

.option-text {
  color: #606266;
  max-width: 300px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.option-date {
  color: #909399;
  font-size: 12px;
}

.selected-preview {
  margin: 8px 0 0 0;
  padding: 8px 12px;
  background-color: #e8f4ff;
  border-radius: 4px;
  font-family: monospace;
  font-size: 12px;
  color: #409eff;
}

.pairing-actions {
  display: flex;
  gap: 12px;
  justify-content: center;
  padding-top: 16px;
  border-top: 1px solid #dcdfe6;
}

.unpaired-section {
  margin-top: 32px;
}

.unpaired-section h4 {
  margin: 0 0 16px 0;
  color: #303133;
}
</style>
