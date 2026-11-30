import { ApiError } from '@/api/client'

/**
 * §2.6 合规相关端点空壳（M2 暂不实现）。
 * 后续里程碑在此补充：合规检测等。
 */
export function notImplemented(): never {
  throw new ApiError('NOT_IMPLEMENTED', '合规端点尚未实现（M2 空壳）', undefined, 501)
}