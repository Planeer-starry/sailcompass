import { ApiError } from '@/api/client'

/**
 * §2.6 图片相关端点空壳（M2 暂不实现）。
 * 后续里程碑在此补充：图片生成/处理等。
 */
export function notImplemented(): never {
  throw new ApiError('NOT_IMPLEMENTED', '图片端点尚未实现（M2 空壳）', undefined, 501)
}