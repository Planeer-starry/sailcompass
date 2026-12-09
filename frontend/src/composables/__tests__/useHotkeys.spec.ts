import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { defineComponent, h } from 'vue'
import { isEditableTarget, isMacPlatform, matchesBinding, modifierLabel, useHotkeys, type HotkeyBinding } from '../useHotkeys'

/** 在 window 上派发一个 keydown 事件（可指定目标元素模拟焦点位置）。 */
function fireKey(init: { key: string; ctrlKey?: boolean; metaKey?: boolean; shiftKey?: boolean; altKey?: boolean; target?: HTMLElement }): KeyboardEvent {
  const event = new KeyboardEvent('keydown', {
    key: init.key,
    ctrlKey: init.ctrlKey === true,
    metaKey: init.metaKey === true,
    shiftKey: init.shiftKey === true,
    altKey: init.altKey === true,
    bubbles: true,
    cancelable: true,
  })
  Object.defineProperty(event, 'target', { value: init.target ?? document.body })
  window.dispatchEvent(event)
  return event
}

function inputTarget(): HTMLInputElement {
  const input = document.createElement('input')
  input.type = 'text'
  return input
}

describe('useHotkeys 基础匹配', () => {
  it('主修饰键按平台自动检测：非 Mac 平台用 Ctrl 触发，Mac 平台用 Cmd 触发', () => {
    const binding: HotkeyBinding = { key: 'k', mod: true, handler: () => undefined }
    const ctrlEvent = new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, cancelable: true })
    const cmdEvent = new KeyboardEvent('keydown', { key: 'k', metaKey: true, cancelable: true })
    const macExpected = isMacPlatform()
    expect(matchesBinding(ctrlEvent, binding)).toBe(!macExpected)
    expect(matchesBinding(cmdEvent, binding)).toBe(macExpected)
    expect(modifierLabel()).toBe(macExpected ? '⌘' : 'Ctrl')
  })

  it('另一侧修饰键被按下时不命中（避免跨平台修饰键误触）', () => {
    const binding: HotkeyBinding = { key: 'k', mod: true, handler: () => undefined }
    // 非 Mac 平台（jsdom 默认）下同时按 Ctrl+Cmd 不应命中
    const bothEvent = new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, metaKey: true, cancelable: true })
    expect(matchesBinding(bothEvent, binding)).toBe(false)
    expect(matchesBinding(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, shiftKey: true, cancelable: true }), binding)).toBe(false)
    expect(matchesBinding(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, altKey: true, cancelable: true }), binding)).toBe(false)
  })

  it('焦点在输入框/文本域/可编辑元素内时判定为可编辑目标', () => {
    expect(isEditableTarget(inputTarget())).toBe(true)
    expect(isEditableTarget(document.createElement('textarea'))).toBe(true)
    const editable = document.createElement('div')
    editable.setAttribute('contenteditable', 'true')
    expect(isEditableTarget(editable)).toBe(true)
    expect(isEditableTarget(document.createElement('button'))).toBe(false)
    expect(isEditableTarget(document.body)).toBe(false)
  })
})

describe('useHotkeys 组件注册', () => {
  const Host = defineComponent({
    props: { bindings: { type: Array as () => HotkeyBinding[], required: true } },
    setup(props) {
      useHotkeys(props.bindings)
      return () => h('div', 'host')
    },
  })

  it('组件挂载期间命中快捷键并阻止默认行为', () => {
    const handler = vi.fn()
    const wrapper = mount(Host, { props: { bindings: [{ key: 'k', mod: true, handler }] } })
    const event = fireKey({ key: 'k', ctrlKey: true })
    expect(handler).toHaveBeenCalledTimes(1)
    expect(event.defaultPrevented).toBe(true)
    wrapper.unmount()
  })

  it('组件卸载后注销：同一按键不再触发回调', () => {
    const handler = vi.fn()
    const wrapper = mount(Host, { props: { bindings: [{ key: 'k', mod: true, handler }] } })
    wrapper.unmount()
    fireKey({ key: 'k', ctrlKey: true })
    expect(handler).not.toHaveBeenCalled()
  })

  it('焦点在输入框内时不触发（除非 allowInInput），并跳过同键位其余处理', () => {
    const handler = vi.fn()
    const allowed = vi.fn()
    const wrapper = mount(Host, { props: { bindings: [
      { key: 'k', mod: true, handler },
      { key: 'enter', mod: true, allowInInput: true, handler: allowed },
    ] } })
    const input = inputTarget()
    fireKey({ key: 'k', ctrlKey: true, target: input })
    expect(handler).not.toHaveBeenCalled()
    // 输入框内 Cmd/Ctrl+Enter 提交表单属于显式允许的例外
    fireKey({ key: 'enter', ctrlKey: true, target: input })
    expect(allowed).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })
})