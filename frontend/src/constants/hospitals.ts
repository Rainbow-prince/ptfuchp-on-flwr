/**
 * 医院数据结构
 * 全系统唯一的医院数据源，所有需要显示/选择医院的地方都应使用此数据
 */

export interface Hospital {
  id: string          // 唯一标识，如 'hospital-1'
  name: string        // 医院全名，如 '北京协和医院'
  shortName?: string  // 简称（可选），如 '协和医院'
  region?: string     // 地区（可选），如 '华北'
  city?: string       // 城市（可选），如 '北京'
  imageCount?: number // 图像数据量（统计用）
  textCount?: number  // 文本数据量（统计用）
}

/**
 * 所有医院列表
 * 新增/删除医院时只需修改此数组，系统所有地方会自动同步
 */
export const HOSPITALS: Hospital[] = [
  {
    id: 'hospital-1',
    name: '北京协和医院',
    shortName: '协和医院',
    region: '华北',
    city: '北京',
    imageCount: 15234,
    textCount: 14892
  },
  {
    id: 'hospital-2',
    name: '上海瑞金医院',
    shortName: '瑞金医院',
    region: '华东',
    city: '上海',
    imageCount: 12456,
    textCount: 12103
  },
  {
    id: 'hospital-3',
    name: '广州中山医院',
    shortName: '中山医院',
    region: '华南',
    city: '广州',
    imageCount: 9876,
    textCount: 9654
  },
  {
    id: 'hospital-4',
    name: '深圳人民医院',
    shortName: '深圳医院',
    region: '华南',
    city: '深圳',
    imageCount: 8765,
    textCount: 8543
  },
  {
    id: 'hospital-5',
    name: '杭州第一医院',
    shortName: '杭州一院',
    region: '华东',
    city: '杭州',
    imageCount: 7654,
    textCount: 7432
  },
  {
    id: 'hospital-6',
    name: '成都华西医院',
    shortName: '华西医院',
    region: '西南',
    city: '成都',
    imageCount: 11234,
    textCount: 10987
  },
  {
    id: 'hospital-7',
    name: '武汉同济医院',
    shortName: '同济医院',
    region: '华中',
    city: '武汉',
    imageCount: 6543,
    textCount: 6321
  },
  {
    id: 'hospital-8',
    name: '西安西京医院',
    shortName: '西京医院',
    region: '西北',
    city: '西安',
    imageCount: 5432,
    textCount: 5210
  },
  {
    id: 'hospital-9',
    name: '南京鼓楼医院',
    shortName: '鼓楼医院',
    region: '华东',
    city: '南京',
    imageCount: 4321,
    textCount: 4098
  },
  {
    id: 'hospital-10',
    name: '天津总医院',
    shortName: '天津医院',
    region: '华北',
    city: '天津',
    imageCount: 3876,
    textCount: 3654
  }
]

/**
 * 默认医院 ID
 */
export const DEFAULT_HOSPITAL_ID = 'hospital-1'

/**
 * 根据 ID 获取医院信息
 */
export function getHospitalById(id: string): Hospital | undefined {
  return HOSPITALS.find(h => h.id === id)
}

/**
 * 获取所有医院 ID 列表
 */
export function getHospitalIds(): string[] {
  return HOSPITALS.map(h => h.id)
}

/**
 * 获取所有医院名称列表
 */
export function getHospitalNames(): string[] {
  return HOSPITALS.map(h => h.name)
}

/**
 * 根据城市分组医院
 */
export function getHospitalsByCity(): Record<string, Hospital[]> {
  const grouped: Record<string, Hospital[]> = {}
  HOSPITALS.forEach(hospital => {
    const city = hospital.city || '其他'
    if (!grouped[city]) {
      grouped[city] = []
    }
    grouped[city].push(hospital)
  })
  return grouped
}

/**
 * 根据地区分组医院
 */
export function getHospitalsByRegion(): Record<string, Hospital[]> {
  const grouped: Record<string, Hospital[]> = {}
  HOSPITALS.forEach(hospital => {
    const region = hospital.region || '其他'
    if (!grouped[region]) {
      grouped[region] = []
    }
    grouped[region].push(hospital)
  })
  return grouped
}
