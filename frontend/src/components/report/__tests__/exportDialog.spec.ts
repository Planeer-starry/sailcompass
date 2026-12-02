import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { ref } from 'vue'

const { exportMock } = vi.hoisted(() => ({ exportMock: vi.fn() }))

vi.mock('@/api/endpoints/export', () => ({ exportTask: exportMock }))
vi.mock('@/composables/useComplianceGate', () => ({
  useComplianceGate: () => ({ canExport: ref(true), reason: ref('') }),
}))

import { ApiError } from '@/api/client'
import ExportDialog from '@/components/report/ExportDialog.vue'

const sections = { insight: '洞察正文', listing: '上架正文', compliance: '合规正文', quality: '质检正文' }

function mountDialog() {
  return mount(ExportDialog, {
    props: { taskId: 'task-1', sections },
    global: { plugins: [createPinia()] },
  })
}

async function clickPrimary(wrapper: ReturnType<typeof mountDialog>): Promise<void> {
  const button = wrapper.get('.dialog-backdrop .btn-primary')
  await button.trigger('click')
  await flushPromises()
}

beforeEach(() => {
  exportMock.mockReset()
  exportMock.mockResolvedValue({ blob: new Blob(['x']), filename: 'report.pdf' })
  ;(URL as unknown as { createObjectURL: () => string }).createObjectURL = vi.fn(() => 'blob:x')
  ;(URL as unknown as { revokeObjectURL: () => void }).revokeObjectURL = vi.fn()
})

describe('ExportDialog 历史版本导出', () => {
  it('选择历史版本时请求携带 versions 而不是 contents', async () => {
    const wrapper = mountDialog()
    ;(wrapper.vm as unknown as {
      openWithPreset: (section: string, content: string, version?: number) => void
    }).openWithPreset('listing', '旧版正文', 2)
    await flushPromises()
    await clickPrimary(wrapper)

    const options = exportMock.mock.calls[0][1] as Record<string, unknown>
    expect(options.versions).toEqual({ listing: 2 })
    expect('contents' in options).toBe(false)
    wrapper.unmount()
  })

  it('未选择版本时按当前正文导出，请求不含 versions', async () => {
    const wrapper = mountDialog()
    await wrapper.get('.export-open').trigger('click')
    await flushPromises()
    await clickPrimary(wrapper)

    const options = exportMock.mock.calls[0][1] as Record<string, unknown>
    expect(options.versions).toBeUndefined()
    expect(options.contents).toBeTypeOf('object')
    wrapper.unmount()
  })
})
describe('ExportDialog 导出业务错误提示', () => {
  async function exportAndToast(error: unknown): Promise<string> {
    exportMock.mockRejectedValue(error)
    const wrapper = mountDialog()
    await wrapper.get('.export-open').trigger('click')
    await flushPromises()
    await clickPrimary(wrapper)
    const text = wrapper.get('.toast').text()
    wrapper.unmount()
    return text
  }

  it('MISSING_COMPLIANCE_SNAPSHOT 提示恢复该版本并重跑合规', async () => {
    const toast = await exportAndToast(
      new ApiError('MISSING_COMPLIANCE_SNAPSHOT', '该版本缺少合规快照', {}, 422),
    )
    expect(toast).toContain('恢复该版本并重跑合规')
  })

  it('VERSION_NOT_FOUND 提示版本不存在', async () => {
    const toast = await exportAndToast(
      new ApiError('VERSION_NOT_FOUND', '版本不存在', {}, 422),
    )
    expect(toast).toContain('历史版本不存在')
  })

  it('COMPLIANCE_PENDING 展示带 pending 数的风险提示', async () => {
    const toast = await exportAndToast(
      new ApiError('COMPLIANCE_PENDING', '仍有风险', { pending: 3 }, 422),
    )
    expect(toast).toContain('还有 3 项红黄风险待处理')
  })
})