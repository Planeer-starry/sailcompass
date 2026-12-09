import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import HotkeyHelp from '../HotkeyHelp.vue'
import { hotkeyHelpOpen } from '@/composables/globalHotkeys'
import { isMacPlatform } from '@/composables/useHotkeys'

describe('HotkeyHelp', () => {
  it('关闭时显示右下角「?」按钮，点击打开帮助浮层', async () => {
    hotkeyHelpOpen.value = false
    const wrapper = mount(HotkeyHelp)
    expect(wrapper.find('.hotkey-help').exists()).toBe(false)
    const fab = wrapper.get('.hotkey-fab')
    expect(fab.attributes('aria-label')).toBe('查看键盘快捷键')
    await fab.trigger('click')
    await nextTick()
    expect(hotkeyHelpOpen.value).toBe(true)
    wrapper.unmount()
  })

  it('打开时渲染浮层并列出全部快捷键，关闭按钮可关闭', async () => {
    hotkeyHelpOpen.value = true
    const wrapper = mount(HotkeyHelp)
    const panel = wrapper.get('.hotkey-help')
    expect(panel.get('#hotkey-help-title').text()).toBe('键盘快捷键')
    const items = wrapper.findAll('.hotkey-list li')
    expect(items.map((item) => item.text())).toEqual([
      expect.stringContaining('打开全局搜索'),
      expect.stringContaining('提交当前表单'),
      expect.stringContaining('关闭弹窗、抽屉或搜索'),
      expect.stringContaining('打开本帮助'),
      expect.stringContaining('回到首页'),
      expect.stringContaining('前往工作台'),
    ])
    await wrapper.get('.hotkey-close').trigger('click')
    expect(hotkeyHelpOpen.value).toBe(false)
    wrapper.unmount()
  })

  it('主修饰键按平台显示：Mac 显示 ⌘，其他平台显示 Ctrl', async () => {
    hotkeyHelpOpen.value = true
    const wrapper = mount(HotkeyHelp)
    const mod = isMacPlatform() ? '⌘' : 'Ctrl'
    expect(wrapper.findAll('.hotkey-keys kbd')[0].text()).toBe(mod)
    wrapper.unmount()
  })
})