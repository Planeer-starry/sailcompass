import { get, request } from '@/api/client'

/** 识图结果：uncertain 为模型不确定字段，demo 标记示例数据。 */
export interface AnalyzeResult {
  product: string
  category: string
  selling_points: string[]
  params: Record<string, string>
  uncertain: string[]
  demo: boolean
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
  count?: number
}

/** 单张生图结果：各模型回传字段不一致，url 是后端归一后的首选地址。 */
export interface GeneratedImage {
  url?: string
  [key: string]: unknown
}

export interface GenerateImagesResult {
  images: GeneratedImage[]
  demo?: boolean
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
export function listImages(limit = 60): Promise<ListImagesResult> {
  return get<ListImagesResult>(`/api/v1/images?limit=${limit}`)
}