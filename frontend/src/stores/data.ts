import { ref, computed } from 'vue'
import { defineStore } from 'pinia'
import { useUserStore, type PermissionLevel } from './user'
import type { Hospital } from '../constants/hospitals'

/**
 * 数据记录接口
 */
export interface DataRecord {
  id: string                    // 唯一标识
  hospitalId: string           // 所属医院（必填）
  departmentId?: string        // 所属科室（元信息，不影响权限）
  uploaderId: string           // 上传用户ID
  uploadTime: string           // 上传时间
  lastModified: string         // 最后修改时间

  // 数据内容
  imageData?: string           // Base64 图像（可选）
  textData?: string            // 文本内容（可选）
  sensitivity: PermissionLevel  // 敏感级别

  // 配对信息
  pairedWith?: string          // 配对的记录ID（用于后续图文配对）

  // 元数据
  metadata?: {
    modality?: string          // CT/MRI/X-Ray
    bodyPart?: string          // 部位
    examDate?: string          // 检查日期
    tags?: string[]            // 标签
  }

  // 状态
  isProcessed: boolean         // 是否已生成哈希码
  hashCodes?: {
    imageHash?: string         // 图像哈希码（管理员可见）
    textHash?: string          // 文本哈希码（管理员可见）
  }
}

/**
 * 上传数据类型
 */
export type UploadDataType = 'paired' | 'image' | 'text'

/**
 * 图文对上传数据
 */
export interface PairedUploadData {
  imageData: string
  textData: string
  sensitivity: PermissionLevel
  departmentId?: string
  metadata?: {
    modality?: string
    bodyPart?: string
    examDate?: string
    tags?: string[]
  }
}

/**
 * 仅图像上传数据
 */
export interface ImageUploadData {
  imageData: string
  sensitivity: PermissionLevel
  departmentId?: string
  metadata: {
    modality?: string
    bodyPart?: string
    examDate?: string
    tags?: string[]
  }
  pairWithId?: string  // 用于配对的记录ID
}

/**
 * 仅文本上传数据
 */
export interface TextUploadData {
  textData: string
  sensitivity: PermissionLevel
  departmentId?: string
  metadata?: {
    tags?: string[]
  }
  pairWithId?: string  // 用于配对的记录ID
}

