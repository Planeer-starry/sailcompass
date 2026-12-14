<template>
  <button v-if="showLauncher && !hotkeyHelpOpen" type="button" class="hotkey-fab" aria-label="查看键盘快捷键"
    title="键盘快捷键 (?)" @click="openHelp">
    ?
  </button>
  <dialog v-if="hotkeyHelpOpen" ref="panel" class="hotkey-help" aria-labelledby="hotkey-help-title"
    @cancel.prevent="closeHelp" @click.self="closeHelp">
    <h2 id="hotkey-help-title">键盘快捷键</h2>
    <ul class="hotkey-list">
      <li v-for="item in items" :key="item.keys">
        <span class="hotkey-keys">
          <kbd v-for="part in item.parts" :key="part">{{ part }}</kbd>
        </span>
        <span class="hotkey-desc">{{ item.description }}</span>
      </li>
    </ul>
    <p class="hotkey-note">快捷键在输入框内不触发（提交表单的 {{ mod }} + Enter 除外）。</p>
    <button type="button" class="action-button hotkey-close" @click="closeHelp">关闭</button>
  </dialog>
</template>

<script setup lang="ts">
/**
 * 快捷键帮助浮层：列出全部全局快捷键；右下角「?」按钮与 Cmd/Ctrl + / 均可打开；
 * Esc（焦点陷阱）或点击遮罩关闭。Mac 显示 ⌘，Windows/Linux 显示 Ctrl。
 */
import { computed, nextTick, ref, watch } from 'vue'
import { useFocusTrap } from '@/composables/useFocusTrap'
import { hotkeyHelpOpen, toggleHotkeyHelp } from '@/composables/globalHotkeys'
import { modifierLabel } from '@/composables/useHotkeys'

withDefaults(defineProps<{ showLauncher?: boolean }>(), { showLauncher: true })

const panel = ref<HTMLDialogElement | null>(null)
const mod = modifierLabel()
useFocusTrap(panel, hotkeyHelpOpen, closeHelp)

// <dialog> 挂载后需显式 showModal() 才可见（v-if 只控制 DOM 挂载，dialog 默认 display:none）；
// jsdom 等测试环境未实现 showModal，降级为设置 open 属性（仅影响测试环境）。
watch(hotkeyHelpOpen, async (open) => {
  if (!open) return
  await nextTick()
  const dialog = panel.value
  if (!dialog || dialog.open) return
  try {
    dialog.showModal()
  } catch {
    dialog.setAttribute('open', '')
  }
})

interface HelpEntry { keys: string; parts: string[]; description: string }

const items = computed<HelpEntry[]>(() => [
  { keys: `${mod}+K`, parts: [mod, 'K'], description: '打开全局搜索' },
  { keys: `${mod}+Enter`, parts: [mod, 'Enter'], description: '提交当前表单' },
  { keys: 'Esc', parts: ['Esc'], description: '关闭弹窗、抽屉或搜索' },
  { keys: `${mod}+/`, parts: [mod, '/'], description: '打开本帮助' },
  { keys: 'G H', parts: ['G', 'H'], description: '回到首页' },
  { keys: 'G W', parts: ['G', 'W'], description: '前往工作台' },
])

function openHelp(): void {
  hotkeyHelpOpen.value = true
}

function closeHelp(): void {
  if (hotkeyHelpOpen.value) toggleHotkeyHelp()
}
</script>

<style scoped>
.hotkey-fab {
  position: fixed;
  z-index: 29;
  inset-block-end: calc(var(--sp-4) + env(safe-area-inset-bottom));
  inset-inline-start: max(var(--sp-4), env(safe-area-inset-left));
  display: grid;
  place-items: center;
  width: var(--h-control);
  height: var(--h-control);
  padding: 0;
  border: 1px solid #fff;
  border-radius: 50%;
  background: linear-gradient(128deg, #fcfdff, #dbeaff);
  box-shadow: 0 10px 26px #173e7430, 0 3px 8px #173e7412;
  color: var(--c-primary);
  font: inherit;
  font-weight: 720;
  cursor: pointer;
}
@media (max-width: 767px) {
  .hotkey-fab { inset-block-end: calc(82px + env(safe-area-inset-bottom)); }
}
.hotkey-fab:hover { background: var(--c-selected); }
.hotkey-fab:focus-visible { outline: none; box-shadow: var(--focus-ring); }

.hotkey-help {
  width: min(420px, calc(100vw - 48px));
  padding: var(--sp-6);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-card);
  box-shadow: var(--shadow-panel);
  color: var(--c-ink);
}
.hotkey-help::backdrop { background: #173e7430; }

h2 { margin: 0 0 var(--sp-4); font-size: var(--fs-section); line-height: var(--lh-section); }

.hotkey-list {
  display: grid;
  gap: var(--sp-2);
  margin: 0;
  padding: 0;
  list-style: none;
}
.hotkey-list li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  padding: var(--sp-2) var(--sp-3);
  border-radius: var(--r-control);
  background: var(--bento-tint);
}
.hotkey-keys { display: inline-flex; flex: none; gap: var(--sp-1); }
kbd {
  min-width: 30px;
  padding: 2px var(--sp-2);
  border: 1px solid var(--c-line);
  border-radius: 7px;
  background: #fff;
  color: var(--c-ink);
  font-family: inherit;
  font-size: 12px;
  font-weight: 650;
  text-align: center;
}
.hotkey-desc { min-width: 0; overflow-wrap: anywhere; color: var(--c-ink-2); }

.hotkey-note { margin: var(--sp-4) 0 0; color: var(--c-ink-2); font-size: 13px; }
.hotkey-close { margin-top: var(--sp-3); }
</style>
