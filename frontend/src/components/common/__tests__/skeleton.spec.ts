import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import Skeleton from '../Skeleton.vue'

describe('Skeleton', () => {
  it('按 count 渲染对应数量的骨架块，应用 width/height/rounded 内联样式', () => {
    const wrapper = mount(Skeleton, { props: { count: 4, width: '100%', height: '52px', rounded: '11px' } })
    const blocks = wrapper.findAll('.skeleton-block')
    expect(blocks).toHaveLength(4)
    const style = blocks[0].attributes('style') ?? ''
    expect(style).toContain('width: 100%')
    expect(style).toContain('height: 52px')
    expect(style).toContain('border-radius: 11px')
  })

  it('默认渲染 1 个块并对辅助技术隐藏（容器 aria-hidden）', () => {
    const wrapper = mount(Skeleton)
    expect(wrapper.findAll('.skeleton-block')).toHaveLength(1)
    expect(wrapper.get('.skeleton').attributes('aria-hidden')).toBe('true')
    const style = wrapper.get('.skeleton-block').attributes('style') ?? ''
    expect(style).toContain('width: 100%')
    expect(style).toContain('height: 14px')
    expect(style).toContain('border-radius: 8px')
  })

  it('渲染多块骨架时不含依次入场的延迟标记（全部同一步调 shimmer）', () => {
    const wrapper = mount(Skeleton, { props: { count: 3 } })
    for (const block of wrapper.findAll('.skeleton-block')) {
      expect(block.attributes('style')).not.toContain('animation-delay')
      expect(block.attributes('style')).not.toContain('--block-delay')
    }
  })
})