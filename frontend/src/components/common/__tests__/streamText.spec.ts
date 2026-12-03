import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import StreamText from '../StreamText.vue'

describe('StreamText', () => {
  it('追加内容时复用已显示的行，只给新行安排显现动效', async () => {
    const wrapper = mount(StreamText, { props: { content: '第一' } })
    const first = wrapper.get('.stream-line').element

    await wrapper.setProps({ content: '第一行\r\n\r\n第二行\n第三' })

    const lines = wrapper.findAll('.stream-line')
    expect(lines.map((line) => line.text())).toEqual(['第一行', '第二行', '第三'])
    expect(lines[0].element).toBe(first)
    const delay = (index: number) => Number.parseInt((lines[index].element as HTMLElement).style.getPropertyValue('--line-delay'))
    expect(delay(2) - delay(1)).toBe(45)
    expect(wrapper.element.textContent).toBe('第一行\n\n第二行\n第三')

    await wrapper.setProps({ content: '第一行\r\n\r\n第二行\n第三行' })
    expect(wrapper.findAll('.stream-line')[2].element).toBe(lines[2].element)
  })

  it('重新开始生成时使用新的行节点', async () => {
    const wrapper = mount(StreamText, { props: { content: '上一轮' } })
    const previousLine = wrapper.get('.stream-line').element

    await wrapper.setProps({ content: '新一轮' })

    expect(wrapper.get('.stream-line').element).not.toBe(previousLine)
    expect(wrapper.text()).toBe('新一轮')
  })
})
