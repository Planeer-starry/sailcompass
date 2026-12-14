import { ref } from 'vue'
import type { Router } from 'vue-router'
import { isEditableTarget, isMacPlatform } from './useHotkeys'

/**
 * 全局键盘快捷键：
 * - Cmd/Ctrl + K   打开全局搜索（WorkspaceSearch 注册桥接）
 * - Cmd/Ctrl + Enter 提交当前表单（页面级注册，输入框内也触发）
 * - Esc            关闭栈顶浮层（搜索 / 帮助浮层；抽屉用原生 dialog 的 Esc）
 * - Cmd/Ctrl + /   打开快捷键帮助浮层
 * - G + H / G + W  Vim 风格序列键：回首页 / 去工作台
 *
 * 约束：不抢浏览器原生快捷键（不占用 Cmd+T/W/N 等）；
 * 焦点在输入框内时除显式允许（Cmd/Ctrl+Enter）外一律不触发。
 */

/** 快捷键帮助浮层的显示状态（HotkeyHelp.vue 与「?」按钮共用）。 */
export const hotkeyHelpOpen = ref(false)

export function toggleHotkeyHelp(): void {
  hotkeyHelpOpen.value = !hotkeyHelpOpen.value
}

// —— 桥接注册表：页面组件把自己浮层 / 表单的打开与关闭能力注册进来 ——

type SearchToggle = () => void
type OverlayCloser = () => boolean
type FormSubmitter = () => void

let searchToggle: SearchToggle | null = null
const overlayClosers: OverlayCloser[] = []
const formSubmitters: FormSubmitter[] = []

/** 注册全局搜索的开关动作（WorkspaceSearch 挂载时调用），返回注销函数。 */
export function registerSearchToggle(toggle: SearchToggle): () => void {
  searchToggle = toggle
  return () => { if (searchToggle === toggle) searchToggle = null }
}

/** 注册一个浮层关闭动作：浮层已打开时执行关闭并返回 true，未打开返回 false。后注册者优先关闭。 */
export function registerOverlayClose(closer: OverlayCloser): () => void {
  overlayClosers.push(closer)
  return () => {
    const index = overlayClosers.indexOf(closer)
    if (index >= 0) overlayClosers.splice(index, 1)
  }
}

/** 注册当前页面主表单的提交动作（页面卸载时注销，保证快捷键只在页面级生效）。 */
export function registerFormSubmit(submit: FormSubmitter): () => void {
  formSubmitters.push(submit)
  return () => {
    const index = formSubmitters.indexOf(submit)
    if (index >= 0) formSubmitters.splice(index, 1)
  }
}

function closeTopOverlay(): boolean {
  for (let index = overlayClosers.length - 1; index >= 0; index -= 1) {
    if (overlayClosers[index]()) return true
  }
  return false
}

function submitActiveForm(): boolean {
  if (!formSubmitters.length) return false
  formSubmitters[formSubmitters.length - 1]()
  return true
}

const SEQUENCE_WINDOW = 600

let activeListener: ((event: KeyboardEvent) => void) | null = null

/** 在应用根组件安装全局 keydown 监听（App.vue setup 调用）；重复安装时替换旧监听保持单实例。 */
export function installGlobalHotkeys(router: Router): void {
  if (activeListener) window.removeEventListener('keydown', activeListener)
  const sequence = { armed: false, at: 0 }
  const isMac = isMacPlatform()

  function onKeyDown(event: KeyboardEvent): void {
    if (event.defaultPrevented || event.isComposing || event.repeat || document.querySelector('dialog[open]')) return
    const key = event.key.toLowerCase()
    const inEditable = isEditableTarget(event.target)
    const otherMod = isMac ? event.ctrlKey : event.metaKey

    // Esc：关闭栈顶浮层。焦点在输入框内时交给组件自身的 Esc 行为（搜索框 / dialog 原生）。
    if (key === 'escape' && !event.metaKey && !event.ctrlKey && !event.altKey && !event.shiftKey) {
      if (!inEditable && closeTopOverlay()) event.preventDefault()
      return
    }

    const mod = isMac ? event.metaKey : event.ctrlKey
    if (mod && !otherMod && !event.altKey) {
      if (key === 'k' && !event.shiftKey) {
        if (inEditable) return
        event.preventDefault()
        searchToggle?.()
        return
      }
      if (key === 'enter') {
        // 提交当前表单允许在输入框内触发（textarea 内 Cmd+Enter 提交是常规交互）。
        if (submitActiveForm()) event.preventDefault()
        return
      }
      if (key === '/' || key === '?') {
        event.preventDefault()
        toggleHotkeyHelp()
        return
      }
      return
    }

    if (inEditable || event.metaKey || event.ctrlKey || event.altKey) {
      sequence.armed = false
      return
    }

    // Vim 风格 G 序列：G 之后短时间按 H（首页）/ W（工作台）跳转。
    const now = Date.now()
    if (key === 'g' && !event.shiftKey) {
      sequence.armed = true
      sequence.at = now
      return
    }
    if (sequence.armed && now - sequence.at <= SEQUENCE_WINDOW) {
      sequence.armed = false
      if (key === 'h' && !event.shiftKey) {
        event.preventDefault()
        void router.push({ name: 'UserHome' })
        return
      }
      if (key === 'w' && !event.shiftKey) {
        event.preventDefault()
        void router.push({ name: 'Workbench' })
        return
      }
      return
    }
    sequence.armed = false
  }

  activeListener = onKeyDown
  window.addEventListener('keydown', onKeyDown)
}
