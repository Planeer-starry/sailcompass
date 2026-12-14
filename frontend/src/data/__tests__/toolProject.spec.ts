import { describe, expect, it } from 'vitest'
import { calendarRequest, marketingCalendar, operationFor } from '@/data/brandCalendar'
import { certificateExpiry } from '@/data/certificates'
import { dimensionHint } from '@/data/imageSpecifications'
import { assistantImageDraft } from '@/data/reportImagePrompt'
import type { Task } from '@/api/endpoints/tasks'

describe('商品项目匹配与提醒', () => {
  it('读取实际日历列，保留缺失字段且不会生成没有排期的日期', () => {
    expect(calendarRequest(new Date(2026, 11, 30))).toContain('2026-12-30')
    const rows = marketingCalendar('|日期|发布渠道|内容主题|内容类型|\n|---|---|---|---|\n|2026-12-30|博客|产品清洁|视频|', '')
    expect(rows).toEqual([{ period: '2026-12-30', channel: '博客', content: '产品清洁', format: '视频' }])
    expect(operationFor(rows[0], [{ id: '1', day: '2026-12-30', channel: '博客', title: '视频 · 产品清洁', status: 'pending' }])?.id).toBe('1')
    expect(marketingCalendar('没有日期', '博客')).toEqual([])
  })
  it('证面日期按本地日历日计算，非真实日期不发提醒', () => {
    const now = new Date(2026, 11, 30, 23, 59)
    expect(certificateExpiry('2026-12-30', now)).toContain('今天')
    expect(certificateExpiry('2027-01-01', now)).toContain('2 天')
    expect(certificateExpiry('2027-02-01', now)).toBe('')
    expect(certificateExpiry('2026-02-30', now)).toBe('')
    expect(certificateExpiry('2026-12-29', now)).toContain('已过')
  })
  it('仅按图片的实际尺寸提示，不宣称整张图片已通过平台审核', () => {
    expect(dimensionHint('amazon', 500, 500)).toBe('500 × 500 px')
    expect(dimensionHint('amazon', 499, 499)).toContain('范围')
    expect(dimensionHint('shopify', 1024, 1024)).toContain('建议')
    expect(dimensionHint('etsy', 2640, 1980)).toContain('建议')
    expect(dimensionHint('', 0, 0)).toBe('')
  })
  it('小罗盘仅使用对应市场的真实报告摘录', () => {
    const task = { info: { market: '英国', selling_points: '轻便' }, sections: { insight: '通勤环境' } } as Task
    expect(assistantImageDraft(task, '英国').description).toContain('通勤环境')
    expect(assistantImageDraft(task, '美国').description).not.toContain('通勤环境')
    expect(assistantImageDraft({ ...task, demo: true }, '英国').description).not.toContain('通勤环境')
  })
})
