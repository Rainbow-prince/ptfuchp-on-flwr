import { ref, computed } from 'vue'
import { defineStore } from 'pinia'
import { HOSPITALS, type Hospital, getHospitalById } from '../constants/hospitals'
import { useUserStore, type PermissionLevel } from './user'

// 检索模式类型
export type RetrievalMode = 'I2T' | 'T2I'

// 检索结果项接口
export interface RetrievalResultItem {
  id: string
  hospitalId: string
  hospitalName: string
  similarity: number
  rank: number
  isOwnHospital: boolean
  isAuthorized: boolean
  isPublic: boolean              // 是否为公开数据
  sensitivity: PermissionLevel  // 敏感级别
  isAccessible: boolean          // 当前用户是否可访问
  accessReason: string           // 访问原因/不可访问原因
  content: {
    imageUrl?: string
    text?: string
    tags?: string[]
    metadata?: {
      modality?: string
      bodyPart?: string
      date?: string
    }
  }
  stats: {
    matchCount: number
    totalRecords: number
  }
}

// 医院信息接口
export interface HospitalInfo {
  id: string
  name: string
  isAuthorized: boolean
}

export const useRetrievalStore = defineStore('retrieval', () => {
  // ==================== 状态定义 ====================
  const userStore = useUserStore()

  const activeTab = ref<RetrievalMode>('I2T')
  const queryImage = ref<string | null>(null)
  const queryText = ref('')
  const selectedHospitals = ref<string[]>([])
  const results = ref<RetrievalResultItem[]>([])
  const loading = ref(false)
  const hasSearched = ref(false)
  const currentPage = ref(1)
  const pageSize = ref(10)
  const total = ref(0)

  // 当前登录医院（从用户 store 获取）
  const currentHospitalId = computed(() => userStore.userHospitalId)
  const currentHospitalName = computed(() => userStore.userHospitalName)

  // 强制刷新当前医院信息（通过刷新用户信息）
  function refreshCurrentHospital() {
    userStore.refreshUserInfo()
  }

  // ==================== 计算属性 ====================
  // 根据选中的医院过滤结果
  const filteredResults = computed(() => {
    // 如果没有选择任何医院，显示所有结果
    if (selectedHospitals.value.length === 0) {
      return results.value
    }
    // 只显示选中医院的结果
    return results.value.filter(result =>
      selectedHospitals.value.includes(result.hospitalId)
    )
  })

  // 分页后的结果（基于过滤后的结果）
  const paginatedResults = computed(() => {
    const start = (currentPage.value - 1) * pageSize.value
    const end = start + pageSize.value
    return filteredResults.value.slice(start, end)
  })

  // 过滤后的总数（用于分页）
  const filteredTotal = computed(() => filteredResults.value.length)

  // 是否有结果
  const hasResults = computed(() => filteredResults.value.length > 0)

  // 所有医院列表（使用统一的医院数据源）
  const allHospitals = computed<HospitalInfo[]>(() => {
    return HOSPITALS.map(hospital => ({
      id: hospital.id,
      name: hospital.name,
      isAuthorized: checkAuthorization(hospital.id)
    }))
  })

  // 已选择的医院数量
  const selectedHospitalCount = computed(() => selectedHospitals.value.length)

  // ==================== 核心方法 ====================

  // 检查是否有授权
  function checkAuthorization(hospitalId: string): boolean {
    // 本院始终有授权
    if (hospitalId === currentHospitalId.value) return true

    // 从 Settings.vue 读取授权关系
    const permissionsStr = localStorage.getItem('hospitalPermissions')
    if (!permissionsStr) return false

    try {
      const permissions = JSON.parse(permissionsStr)
      return permissions[currentHospitalId.value]?.[hospitalId] === true
    } catch {
      return false
    }
  }

  // 生成模拟检索结果
  function generateMockResults(mode: RetrievalMode): RetrievalResultItem[] {
    const mockResults: RetrievalResultItem[] = []

    // 从 localStorage 读取授权矩阵
    let permissions: Record<string, Record<string, boolean>> = {}
    const permissionsStr = localStorage.getItem('hospitalPermissions')
    if (permissionsStr) {
      try {
        permissions = JSON.parse(permissionsStr)
      } catch {
        // 使用空对象
      }
    }

    // 为每家医院生成一些结果
    HOSPITALS.forEach((hospital, hospitalIdx) => {
      const isOwn = hospital.id === currentHospitalId.value
      const isAuth = isOwn || checkAuthorization(hospital.id)

      // 每家医院生成 3-8 条结果
      const countPerHospital = Math.floor(Math.random() * 6) + 3

      for (let i = 0; i < countPerHospital; i++) {
        const similarity = 0.95 - (mockResults.length * 0.02) - (Math.random() * 0.05)
        const resultIdx = hospitalIdx * 10 + i

        // 随机决定数据敏感级别（30% 公开，40% 内部，30% 机密）
        const sensitivityRand = Math.random()
        let sensitivity: PermissionLevel
        let isPublic: boolean
        if (sensitivityRand < 0.3) {
          sensitivity = 'public'
          isPublic = true
        } else if (sensitivityRand < 0.7) {
          sensitivity = 'internal'
          isPublic = false
        } else {
          sensitivity = 'confidential'
          isPublic = false
        }

        // 检查用户是否可访问
        const accessResult = userStore.canAccessHospital(hospital.id, isPublic, permissions)

        // 统一返回完整的病例数据（同时包含图像和文本）
        // 检索模式只影响查询方式，不影响返回结果的完整性
        mockResults.push({
          id: `result-${resultIdx}`,
          hospitalId: hospital.id,
          hospitalName: hospital.name,
          similarity: Math.max(0.1, similarity),
          rank: mockResults.length + 1,
          isOwnHospital: isOwn,
          isAuthorized: isAuth,
          isPublic: isPublic,
          sensitivity: sensitivity,
          isAccessible: accessResult.accessible,
          accessReason: accessResult.reason,
          content: {
            // 统一返回完整的病例数据：图像 + 文本
            imageUrl: `https://placehold.co/300x300/e8f4ff/0277bd?text=${encodeURIComponent(hospital.shortName || hospital.name)}+${i + 1}`,
            text: generateMockTextReport(hospital, i),
            tags: generateMockTags(i),
            metadata: {
              modality: ['CT', 'MRI', 'X-Ray', 'Ultrasound'][Math.floor(Math.random() * 4)],
              bodyPart: ['胸部', '腹部', '头部', '骨骼', '心脏'][Math.floor(Math.random() * 5)],
              date: getRandomDate()
            }
          },
          stats: {
            matchCount: Math.floor(Math.random() * 50) + 5,
            totalRecords: hospital.textCount || Math.floor(Math.random() * 10000) + 5000
          }
        })
      }
    })

    // 按相似度排序
    return mockResults.sort((a, b) => b.similarity - a.similarity)
  }

  // 生成模拟文本报告
  function generateMockTextReport(hospital: Hospital, index: number): string {
    const hospitalName = hospital.name
    const reports = [
      `患者检查报告：${hospitalName}\n影像学表现：双肺纹理增多，可见散在斑片状阴影，边缘模糊。心脏大小形态正常。纵隔及肺门淋巴结未见肿大。\n\n诊断意见：考虑双肺感染性病变，建议结合临床及随访。`,
      `${hospitalName} 影像诊断报告\n检查部位：胸部CT\n影像描述：肺窗显示双肺散在结节影，较大者位于右肺上叶，大小约1.2cm×0.8cm。边界尚清，密度均匀。\n\n结论：双肺结节，部分性质待定，建议3个月后复查。`,
      `${hospitalName} 医学影像报告\n检查所见：肝脏形态饱满，表面光滑。肝实质内可见多个低密度灶，较大者位于肝右叶，直径约2.5cm。胆囊壁增厚。\n\n印象：肝内占位性病变，建议进一步检查明确性质。`,
      `患者影像检查 - ${hospitalName}\nMRI表现：脑实质内未见明显异常信号灶。脑室系统大小形态正常，中线结构居中。脑沟脑裂未见增宽。\n\n诊断结果：颅脑MRI平扫未见明显异常。`,
      `${hospitalName} X线检查报告\n胸片示：双肺透亮度正常，肺纹理清晰。心影大小、形态在正常范围。膈肌光滑，肋膈角锐利。\n\n结论：胸部X线检查未见异常。`
    ]
    return reports[index % reports.length]
  }

  // 生成模拟标签
  function generateMockTags(index: number): string[] {
    const allTags = [
      '肺炎', '结节', '感染', '正常', '占位', '积水', '骨折',
      '炎症', '肿瘤', '出血', '梗死', '水肿', '纤维化', '钙化'
    ]
    const numTags = (index % 3) + 1
    return allTags.slice(index, index + numTags)
  }

  // 生成随机日期
  function getRandomDate(): string {
    const start = new Date(2025, 0, 1)
    const end = new Date(2026, 2, 4)
    const date = new Date(start.getTime() + Math.random() * (end.getTime() - start.getTime()))
    return date.toISOString().split('T')[0]
  }

  // 模拟图像检索（图搜文）
  async function performImageSearch(imageData: string) {
    loading.value = true
    hasSearched.value = true
    currentPage.value = 1

    // 模拟网络延迟
    await new Promise(resolve => setTimeout(resolve, 1000))

    queryImage.value = imageData
    results.value = generateMockResults('I2T')
    total.value = results.value.length

    loading.value = false
  }

  // 模拟文本检索（文搜图）
  async function performTextSearch(text: string) {
    loading.value = true
    hasSearched.value = true
    currentPage.value = 1

    // 模拟网络延迟
    await new Promise(resolve => setTimeout(resolve, 800))

    queryText.value = text
    results.value = generateMockResults('T2I')
    total.value = results.value.length

    loading.value = false
  }

  // 切换标签页
  function switchTab(tab: RetrievalMode) {
    activeTab.value = tab
    // 切换标签时重置状态
    results.value = []
    hasSearched.value = false
    currentPage.value = 1
    queryImage.value = null
    queryText.value = ''
  }

  // 切换医院选择
  function toggleHospital(hospitalId: string) {
    const idx = selectedHospitals.value.indexOf(hospitalId)
    if (idx > -1) {
      selectedHospitals.value.splice(idx, 1)
    } else {
      selectedHospitals.value.push(hospitalId)
    }

    // 筛选变化时重置到第一页
    currentPage.value = 1

    // 如果已经搜索过，自动重新搜索
    if (hasSearched.value && !loading.value) {
      reSearch()
    }
  }

  // 全选/取消全选医院
  function toggleAllHospitals(selectAll: boolean) {
    if (selectAll) {
      selectedHospitals.value = allHospitals.value.map(h => h.id)
    } else {
      selectedHospitals.value = []
    }

    // 筛选变化时重置到第一页
    currentPage.value = 1

    // 如果已经搜索过，自动重新搜索
    if (hasSearched.value && !loading.value) {
      reSearch()
    }
  }

  // 重新搜索
  function reSearch() {
    if (activeTab.value === 'I2T' && queryImage.value) {
      performImageSearch(queryImage.value)
    } else if (activeTab.value === 'T2I' && queryText.value) {
      performTextSearch(queryText.value)
    }
  }

  // 重置状态
  function reset() {
    activeTab.value = 'I2T'
    queryImage.value = null
    queryText.value = ''
    selectedHospitals.value = []
    results.value = []
    loading.value = false
    hasSearched.value = false
    currentPage.value = 1
    total.value = 0
  }

  return {
    // 状态
    activeTab,
    queryImage,
    queryText,
    selectedHospitals,
    results,
    loading,
    hasSearched,
    currentPage,
    pageSize,
    total,
    currentHospitalId,
    currentHospitalName,

    // 计算属性
    paginatedResults,
    filteredResults,
    filteredTotal,
    hasResults,
    allHospitals,
    selectedHospitalCount,

    // 方法
    checkAuthorization,
    performImageSearch,
    performTextSearch,
    switchTab,
    toggleHospital,
    toggleAllHospitals,
    reSearch,
    reset,
    refreshCurrentHospital
  }
})
