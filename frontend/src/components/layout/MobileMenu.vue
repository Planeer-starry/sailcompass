<template>
  <div class="mobile-menu">
    <nav class="bottom-nav" aria-label="底部导航">
      <RouterLink
        v-for="link in primaryLinks"
        :key="link.to"
        class="bottom-link nav-underlined"
        :class="{ 'bottom-link--active': link.to === homeLink.to && route?.path === '/' }"
        :to="link.to"
        :aria-haspopup="link.to === '/ask' ? 'dialog' : undefined"
        :data-assistant-entry="link.to === '/ask' || undefined"
        @click.capture="opensAssistant($event, link.to) && emit('open-assistant')"
      >
        <AppIcon :name="link.icon" />
        <span class="nav-underline">{{ link.short }}</span>
      </RouterLink>
      <button
        class="bottom-link hamburger nav-underlined"
        type="button"
        aria-haspopup="dialog"
        :aria-expanded="open"
        :aria-controls="open ? 'mobile-drawer' : undefined"
        @click="open = true"
      >
        <AppIcon name="tools" />
        <span class="nav-underline">工具</span>
      </button>
    </nav>

    <Transition name="drawer">
      <div v-if="open" class="drawer-backdrop" @click.self="close">
        <section id="mobile-drawer" ref="drawer" class="drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
          <header class="drawer-head">
            <h2 id="drawer-title">工具与支持</h2>
            <button type="button" class="close-button" aria-label="关闭工具抽屉" @click="close">
              <AppIcon name="close" />
            </button>
          </header>
          <nav class="tool-groups" aria-label="移动工具导航">
            <section v-for="group in toolGroups" :key="group.label" class="tool-group">
              <h3>{{ group.label }}</h3>
              <ul class="tool-list">
                <li v-for="link in group.links" :key="link.to">
                  <RouterLink class="tool-link action-card nav-underlined" :to="link.to" @click="close">
                    <span class="tool-icon"><AppIcon :name="link.icon" /></span>
                    <span class="nav-underline">{{ link.label }}</span>
                  </RouterLink>
                </li>
                <template v-if="group.label === '账号与帮助'">
                  <li><button type="button" class="tool-link" aria-haspopup="dialog" @click="openSuggestion">
                    <span class="tool-icon"><AppIcon name="chat" /></span>提建议
                  </button></li>
                  <li><button type="button" class="tool-link" aria-haspopup="dialog" @click="openKeyboardHelp">
                    <span class="tool-icon"><AppIcon :name="workspaceIcons.help" /></span>键盘快捷键
                  </button></li>
                </template>
              </ul>
            </section>
          </nav>
        </section>
      </div>
    </Transition>
  </div>
  <ProductSuggestion ref="suggestion" :show-launcher="false" />
</template>

<script setup lang="ts">
import { inject, nextTick, ref, watch } from 'vue'
import { RouterLink, routeLocationKey } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'
import ProductSuggestion from '@/components/report/ProductSuggestion.vue'
import { hotkeyHelpOpen } from '@/composables/globalHotkeys'
import { workspaceIcons } from '@/data/workspaceIcons'
import { useFocusTrap } from '@/composables/useFocusTrap'
import { reportEntries, reportHubLinks } from '@/data/dashboard'
import { aiWorkspaceLink, homeLink, navGroups, opensAssistant, plansLink, reportWorkbenchLink } from './navLinks'

const emit = defineEmits<{ 'open-assistant': [] }>()

const primaryLinks = [
  { ...homeLink, short: '首页' },
  { ...aiWorkspaceLink, short: 'AI 工作台' },
  { ...navGroups[1].links[0], short: '小罗盘' },
]
const toolGroups = [
  { label: '报告审阅', links: [reportWorkbenchLink, reportEntries[0], ...reportHubLinks] },
  { label: '出海工具', links: navGroups[1].links.slice(1) },
  { label: '账号与帮助', links: [plansLink, ...navGroups[2].links] },
]
const route = inject(routeLocationKey, null)
const open = ref(false)
const drawer = ref<HTMLElement | null>(null)
const suggestion = ref<InstanceType<typeof ProductSuggestion>>()

