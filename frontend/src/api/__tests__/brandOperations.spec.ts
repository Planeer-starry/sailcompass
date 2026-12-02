import { afterEach, describe, expect, it, vi } from 'vitest'
import { generateBrandPlan } from '@/api/endpoints/brandOperations'
import { brandExampleBrief } from '@/data/brandOperations'

afterEach(() => vi.unstubAllGlobals())

function sse(text: string): Response {
  return new Response(text, { headers: { 'Content-Type': 'text/event-stream' } })
}

describe('品牌运营方案接口', () => {
  it('持续接收预览，使用 done 的正文作为成稿', async () => {
    const preview = vi.fn()
    const fetch = vi.fn().mockResolvedValue(sse(
      'event: plan_delta\ndata: {"text":"品牌"}\n\nevent: plan_delta\ndata: {"text":"定位"}\n\n'
      + 'event: done\ndata: {"plan_markdown":"## 品牌定位","demo":false}\n\n',
    ))
    vi.stubGlobal('fetch', fetch)
    const result = await generateBrandPlan({ brief: brandExampleBrief }, new AbortController().signal, preview)
    expect(preview.mock.calls).toEqual([['品牌'], ['品牌定位']])
    expect(result.plan_markdown).toBe('## 品牌定位')
    expect(fetch.mock.calls[0][1].headers.Accept).toContain('text/event-stream')
  })

  it('提前断流时拒绝将预览作为成稿', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(sse('event: plan_delta\ndata: {"text":"未完成"}\n\n')))
    await expect(generateBrandPlan({ brief: brandExampleBrief }, new AbortController().signal, vi.fn())).rejects.toThrow('Incomplete brand plan')
  })
})
