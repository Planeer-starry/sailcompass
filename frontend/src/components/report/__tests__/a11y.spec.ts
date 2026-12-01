import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'

vi.mock('@/api/endpoints/catalog', () => ({ getCatalog: vi.fn() }))
vi.mock('@/api/endpoints/export', () => ({ exportTask: vi.fn() }))

import { getCatalog, type CatalogResponse } from '@/api/endpoints/catalog'
import { exportTask } from '@/api/endpoints/export'
import { ApiError } from '@/api/client'
import type { TaskInfo, TaskSections } from '@/api/endpoints/tasks'
import { useTaskStore } from '@/stores/task'
import ProductForm from '@/components/workbench/ProductForm.vue'
import ExportDialog from '@/components/report/ExportDialog.vue'
import ComplianceCard from '@/components/compliance/ComplianceCard.vue'
import type { ComplianceRow } from '@/api/endpoints/tasks'

const mockedCatalog = vi.mocked(getCatalog)
const mockedExport = vi.mocked(exportTask)

const CATALOG: CatalogResponse = {
  version: 'a11y',
  categories: ['家居生活'],
  platforms: [{ group: '主流平台', items: ['Amazon'] }],
  markets: [{ group: '北美', items: ['美国'] }],
  languages: [{ value: 'English', zh: '英语' }],
  defaults: { 美国: 'English' },
}

const INFO: TaskInfo = {
  product: '保温杯',
  selling_points: '12 小时保温',
  params: '500ml',
  category: '家居生活',
  platform: 'Amazon',
  market: '美国',
  languages: ['English'],
}

const SECTIONS: TaskSections = {
  insight: '## 市场机会',
  listing: '## 商品标题',
  compliance: '## 合规提示',
  quality: '## 质检结论',
}

function makeRow(level: string, key: string): ComplianceRow {
  return {
    item: '认证声明',
    risk_level: level,
    basis: 'FDA 21 CFR 101',
    action: '补充标签声明',
    need_verify: '是',
    action_status: '待处理',
    row_key: key,
  }
}

function findButton(wrapper: VueWrapper, text: string) {
  const found = wrapper.findAll('button').find((item) => item.text() === text)
  if (!found) throw new Error(`未找到按钮：${text}`)
  return found
}

let mounted: VueWrapper[] = []

function mountForm(info: TaskInfo = INFO): VueWrapper {
  const wrapper = mount(ProductForm, {
    props: { modelValue: info },
    global: { plugins: [createPinia()] },
    attachTo: document.body,
  })
  mounted.push(wrapper)
  return wrapper
}

function mountExport(): VueWrapper {
  const wrapper = mount(ExportDialog, {
    props: { taskId: 'task-1', sections: SECTIONS },
    global: { plugins: [createPinia()] },
    attachTo: document.body,
  })
  mounted.push(wrapper)
  return wrapper
}

beforeEach(() => {
  document.body.innerHTML = ''
  mounted = []
  setActivePinia(createPinia())
  useTaskStore().pending = 0
  mockedCatalog.mockReset()
  mockedCatalog.mockResolvedValue(CATALOG)
  mockedExport.mockReset()
  Object.defineProperty(URL, 'createObjectURL', { value: vi.fn(() => 'blob:a11y'), configurable: true })
  Object.defineProperty(URL, 'revokeObjectURL', { value: vi.fn(), configurable: true })
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
})

afterEach(() => {
  for (const wrapper of mounted) wrapper.unmount()
  mounted = []
})

describe('Toast 可访问性', () => {
  it('导出成功 toast 为 role=status + aria-live=polite', async () => {
    mockedExport.mockResolvedValue({ blob: new Blob(['x']), filename: 'report.docx' })
    const wrapper = mountExport()
    await flushPromises()

    await wrapper.find('.export-open').trigger('click')
    await findButton(wrapper, '导出').trigger('click')
    await flushPromises()

    const toast = wrapper.find('.toast')
    expect(toast.exists()).toBe(true)
    expect(toast.attributes('role')).toBe('status')
    expect(toast.attributes('aria-live')).toBe('polite')
    expect(toast.text()).toContain('已导出')
  })

  it('导出失败 toast 为 role=alert 立即播报', async () => {
    mockedExport.mockRejectedValue(new ApiError('compliance_pending', '还有 2 项红黄风险待处理', null, 422))
    const wrapper = mountExport()
    await flushPromises()

    await wrapper.find('.export-open').trigger('click')
    await findButton(wrapper, '导出').trigger('click')
    await flushPromises()

    const toast = wrapper.find('.toast')
    expect(toast.attributes('role')).toBe('alert')
    expect(toast.attributes('aria-live')).toBe('assertive')
    expect(toast.text()).toBe('还有 2 项红黄风险待处理')
  })
})

describe('Modal 焦点陷阱', () => {
  it('打开清空确认后聚焦首个按钮，Tab 在模态内循环，ESC 关闭并归还焦点', async () => {
    const wrapper = mountForm()
    await flushPromises()
    const trigger = findButton(wrapper, '清空资料')

    // 真实点击会先把焦点放到触发按钮，测试里手动补上以验证「关闭归还」。
    ;(trigger.element as HTMLElement).focus()
    await trigger.trigger('click')
    await nextTick()
    expect(document.activeElement?.textContent?.trim()).toBe('取消')

    const dialog = wrapper.find('[role="dialog"]').element as HTMLElement
    const items = Array.from(dialog.querySelectorAll<HTMLElement>('button'))
    const first = items[0]
    const last = items[items.length - 1]

    last.focus()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', bubbles: true }))
    expect(document.activeElement).toBe(first)

    first.focus()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Tab', shiftKey: true, bubbles: true }))
    expect(document.activeElement).toBe(last)

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await nextTick()
    expect(wrapper.find('[role="dialog"]').exists()).toBe(false)
    expect(document.activeElement).toBe(trigger.element)
  })

  it('导出对话框打开聚焦关闭按钮，ESC 关闭并把焦点还给触发按钮', async () => {
    const wrapper = mountExport()
    await flushPromises()
    const trigger = wrapper.find('.export-open')

    ;(trigger.element as HTMLElement).focus()
    await trigger.trigger('click')
    await nextTick()
    expect(document.activeElement).toBe(wrapper.find('.dialog-close').element)

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await nextTick()
    expect(wrapper.find('.dialog').exists()).toBe(false)
    expect(document.activeElement).toBe(trigger.element)
  })
})

describe('风险徽标文字', () => {
  it.each([
    ['红', 'level-red'],
    ['黄', 'level-yellow'],
    ['绿', 'level-ok'],
  ])('等级 %s 以可见文字 + 颜色类呈现', (level, cls) => {
    const wrapper = mount(ComplianceCard, {
      props: { row: makeRow(level, `rk-${level}`) },
      attachTo: document.body,
    })
    mounted.push(wrapper)

    const badge = wrapper.find('.level-badge')
    expect(badge.text()).toBe(level)
    expect(badge.attributes('aria-label')).toBe(`风险等级：${level}`)
    expect(wrapper.find('.compliance-card').classes()).toContain(cls)
  })
})