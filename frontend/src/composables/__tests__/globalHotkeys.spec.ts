import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { Router } from 'vue-router'
import {
  hotkeyHelpOpen,
  installGlobalHotkeys,
  registerFormSubmit,
  registerOverlayClose,
  registerSearchToggle,
} from '../globalHotkeys'

/**
 * globalHotkeys 是模块级单例（一个 window keydown 监听 + 注册表）。
 * 本文件安装一次，用例之间通过注销函数与显式复位管理状态。
 */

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

const routerStub = { push: vi.fn() } as unknown as Router
const unregisters: Array<() => void> = []

installGlobalHotkeys(routerStub)

beforeEach(() => {
  vi.clearAllMocks()
  for (const unregister of unregisters.splice(0)) unregister()
  hotkeyHelpOpen.value = false
  // 复位可能残留的 G 序列状态（按一个无关键使序列 disarm）
  fireKey({ key: 'z' })
})

describe('globalHotkeys', () => {
  it('Ctrl/Cmd + K 打开全局搜索：调用 WorkspaceSearch 注册的开关', () => {
    const toggle = vi.fn()
    unregisters.push(registerSearchToggle(toggle))
    fireKey({ key: 'k', ctrlKey: true })
    expect(toggle).toHaveBeenCalledTimes(1)
    // 注销后同一按键不再触发
    for (const unregister of unregisters.splice(0)) unregister()
    fireKey({ key: 'k', ctrlKey: true })
    expect(toggle).toHaveBeenCalledTimes(1)
  })

  it('焦点在输入框内时 Ctrl/Cmd + K 不触发（不抢输入框的键）', () => {
    const toggle = vi.fn()
    unregisters.push(registerSearchToggle(toggle))
    fireKey({ key: 'k', ctrlKey: true, target: inputTarget() })
    expect(toggle).not.toHaveBeenCalled()
  })

  it('Ctrl/Cmd + Enter 提交当前表单，输入框内同样生效', () => {
    const submit = vi.fn()
    unregisters.push(registerFormSubmit(submit))
    // 页面普通区域触发
    fireKey({ key: 'enter', ctrlKey: true })
    expect(submit).toHaveBeenCalledTimes(1)
    // 输入框内触发（textarea 里 Cmd+Enter 提交是常规交互）
    fireKey({ key: 'enter', ctrlKey: true, target: inputTarget() })
    expect(submit).toHaveBeenCalledTimes(2)
  })

  it('Esc 关闭栈顶浮层：后注册的优先关闭，无可关闭浮层时不拦截', () => {
    const first = vi.fn(() => true)
    const second = vi.fn(() => false)
    unregisters.push(registerOverlayClose(first))
    unregisters.push(registerOverlayClose(second))
    fireKey({ key: 'escape' })
    expect(second).toHaveBeenCalledTimes(1)
    // second 未打开（返回 false），继续向栈底查找并关闭已打开的 first
    expect(first).toHaveBeenCalledTimes(1)
    // 输入框内的 Esc 交给组件自身行为，不触发全局关闭（调用次数不新增）
    fireKey({ key: 'escape', target: inputTarget() })
    expect(first).toHaveBeenCalledTimes(1)
    expect(second).toHaveBeenCalledTimes(1)
    for (const unregister of unregisters.splice(0)) unregister()
    const event = fireKey({ key: 'escape' })
    // 注销后不再有关闭回调被调用，也不拦截浏览器默认行为
    expect(first).toHaveBeenCalledTimes(1)
    expect(event.defaultPrevented).toBe(false)
  })

  it('Ctrl/Cmd + / 打开快捷键帮助浮层', () => {
    expect(hotkeyHelpOpen.value).toBe(false)
    fireKey({ key: '/', ctrlKey: true })
    expect(hotkeyHelpOpen.value).toBe(true)
    fireKey({ key: '/', ctrlKey: true })
    expect(hotkeyHelpOpen.value).toBe(false)
  })

  it('G + H / G + W 序列键：回首页 / 去工作台，非序列键后失效', () => {
    fireKey({ key: 'g' })
    fireKey({ key: 'h' })
    expect(routerStub.push).toHaveBeenCalledWith({ name: 'UserHome' })
    fireKey({ key: 'g' })
    fireKey({ key: 'w' })
    expect(routerStub.push).toHaveBeenCalledWith({ name: 'Workbench' })
    // 单独按 H 不触发跳转
    fireKey({ key: 'h' })
    expect(routerStub.push).toHaveBeenCalledTimes(2)
  })

  it('输入框内的 G 序列不触发路由跳转', () => {
    const input = inputTarget()
    fireKey({ key: 'g', target: input })
    fireKey({ key: 'h', target: input })
    expect(routerStub.push).not.toHaveBeenCalled()
  })
})
