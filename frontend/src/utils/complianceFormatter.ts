/** 合规检测工作台 · 展示格式化（时间统一按北京时间展示）。 */

const TZ = 'Asia/Shanghai'

function toDate(value: string | number | null | undefined): Date | null {
  if (value === null || value === undefined || value === '') return null
  const date = typeof value === 'number' ? new Date(value * 1000) : new Date(value)
  return Number.isFinite(date.getTime()) ? date : null
}

/** ISO / 秒级时间戳 → `YYYY-MM-DD HH:mm`（北京时间）。 */
export function formatDateTime(value: string | number | null | undefined, withSeconds = false): string {
  const date = toDate(value)
  if (!date) return '—'
  try {
    const parts = new Intl.DateTimeFormat('sv-SE', {
      timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', second: withSeconds ? '2-digit' : undefined,
      hour12: false,
    }).formatToParts(date)
    const get = (type: string) => parts.find((p) => p.type === type)?.value ?? ''
    const base = `${get('year')}-${get('month')}-${get('day')} ${get('hour')}:${get('minute')}`
    return withSeconds ? `${base}:${get('second')}` : base
  } catch {
    return '—'
  }
}

/** 0~1 比率 → `xx.x%`；非法值返回 `—`。 */
export function formatPercent(rate: number | null | undefined): string {
  if (typeof rate !== 'number' || !Number.isFinite(rate)) return '—'
  return `${(rate * 100).toFixed(1)}%`
}

/** 数字 → 百分比宽度（给进度条用），限制 0~100。 */
export function percentWidth(rate: number | null | undefined): number {
  if (typeof rate !== 'number' || !Number.isFinite(rate)) return 0
  return Math.max(0, Math.min(100, rate * 100))
}

/** 截断长 ID（仅展示用途）。 */
export function shortId(value: string | null | undefined, length = 10): string {
  if (!value) return '—'
  return value.length <= length ? value : `${value.slice(0, length)}…`
}

/** 字节数 → 可读大小（报告附件等）。 */
export function formatBytes(bytes: number | null | undefined): string {
  if (typeof bytes !== 'number' || !Number.isFinite(bytes) || bytes < 0) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

/** 任务状态（GET /tasks 的 status 字段）→ 中文。 */
export function taskStatusLabel(status: string | null | undefined): string {
  switch (status) {
    case 'done': return '执行完成'
    case 'running': return '执行中'
    case 'failed': return '执行失败'
    case 'queued': return '排队中'
    default: return status || '未知状态'
  }
}

/** 复制文本到剪贴板（带降级）。 */
export async function copyText(text: string): Promise<boolean> {
  try {
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // 降级到 execCommand
  }
  try {
    const el = document.createElement('textarea')
    el.value = text
    el.setAttribute('readonly', '')
    el.style.position = 'fixed'
    el.style.opacity = '0'
    document.body.appendChild(el)
    el.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(el)
    return ok
  } catch {
    return false
  }
}

/** 统一提取接口错误信息（ApiError 的 message；网络错误给出可读提示）。 */
export function errorText(cause: unknown, fallback = '请求失败，请稍后重试'): string {
  if (cause instanceof Error && cause.message) return cause.message
  if (typeof cause === 'string' && cause) return cause
  return fallback
}

/** 触发浏览器下载（Blob → 临时链接）。 */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename || 'download'
  anchor.style.display = 'none'
  document.body.appendChild(anchor)
  try { anchor.click() } finally {
    anchor.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
}
