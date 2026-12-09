import { onBeforeUnmount } from 'vue'

/**
 * 组件级键盘快捷键注册：
 * - 统一在 window keydown 上注册 / 注销（组件卸载时自动清理）；
 * - 支持组合键（Mac 为 Cmd，Windows/Linux 为 Ctrl，统一称主修饰键）；
 * - 默认在输入框（input / textarea / select / contenteditable）内不触发，除非 allowInInput。
 */

export interface HotkeyBinding {
  /** 主键名，统一小写比较：字母 'k'、特殊键 'enter' / 'escape' / 'arrowup' 等 */
  key: string
  /** 主修饰键：Mac 上为 Cmd(⌘)，Windows/Linux 上为 Ctrl */
  mod?: boolean
  shift?: boolean
  alt?: boolean
  /** 焦点位于输入框内时是否仍触发（如 Cmd+Enter 提交当前表单） */
  allowInInput?: boolean
  /** 命中后的回调；框架层已 preventDefault */
  handler: (event: KeyboardEvent) => void
}

const EDITABLE_SELECTOR = 'input:not([type="hidden"]), textarea, select, [contenteditable="true"]'

/** 判断按键目标是否为文本输入控件（输入框内不触发快捷键的基础判定）。 */
export function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  // jsdom 下部分元素的 isContentEditable 可能返回 undefined，统一收敛为布尔值。
  return Boolean(target.matches(EDITABLE_SELECTOR) || target.isContentEditable)
}

/** 当前平台是否为 Apple（用于 ⌘ / Ctrl 的自动检测与显示）。 */
export function isMacPlatform(): boolean {
  if (typeof navigator === 'undefined') return false
  const source = navigator.platform ?? navigator.userAgent
  return /mac|iphone|ipad|ipod/i.test(source)
}

/** 主修饰键的显示文案：Mac 显示 ⌘，Windows/Linux 显示 Ctrl。 */
export function modifierLabel(): string {
  return isMacPlatform() ? '⌘' : 'Ctrl'
}

function modPressed(event: KeyboardEvent): boolean {
  return isMacPlatform() ? event.metaKey : event.ctrlKey
}

/** 单个按键事件与绑定规则的精确匹配（主修饰键/Shift/Alt 与另一侧修饰键均参与判定）。 */
export function matchesBinding(event: KeyboardEvent, binding: HotkeyBinding): boolean {
  if (event.defaultPrevented) return false
  if ((binding.mod === true) !== modPressed(event)) return false
  // Mac 上按 Ctrl 或 Windows 上按 Cmd 时不应命中（避免跨平台修饰键误触）。
  if (isMacPlatform() ? event.ctrlKey : event.metaKey) return false
  if ((binding.shift === true) !== event.shiftKey) return false
  if ((binding.alt === true) !== event.altKey) return false
  return event.key.toLowerCase() === binding.key.toLowerCase()
}

/**
 * 在组件 setup 中注册一组快捷键，组件卸载时自动从 window 注销。
 * 多个绑定按顺序匹配，命中第一个后停止。
 */
export function useHotkeys(bindings: readonly HotkeyBinding[]): void {
  function onKeyDown(event: KeyboardEvent): void {
    for (const binding of bindings) {
      if (!matchesBinding(event, binding)) continue
      if (!binding.allowInInput && isEditableTarget(event.target)) return
      event.preventDefault()
      binding.handler(event)
      return
    }
  }

  window.addEventListener('keydown', onKeyDown)
  onBeforeUnmount(() => window.removeEventListener('keydown', onKeyDown))
}