useFocusTrap(drawer, open, close)
watch(() => route?.fullPath, close)

function close(): void {
  open.value = false
}

async function openSuggestion(): Promise<void> {
  close()
  await nextTick()
  suggestion.value?.show()
}

async function openKeyboardHelp(): Promise<void> {
  close()
  await nextTick()
  hotkeyHelpOpen.value = true
}
</script>

<style scoped>
.mobile-menu {
  display: none;
}

@media (max-width: 1023px) {
  .mobile-menu {
    display: contents;
  }
}

.bottom-nav {
  position: fixed;
  inset: auto 0 0;
  z-index: 25;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  align-items: center;
  padding: 6px max(12px, env(safe-area-inset-right)) calc(6px + env(safe-area-inset-bottom)) max(12px, env(safe-area-inset-left));
  background: color-mix(in srgb, var(--c-card) 96%, transparent);
  border-top: 1px solid var(--c-line);
  box-shadow: 0 -5px 20px rgb(16 38 48 / 7%);
  backdrop-filter: blur(12px);
}

.bottom-link {
  display: grid;
  place-items: center;
  justify-self: center;
  align-content: center;
  gap: 3px;
  width: min(100%, 78px);
  min-height: 48px;
  padding: 3px;
  border: 0;
  border-radius: 12px;
  background: transparent;
  color: var(--c-ink-2);
  font: inherit;
  font-size: 12px;
  line-height: 16px;
  text-decoration: none;
  cursor: pointer;
}

.bottom-link .app-icon {
  width: 20px;
  height: 20px;
}

.bottom-link:is(:hover, .router-link-active, .bottom-link--active, [aria-expanded='true']) {
  color: var(--c-primary);
  background: var(--c-selected);
}

.bottom-link:is(.router-link-active, .bottom-link--active) {
  font-weight: 700;
}

.drawer-backdrop {
  position: fixed;
  inset: 0;
  z-index: 52;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  background: rgb(16 38 48 / 46%);
}

.drawer {
  transform-origin: bottom center;
  width: min(100%, 520px);
  max-height: 85dvh;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 16px 20px calc(20px + env(safe-area-inset-bottom));
  border-radius: 24px 24px 0 0;
  background: var(--surface-feature-card);
  box-shadow: var(--shadow-panel);
}

.drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}

.drawer-head h2 {
  margin: 0;
  font-size: var(--fs-section);
}
.tool-groups { display: grid; gap: var(--sp-4); }
.tool-group h3 { margin: 0 0 var(--sp-2); color: var(--c-ink-2); font-size: var(--fs-body); }

.close-button {
  display: grid;
  width: 44px;
  height: 44px;
  place-items: center;
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  cursor: pointer;
}

.tool-list {
  display: grid;
  grid-template-columns: repeat(2,minmax(0,1fr));
  gap: var(--sp-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.tool-link {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: var(--sp-2);
  min-height: 54px;
  padding: var(--sp-1) var(--sp-2);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  text-decoration: none;
  overflow-wrap: anywhere;
}
button.tool-link { width: 100%; text-align: start; font: inherit; cursor: pointer; }

.tool-link:hover,
.close-button:hover {
  background: var(--c-selected);
}

.tool-icon {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 10px;
  background: var(--surface-emblem);
  color: var(--c-primary);
}

.tool-icon .app-icon { width: 20px; height: 20px; }

.bottom-link:focus-visible,
.tool-link:focus-visible,
.close-button:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.drawer-enter-active { transition: opacity var(--motion-enter); }
.drawer-leave-active { transition: opacity var(--motion-exit); pointer-events: none; }
.drawer-enter-active .drawer { transition: transform var(--motion-enter); }
.drawer-leave-active .drawer { transition: transform var(--motion-exit); }

.drawer-enter-from,
.drawer-leave-to {
  opacity: 0;
}

.drawer-enter-from .drawer,
.drawer-leave-to .drawer {
  transform: translateY(20px) scale(.987);
}

:global(body.chat-input-active .bottom-nav) {
  visibility: hidden;
}
</style>
