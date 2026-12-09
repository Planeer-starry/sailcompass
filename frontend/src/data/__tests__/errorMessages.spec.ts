import { describe, expect, it } from 'vitest'
import { ApiError } from '@/api/client'
import { DEFAULT_ERROR_MESSAGE, messageFor, messageForCode } from '../errorMessages'

describe('errorMessages', () => {
  it('已登记错误码命中统一中文映射', () => {
    expect(messageForCode('VALIDATION_ERROR')).toBe('输入有误，请检查后重试。')
    expect(messageForCode('SESSION_EXPIRED')).toBe('登录已过期，请重新登录。')
    expect(messageFor(new ApiError('SESSION_EXPIRED', '会话已过期', null, 401))).toBe('登录已过期，请重新登录。')
    expect(messageFor(new ApiError('VALIDATION_ERROR', '字段缺失', { field: 'product' }, 422))).toBe('输入有误，请检查后重试。')
  })

  it('未登记错误码回退中文服务端 message，无中文文案时回退统一兜底', () => {
    expect(messageFor(new ApiError('SOME_NEW_CODE', '库存不足', null, 409))).toBe('库存不足')
    expect(messageFor(new ApiError('SOME_NEW_CODE', '', null, 409))).toBe(DEFAULT_ERROR_MESSAGE)
    // 英文技术文案（如 HTTP 状态文本）不直接展示给用户，统一回退兜底文案
    expect(messageFor(new ApiError('UNKNOWN', 'Internal Server Error', null, 500))).toBe(DEFAULT_ERROR_MESSAGE)
    expect(messageFor(undefined)).toBe(DEFAULT_ERROR_MESSAGE)
  })

  it('调用方自带的业务中文文案原样保留', () => {
    // 字符串与普通 Error 的 message 视为已本地化的友好文案
    expect(messageFor('请填写有效的盘点日期，日期不得晚于今天。')).toBe('请填写有效的盘点日期，日期不得晚于今天。')
    expect(messageFor(new Error('翻译失败：模型不可用'))).toBe('翻译失败：模型不可用')
    // TypeError 通常是 fetch 网络失败等技术性错误，使用统一兜底文案
    expect(messageFor(new TypeError('Failed to fetch'))).toBe(DEFAULT_ERROR_MESSAGE)
    // 允许调用方提供自定义兜底文案
    expect(messageFor(new TypeError('Failed to fetch'), '生成失败，请稍后重试')).toBe('生成失败，请稍后重试')
  })
})