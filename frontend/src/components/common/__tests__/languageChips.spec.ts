import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import LanguageChips from '@/components/common/LanguageChips.vue'
import type { CatalogLanguage } from '@/api/endpoints/catalog'

// M41 B1：目标语言列表折叠交互（默认 6 项 + 更多按钮、已选优先、搜索过滤、展开/收起）。
// 组件契约不变：toggle 事件与 limit 禁用逻辑维持原行为，仅展示层折叠。

function makeLanguages(count: number): CatalogLanguage[] {
  return Array.from({ length: count }, (_, index) => ({
    value: `lang-${index}`,
    zh: `语言${index}`,
  }))
}

interface ChipsOverrides {
  languages?: CatalogLanguage[]
  selected?: string[]
  limit?: number
  collapseAfter?: number
}

function mountChips(overrides: ChipsOverrides = {}) {
  return mount(LanguageChips, {
    props: {
      languages: overrides.languages ?? makeLanguages(32),
      selected: overrides.selected ?? [],
      limit: overrides.limit ?? 3,
      collapseAfter: overrides.collapseAfter ?? 6,
    },
  })
}

function chipTexts(wrapper: ReturnType<typeof mountChips>): string[] {
  return wrapper.findAll('.lang-chip').map((chip) => chip.text())
}

describe('LanguageChips 长列表折叠', () => {
  it('默认折叠：只显示前 6 项，并出现“更多（还有 N 项）”按钮', () => {
    const wrapper = mountChips()
    expect(chipTexts(wrapper)).toHaveLength(6)
    expect(chipTexts(wrapper)).toEqual(['语言0', '语言1', '语言2', '语言3', '语言4', '语言5'])
    const more = wrapper.get('.lang-more')
    expect(more.text()).toContain('更多（还有 26 项）')
    expect(more.attributes('aria-expanded')).toBe('false')
  })

  it('点击“更多”展开全部语言，按钮切换为“收起语言列表”', async () => {
    const wrapper = mountChips()
    await wrapper.get('.lang-more').trigger('click')
    expect(chipTexts(wrapper)).toHaveLength(32)
    const toggle = wrapper.get('.lang-more')
    expect(toggle.text()).toContain('收起语言列表')
    expect(toggle.attributes('aria-expanded')).toBe('true')
  })

  it('展开后点击“收起”恢复折叠视图（回到 6 项）', async () => {
    const wrapper = mountChips()
    await wrapper.get('.lang-more').trigger('click')
    await wrapper.get('.lang-more').trigger('click')
    expect(chipTexts(wrapper)).toHaveLength(6)
    expect(wrapper.get('.lang-more').text()).toContain('更多（还有 26 项）')
  })

  it('已选语言在折叠时仍然显示且排在最前（不看折叠状态）', () => {
    const wrapper = mountChips({ selected: ['lang-30'] })
    const texts = chipTexts(wrapper)
    expect(texts).toContain('语言30')
    expect(texts[0]).toBe('语言30')
    // 1 个已选 + 6 个未选名额
    expect(texts).toHaveLength(7)
    expect(wrapper.get('.lang-more').text()).toContain('更多（还有 25 项）')
  })

  it('搜索框按中文名过滤，且搜索中隐藏更多/收起按钮', async () => {
    const wrapper = mountChips()
    await wrapper.get('.lang-search').setValue('语言3')
    const texts = chipTexts(wrapper)
    // 命中：语言3、语言30、语言31
    expect(texts).toEqual(['语言3', '语言30', '语言31'])
    expect(wrapper.find('.lang-more').exists()).toBe(false)
  })

  it('清空搜索后恢复折叠视图', async () => {
    const wrapper = mountChips()
    const search = wrapper.get('.lang-search')
    await search.setValue('语言3')
    await search.setValue('')
    expect(chipTexts(wrapper)).toHaveLength(6)
    expect(wrapper.get('.lang-more').text()).toContain('更多（还有 26 项）')
  })

  it('短列表（≤折叠阈值）不出现搜索框与更多按钮，保持平铺', () => {
    const wrapper = mountChips({ languages: makeLanguages(6) })
    expect(wrapper.find('.lang-search').exists()).toBe(false)
    expect(wrapper.find('.lang-more').exists()).toBe(false)
    expect(chipTexts(wrapper)).toHaveLength(6)
  })

  it('点击语言芯片仍按原契约发出 toggle 事件（业务逻辑不变）', async () => {
    const wrapper = mountChips({ selected: ['lang-0'], limit: 3 })
    const chips = wrapper.findAll('.lang-chip')
    await chips[0].trigger('click')
    await chips[1].trigger('click')
    expect(wrapper.emitted('toggle')).toEqual([['lang-0'], ['lang-1']])
    // limit 禁用逻辑不变：未选中且已到上限的芯片 disabled
    const limited = mountChips({ selected: ['lang-0', 'lang-1', 'lang-2'], limit: 3 })
    const disabledStates = limited.findAll('.lang-chip').map((chip) => chip.attributes('disabled'))
    expect(disabledStates[0]).toBeUndefined()
    expect(disabledStates[3]).toBeDefined()
  })
})