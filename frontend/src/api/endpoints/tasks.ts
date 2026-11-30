import { ApiError } from '@/api/client'

/**
 * §2.6 任务相关端点空壳（M2 暂不实现）。
 * 后续里程碑在此补充：创建任务、轮询状态、SSE 订阅等。
 */
export function notImplemented(): never {
  throw new ApiError('NOT_IMPLEMENTED', '任务端点尚未实现（M2 空壳）', undefined, 501)
}