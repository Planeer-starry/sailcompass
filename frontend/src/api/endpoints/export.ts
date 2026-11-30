import { ApiError } from '@/api/client'

/**
 * §2.6 导出相关端点空壳（M2 暂不实现）。
 * 后续里程碑在此补充：报告导出等。
 */
export function notImplemented(): never {
  throw new ApiError('NOT_IMPLEMENTED', '导出端点尚未实现（M2 空壳）', undefined, 501)
}