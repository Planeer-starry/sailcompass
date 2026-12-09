import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import ErrorBanner from '../ErrorBanner.vue'

describe('ErrorBanner', () => {
  it('渲染错误消息与错误码，无 retry 时不显示重试按钮', () => {
    const wrapper = mount(ErrorBanner, { props: { code: 'VALIDATION_ERROR', message: '输入有误，请检查后重试。' } })
    expect(wrapper.get('.banner-message').text()).toBe('输入有误，请检查后重试。')
    expect(wrapper.get('.banner-code').text()).toBe('VALIDATION_ERROR')
    expect(wrapper.find('.banner-retry').exists()).toBe(false)
    // 区域级错误横条以 role="alert" 暴露给辅助技术
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
  })

  it('提供 retry 后显示重试按钮，点击无参调用重试回调', async () => {
    const retry = vi.fn()
    const wrapper = mount(ErrorBanner, { props: { message: '暂时无法读取报告。', retry } })
    await wrapper.get('.banner-retry').trigger('click')
    expect(retry).toHaveBeenCalledTimes(1)
    // 不把 click 事件对象透传给页面侧处理函数
    expect(retry).toHaveBeenCalledWith()
  })

  it('不提供 retry 时区域错误只展示消息本身', () => {
    const wrapper = mount(ErrorBanner, { props: { message: '暂时无法预览文案，可打开报告重试。' } })
    expect(wrapper.text()).toContain('暂时无法预览文案，可打开报告重试。')
    expect(wrapper.find('.banner-retry').exists()).toBe(false)
  })
})