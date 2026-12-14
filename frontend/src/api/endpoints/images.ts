import { get, post, request } from '@/api/client'
import type { MarketStyle, MarketStyleApplied } from '@/data/marketStyles'

/** 识图结果：uncertain 为模型不确定字段，demo 标记示例数据。 */
export interface AnalyzeResult {
  product: string
  category: string
  selling_points: string[]
  params: Record<string, string>
  uncertain: string[]
  demo: boolean
  /** 非 demo 识别成功时后端保存的拍照原图 asset id；demo 与识别失败路径不含。 */
  source_asset_id?: number
}

/** POST /api/v1/images/analyze（multipart file）→ 从产品图识别资料。 */
export function analyzeImage(file: File, signal?: AbortSignal): Promise<AnalyzeResult> {
  const form = new FormData()
  form.append('file', file)
  return request<AnalyzeResult>('/api/v1/images/analyze', {
    method: 'POST',
    body: form,
    signal,
  })
}

export type ImageKind = 'main' | 'detail' | 'detail_square' | 'scene' | 'other'
export type ImageScene = 'outdoor' | 'home' | 'gift'

/** 生图请求：字段名与后端 GenerateImageRequest 一致。 */
export interface GenerateImagesBody {
  product: string
  image_kind: ImageKind
  scene: ImageScene
  description?: string
  reference_image?: string
  /** 拍照原图 asset id（后端字段为字符串）。 */
  source_asset_id?: string
  /** 让后端自动取当前用户最近一张拍照原图作参考。 */
  auto_source?: boolean
  count?: number
  market?: string
  market_style?: MarketStyle
}

/** 单张生图结果：各模型回传字段不一致，url 是后端归一后的首选地址。 */
export interface GeneratedImage {
  url?: string
  [key: string]: unknown
}

export interface GenerateImagesResult {
  images: GeneratedImage[]
  demo?: boolean
  localization?: MarketStyleApplied
  /** 非 demo 响应恒有；仅首图参考降级时为 true。 */
  consistency_degraded?: boolean
  /** 仅降级时非空的说明文案。 */
  note?: string
}

/** 落库后的图集条目（GET /api/v1/images）。 */
export interface ImageAsset {
  id: number
  kind: string
  scene: string
  url: string
  demo: boolean
  created_at: number
}

export interface ListImagesResult {
  images: ImageAsset[]
}

/** POST /api/v1/images/generate → 生图并把每张结果落入 image_asset。 */
export function generateImages(body: GenerateImagesBody): Promise<GenerateImagesResult> {
  return request<GenerateImagesResult>('/api/v1/images/generate', {
    method: 'POST',
    body,
  })
}

/** GET /api/v1/images?limit= → 读取已生成图集，按创建时间倒序。 */
export function listImages(limit = 60, signal?: AbortSignal): Promise<ListImagesResult> {
  const path = `/api/v1/images?limit=${limit}`
  return signal ? get<ListImagesResult>(path, { signal }) : get<ListImagesResult>(path)
}

export function deleteImages(ids: number[], signal?: AbortSignal): Promise<{ deleted_ids: number[] }> {
  return post('/api/v1/images/batch-delete', { ids }, { signal })
}

/** 拍照原图列表条目（GET /api/v1/images/sources），url 指向 content 端点。 */
export interface SourceImage {
  id: number
  url: string
  created_at: number
}

export interface ListSourcesResult {
  sources: SourceImage[]
}

/** GET /api/v1/images/sources?limit= → 当前用户最近的拍照原图（后端默认 10，夹取 1..60）。 */
export function listSources(limit?: number): Promise<ListSourcesResult> {
  return get<ListSourcesResult>(
    typeof limit === 'number' ? `/api/v1/images/sources?limit=${limit}` : '/api/v1/images/sources',
  )
}
