import { describe, beforeEach, afterEach, expect, it, vi } from 'vitest'
import { dismissToast, pushToast, toasts, useToast, type ToastItem } from '../useToast'

describe('useToast', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    // 清空上一条用例遗留的堆叠状态
    for (const item of [...toasts.value]) dismissToast(item.id)
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('pushToast 追加一条 Toast，3 秒后自动消失', () => {
    const dismiss = pushToast('error', '保存失败，请稍后重试。')
    expect(toasts.value.map((item: ToastItem) => item.message)).toEqual(['保存失败，请稍后重试。'])

    vi.advanceTimersByTime(2999)
    expect(toasts.value).toHaveLength(1)
    expect(dismiss).toBeTypeOf('function')

    vi.advanceTimersByTime(1)
    expect(toasts.value).toHaveLength(0)
  })

  it('手动关闭立即移除且不再受定时器影响', () => {
    const dismiss = pushToast('info', '已复制到剪贴板')
    dismiss()
    expect(toasts.value).toHaveLength(0)
    expect(() => vi.advanceTimersByTime(3000)).not.toThrow()
    expect(toasts.value).toHaveLength(0)
    // 关闭后重复调用是幂等的
    expect(() => dismiss()).not.toThrow()
  })

  it('超过 4 条时丢弃最早的 Toast（右下角堆叠上限）', () => {
    const first = pushToast('info', '第一条')
    for (const message of ['第二条', '第三条', '第四条']) pushToast('success', message)
    pushToast('error', '第五条')
    const messages = toasts.value.map((item) => item.message)
    expect(messages).toHaveLength(4)
    expect(messages[0]).toBe('第二条')
    expect(messages).toContain('第五条')
    // 被丢弃的第一条仍可通过返回的 dismiss 安全关闭
    expect(() => first()).not.toThrow()
  })

  it('useToast().error/success/info 分别以对应类型入栈', () => {
    const toast = useToast()
    toast.error('提交失败')
    toast.success('复制成功')
    toast.info('没有可复制的内容')
    expect(toasts.value.map((item) => item.kind)).toEqual(['error', 'success', 'info'])
    expect(toasts.value.map((item) => item.message)).toEqual(['提交失败', '复制成功', '没有可复制的内容'])
  })
})