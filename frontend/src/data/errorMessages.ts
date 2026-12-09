import { ApiError } from '@/api/client'

/**
 * 统一错误码文案映射：所有页面遇到 ApiError 时通过 messageFor() 取统一中文提示，
 * 不再在各处写死散落的错误文案；服务端返回的 message 保留为兜底上下文。
 * 键为后端/客户端错误码（英文），值为面向用户的统一中文文案。
 */
const MESSAGES: Record<string, string> = {
  // 通用
  VALIDATION_ERROR: '输入有误，请检查后重试。',
  NOT_FOUND: '内容不存在或已被删除。',
  FORBIDDEN: '没有权限执行此操作。',
  AUTH_REQUIRED: '请先登录后再操作。',
  UNAUTHORIZED: '请先登录后再操作。',
  SESSION_EXPIRED: '登录已过期，请重新登录。',
  RATE_LIMITED: '操作太频繁，请稍后再试。',
  INTERNAL_ERROR: '服务暂时出错了，请稍后重试。',
  SERVICE_UNAVAILABLE: '服务暂时不可用，请稍后重试。',
  UNSUPPORTED_MEDIA_TYPE: '文件类型不支持，请更换文件。',
  PAYLOAD_TOO_LARGE: '文件太大，请压缩后再上传。',
  // 网络 / 上游
  NETWORK_ERROR: '网络连接失败，请检查网络后重试。',
  UPSTREAM_ERROR: '上游服务暂时不可用，请稍后重试。',
  UPSTREAM_TIMEOUT: '上游服务响应超时，请稍后重试。',
  UNSAFE_URL: '链接不安全，已停止处理。',
  // 业务通用
  PRODUCT_NOT_FOUND: '没有读取到商品信息，请检查链接。',
  PRODUCT_DATA_UNAVAILABLE: '暂时无法读取商品数据，请稍后重试。',
  LLM_UNAVAILABLE: '文本模型暂不可用，请在设置中检查模型配置。',
  VISION_UNAVAILABLE: '视觉模型暂不可用，请在设置中检查模型配置。',
  MODEL_NOT_CONFIGURED: '模型尚未配置，请到设置页添加可用模型。',
  IMAGE_GENERATE_FAILED: '图片生成失败，请稍后重试。',
  MODEL_BUSY: '模型繁忙，请稍后重试。',
  QUEUE_TIMEOUT: '排队等待超时，请稍后重试。',
  MISSING_PREREQUISITE: '缺少前置步骤，请先完成前置内容。',
  RETRY_IN_PROGRESS: '已有重试在进行中，请稍候。',
  COMPLIANCE_PENDING: '合规检测尚未完成，请稍候。',
  MISSING_COMPLIANCE_SNAPSHOT: '缺少合规快照，暂时无法导出。',
  VERSION_NOT_FOUND: '版本不存在或已被删除。',
  WAREHOUSE_CONFLICT: '仓库数据发生冲突，请刷新后重试。',
  WAREHOUSE_DUPLICATE: '相同仓库、SKU、市场与渠道的记录已存在。',
  TASK_BUSY: '任务正在处理中，请稍候。',
}

/** 未命中映射时的默认兜底文案。 */
export const DEFAULT_ERROR_MESSAGE = '操作失败，请稍后重试。'

/**
 * 把任意抛出的错误转成面向用户的中文提示：
  * - 字符串原样返回（调用方已给出友好文案）；
  * - ApiError 按错误码查统一映射，未命中时回退服务端 message；
  * - TypeError（fetch 网络失败等技术性错误）返回统一兜底文案；
  * - 其余 Error 的 message 多为调用方给出的业务中文文案，原样保留。
  */
export function messageFor(error: unknown, fallback: string = DEFAULT_ERROR_MESSAGE): string {
  if (typeof error === 'string') return error.trim() || fallback
  if (error instanceof ApiError) {
    const mapped = MESSAGES[error.code]
    if (mapped) return mapped
    const serverMessage = error.message.trim()
    // 服务端 message 仅在为中文文案时展示；英文技术文案（如 HTTP 状态文本）回退统一兜底。
    if (error.status < 500 && serverMessage && /[\u4e00-\u9fff]/.test(serverMessage)) return serverMessage
    return fallback
  }
  if (error instanceof TypeError) return fallback
  if (error instanceof Error) return error.message.trim() || fallback
  return fallback
}

/** 供测试与调试使用：查看某个错误码当前的统一文案。 */
export function messageForCode(code: string): string | undefined {
  return MESSAGES[code]
}