export const useDataStore = defineStore('data', () => {
  const userStore = useUserStore()

  // 本地上传的数据（模拟数据库）
  const localRecords = ref<DataRecord[]>([])

  // 上传状态
  const uploading = ref(false)

  // 本地存储键
  const STORAGE_KEY = 'dataRecords'

  // ==================== 计算属性 ====================

  /**
   * 获取当前用户可访问的数据（基于权限过滤）
   */
  const userRecords = computed(() => {
    return localRecords.value.filter(record => {
      // 跨平台授权管理员：只能看公开数据
      if (userStore.isCrossPlatformAdmin) {
        return record.sensitivity === 'public'
      }

      // 医院管理员：看所有本院数据
      if (userStore.isHospitalAdmin) {
        return record.hospitalId === userStore.userHospitalId
      }

      // 医院用户：看所有本院数据（不进行科室隔离）
      if (userStore.isHospitalUser) {
        return record.hospitalId === userStore.userHospitalId
      }

      return false
    })
  })

  /**
   * 获取未配对的图像记录
   * 仅返回只有图像的记录（排除图文对）
   */
  const unpairedImages = computed(() => {
    return userRecords.value.filter(record =>
      record.imageData && !record.textData && !record.pairedWith
    )
  })

  /**
   * 获取未配对的文本记录
   * 仅返回只有文本的记录（排除图文对）
   */
  const unpairedTexts = computed(() => {
    return userRecords.value.filter(record =>
      record.textData && !record.imageData && !record.pairedWith
    )
  })

  /**
   * 按医院分组的统计
   */
  const hospitalStats = computed(() => {
    const stats: Record<string, { total: number; images: number; texts: number; paired: number }> = {}

    userRecords.value.forEach(record => {
      if (!stats[record.hospitalId]) {
        stats[record.hospitalId] = { total: 0, images: 0, texts: 0, paired: 0 }
      }

      stats[record.hospitalId].total++
      if (record.imageData) stats[record.hospitalId].images++
      if (record.textData) stats[record.hospitalId].texts++
      if (record.pairedWith) stats[record.hospitalId].paired++
    })

    return stats
  })

  // ==================== 权限检查 ====================

  /**
   * 检查是否可以删除记录
   */
  function canDelete(record: DataRecord): boolean {
    // 医院管理员可以删除本院所有数据
    if (userStore.isHospitalAdmin) {
      return record.hospitalId === userStore.userHospitalId
    }

    // 普通用户不能删除
    return false
  }

  /**
   * 检查是否可以查看哈希码
   */
  function canViewHash(record: DataRecord): boolean {
    // 医院管理员可以查看本院数据的哈希码
    if (userStore.isHospitalAdmin) {
      return record.hospitalId === userStore.userHospitalId
    }

    // 跨平台授权管理员可以查看公开数据的哈希码
    if (userStore.isCrossPlatformAdmin) {
      return record.sensitivity === 'public'
    }

    return false
  }

  // ==================== CRUD 操作 ====================

  /**
   * 上传图文对数据
   */
  async function uploadPairedData(data: PairedUploadData): Promise<DataRecord> {
    uploading.value = true

    const record: DataRecord = {
      id: `rec-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`,
      hospitalId: userStore.userHospitalId || '',
      departmentId: data.departmentId,
      uploaderId: userStore.currentUser?.id || '',
      uploadTime: new Date().toISOString(),
      lastModified: new Date().toISOString(),
      imageData: data.imageData,
      textData: data.textData,
      sensitivity: data.sensitivity,
      metadata: data.metadata,
      isProcessed: false
    }

    // 模拟处理延迟
    await new Promise(resolve => setTimeout(resolve, 500))

    localRecords.value.push(record)
    saveToLocalStorage()

    uploading.value = false
    return record
  }

  /**
   * 上传仅图像数据
   */
  async function uploadImageData(data: ImageUploadData): Promise<DataRecord> {
    uploading.value = true

    const record: DataRecord = {
      id: `rec-img-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`,
      hospitalId: userStore.userHospitalId || '',
      departmentId: data.departmentId,
      uploaderId: userStore.currentUser?.id || '',
      uploadTime: new Date().toISOString(),
      lastModified: new Date().toISOString(),
      imageData: data.imageData,
      sensitivity: data.sensitivity,
      metadata: data.metadata,
      isProcessed: false
    }

    // 如果指定了配对ID，建立配对关系
    if (data.pairWithId) {
      await establishPairing(record.id, data.pairWithId)
    }

    // 模拟处理延迟
    await new Promise(resolve => setTimeout(resolve, 500))

    localRecords.value.push(record)
    saveToLocalStorage()

    uploading.value = false
    return record
  }

  /**
   * 上传仅文本数据
   */
  async function uploadTextData(data: TextUploadData): Promise<DataRecord> {
    uploading.value = true

    const record: DataRecord = {
      id: `rec-txt-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`,
      hospitalId: userStore.userHospitalId || '',
      departmentId: data.departmentId,
      uploaderId: userStore.currentUser?.id || '',
      uploadTime: new Date().toISOString(),
      lastModified: new Date().toISOString(),
      textData: data.textData,
      sensitivity: data.sensitivity,
      metadata: data.metadata,
      isProcessed: false
    }

    // 如果指定了配对ID，建立配对关系
    if (data.pairWithId) {
      await establishPairing(record.id, data.pairWithId)
    }

    // 模拟处理延迟
    await new Promise(resolve => setTimeout(resolve, 500))

    localRecords.value.push(record)
    saveToLocalStorage()

    uploading.value = false
    return record
  }

  /**
   * 删除数据
   */
  function deleteRecord(recordId: string): boolean {
    const idx = localRecords.value.findIndex(r => r.id === recordId)
    if (idx > -1) {
      const record = localRecords.value[idx]

      // 检查权限
      if (!canDelete(record)) {
        return false
      }

      // 如果有配对，解除配对关系
      if (record.pairedWith) {
        const pairedRecord = localRecords.value.find(r => r.id === record.pairedWith)
        if (pairedRecord) {
          pairedRecord.pairedWith = undefined
        }
      }

      // 查找是否有其他记录与此记录配对
      const pairedByRecord = localRecords.value.find(r => r.pairedWith === recordId)
      if (pairedByRecord) {
        pairedByRecord.pairedWith = undefined
      }

      localRecords.value.splice(idx, 1)
      saveToLocalStorage()
      return true
    }
    return false
  }

  /**
   * 建立两个记录之间的配对关系
   */
  async function establishPairing(recordId1: string, recordId2: string): Promise<boolean> {
    const record1 = localRecords.value.find(r => r.id === recordId1)
    const record2 = localRecords.value.find(r => r.id === recordId2)

    if (!record1 || !record2) {
      return false
    }

    // 检查是否可以配对（一个有图像，一个有文本）
    const hasImage1 = !!record1.imageData
    const hasText1 = !!record1.textData
    const hasImage2 = !!record2.imageData
    const hasText2 = !!record2.textData

    // 必须一个是图像，一个是文本
    const canPair = (hasImage1 && !hasText1 && !hasImage2 && hasText2) ||
                    (!hasImage1 && hasText1 && hasImage2 && !hasText2)

    if (!canPair) {
      return false
    }

    // 解除之前的配对
    if (record1.pairedWith) {
      const oldPair = localRecords.value.find(r => r.id === record1.pairedWith)
      if (oldPair) {
        oldPair.pairedWith = undefined
      }
    }
    if (record2.pairedWith) {
      const oldPair = localRecords.value.find(r => r.id === record2.pairedWith)
      if (oldPair) {
        oldPair.pairedWith = undefined
      }
    }

    // 建立新配对
    record1.pairedWith = recordId2
    record2.pairedWith = recordId1

    // 更新修改时间
    record1.lastModified = new Date().toISOString()
    record2.lastModified = new Date().toISOString()

    saveToLocalStorage()
    return true
  }

  /**
   * TODO(human): 实现手动配对功能
   *
   * 描述：当前 establishPairing 函数已实现基本的配对逻辑。
   *
   * 你的任务：在 DataManagement.vue 中实现一个配对管理界面，允许用户：
   * 1. 从未配对的图像列表中选择一个图像
   * 2. 从未配对的文本列表中选择一个文本
   * 3. 点击"配对"按钮调用 establishPairing 函数
   * 4. 显示配对成功/失败的反馈
   *
   * 提示：
   * - 使用 el-select 组件展示可选项
   * - 配对前验证两个记录的 hospitalId 是否相同（跨医院记录不应配对）
   * - 使用 ElMessage 显示操作结果
   * - 配对成功后刷新数据列表
   */

  // ==================== 本地存储 ====================

  function saveToLocalStorage() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(localRecords.value))
    } catch (e) {
      console.error('Failed to save data to localStorage:', e)
    }
  }

  function loadFromLocalStorage() {
    try {
      const data = localStorage.getItem(STORAGE_KEY)
      if (data) {
        localRecords.value = JSON.parse(data)
      }
    } catch (e) {
      console.error('Failed to load data from localStorage:', e)
      localRecords.value = []
    }
  }

  // ==================== 初始化 ====================

  // 初始化时加载
  loadFromLocalStorage()

  return {
    // 状态
    localRecords,
    uploading,

    // 计算属性
    userRecords,
    unpairedImages,
    unpairedTexts,
    hospitalStats,

    // 权限检查
    canDelete,
    canViewHash,

    // CRUD 操作
    uploadPairedData,
    uploadImageData,
    uploadTextData,
    deleteRecord,
    establishPairing,

    // 本地存储
    saveToLocalStorage,
    loadFromLocalStorage
  }
})
