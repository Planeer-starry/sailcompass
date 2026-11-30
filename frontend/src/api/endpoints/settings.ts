import { ApiError } from '@/api/client'

/**
 * §2.6 设置相关端点空壳（M2 暂不实现）。
 * 后续里程碑在此补充：读取/保存 provider 配置（M5 接 /api/v1/settings）。
 */
export function notImplemented(): never {
  throw new ApiError('NOT_IMPLEMENTED', '设置端点尚未实现（M2 空壳）', undefined, 501)
}