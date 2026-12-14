<template>
  <details ref="disclosure" name="workspace-tools" class="workspace-search" :class="{ 'workspace-search--hero': hero }" @toggle="syncDisclosure" @keydown.esc.stop="close(true)">
    <summary ref="trigger" class="action-icon" :aria-label="`${searchLabel} ${searchShortcut}`"
      :aria-expanded="open" :aria-controls="shown ? 'workspace-search-panel' : undefined" @click.prevent="toggleSearch">
      <AppIcon name="search" /><span>{{ searchLabel }}</span><kbd aria-hidden="true">{{ searchShortcut }}</kbd>
    </summary>
    <div v-if="shown" id="workspace-search-panel" ref="panel" class="search-panel" :inert="!open" :data-open="open">
      <div class="search-content">
        <div class="search-row">
          <label class="visually-hidden" for="workspace-query">搜索产品、类目或功能</label>
          <AppIcon class="search-field-icon" name="search" />
          <input id="workspace-query" ref="field" v-model="query" type="search" maxlength="60" placeholder="例如 保温杯、合规、翻译" @keydown.enter="selectFirstResult" />
          <button type="button" class="action-icon close-search" aria-label="关闭搜索" @click="close(true)"><AppIcon name="close" /></button>
        </div>
        <p v-if="loading" role="status">正在搜索产品和类目…</p>
        <p v-else-if="error" role="status">产品和类目搜索暂不可用，可继续搜索功能。</p>
        <p v-else-if="query.trim() && !links.length" role="status">暂无匹配的结果。</p>
        <ul v-if="links.length" ref="results">
          <li v-for="item in links" :key="item.to + item.title">
            <RouterLink class="action-card" :to="item.to" @click="close()">
              <span><strong>{{ item.title }}</strong><small>{{ item.subtitle }}</small></span>
              <AppIcon name="arrow" />
            </RouterLink>
          </li>
        </ul>
      </div>
    </div>
  </details>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { searchWorkspace, type SearchMatch } from '@/api/endpoints/dashboard'
import AppIcon from '@/components/common/AppIcon.vue'
import { reportEntries } from '@/data/dashboard'
import { registerOverlayClose, registerSearchToggle } from '@/composables/globalHotkeys'
import { aiWorkspaceLink, homeLink, skillsLink } from '@/components/layout/navLinks'

const props = defineProps<{ hero?: boolean }>()
const searchLabel = computed(() => props.hero ? '你今天想完成什么？' : '搜索产品、类目或功能')

const shortcuts = [
  ...reportEntries,
  { ...homeLink, keywords: '品牌首页 产品演示 保温杯样例' },
  { ...aiWorkspaceLink, keywords: 'AI工作台 工作区 商品项目 最近任务 工具中心' },
  { label: '报告工作台', to: '/report', keywords: '新建报告 生成资料 表单' },
  { label: '小罗盘问答', to: '/ask', keywords: '智能 问答' },
  { label: '多语翻译', to: '/translate', keywords: '文档 OCR' },
  { label: '智能生图', to: '/image', keywords: '图片 生成' },
  { label: '选品策略', to: '/strategies', keywords: '选品 验证' },
  { label: '销量预测与选品', to: '/sales-forecast', keywords: '市场 趋势 上架 试卖 热卖 预测 选品' },
  { label: '仓库风险', to: '/warehouse-risk', keywords: '库存 仓库 缺货 积压 补货 税费 税务 SKU' },
  { label: '草稿箱', to: '/drafts', keywords: '报告草稿 自动保存 继续编辑' },
  { label: '近期运营动态', to: '/activity', keywords: '通知 报告 活动' },
  { label: '专业版', to: '/plans', keywords: '套餐 升级' },
  { ...skillsLink, keywords: '设置 技能 清单 导入 Skill 提示词 指数评分' },
  { label: '设置', to: '/settings', keywords: '账号 模型 API' },
]
const query = ref('')
const searchShortcut = /Mac/i.test(navigator.platform) ? '⌘ K' : 'Ctrl K'
const disclosure = ref<HTMLDetailsElement>()
const trigger = ref<HTMLElement>()
const panel = ref<HTMLElement>()
const field = ref<HTMLInputElement>()
const results = ref<HTMLUListElement>()
const open = ref(false)
const shown = ref(false)
let morph: Animation | undefined
const remote = ref<SearchMatch[]>([])
const loading = ref(false)
const error = ref(false)

const links = computed(() => {
  const needle = query.value.trim().toLocaleLowerCase()
  const local = (needle ? shortcuts.filter((item) => (item.label + ' ' + item.keywords).toLocaleLowerCase().includes(needle)) : shortcuts.slice(0, 5))
    .map(({ to, label }) => ({ to, title: label, subtitle: '功能' }))
  const data = remote.value.flatMap((item) => {
    if (item.kind === 'product' && item.task_id) return [{ to: `/report/${encodeURIComponent(item.task_id)}`, title: item.title, subtitle: item.subtitle || '产品报告' }]
    if (item.kind === 'category' && item.category) return [{ to: `/report?category=${encodeURIComponent(item.category)}`, title: item.title, subtitle: '商品类目' }]
    return []
  })
  return [...local, ...data]
})

function selectFirstResult(event: KeyboardEvent) {
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  results.value?.querySelector('a')?.click()
}

function animatePanel(expanding: boolean): Animation | undefined {
  const node = panel.value
  const source = trigger.value
  if (!node || !source || !node.animate || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return

  const start = morph && getComputedStyle(node)
  const current = start && { transform: start.transform, borderRadius: start.borderRadius, opacity: start.opacity }
  morph?.cancel()
  const panelBox = node.getBoundingClientRect()
  const triggerBox = source.getBoundingClientRect()
  if (!panelBox.width || !panelBox.height) return

  if (props.hero && (triggerBox.bottom <= 72 || triggerBox.top >= window.innerHeight)) return

  const pill = {
    transform: `translate(${triggerBox.left - panelBox.left}px, ${triggerBox.top - panelBox.top}px) scale(${triggerBox.width / panelBox.width}, ${triggerBox.height / panelBox.height})`,
    borderRadius: `${Math.min(50, 50 * triggerBox.height / triggerBox.width)}% / 50%`,
    opacity: .85,
  }
  const surface = { transform: 'none', borderRadius: getComputedStyle(node).borderRadius, opacity: 1 }
  morph = node.animate(expanding ? [current || pill, surface] : [current || surface, pill], {
    duration: expanding ? 420 : 220,
    easing: expanding ? 'cubic-bezier(.18, .82, .24, 1.12)' : 'cubic-bezier(.42, 0, .55, 1)',
    fill: 'forwards',
  })
  const animation = morph
  animation.onfinish = () => {
    if (morph !== animation) return
    if (!expanding) resetDisclosure()
    else {
      animation.cancel()
      morph = undefined
    }
  }
  return animation
}

async function toggleSearch(): Promise<void> {
  if (open.value) {
    close(true)
    return
  }
  if (!disclosure.value) return
  disclosure.value.open = true
  open.value = true
  shown.value = true
  await nextTick()
  if (!open.value) return
  animatePanel(true)
  field.value?.focus({ preventScroll: true })
}

function resetDisclosure(): void {
  morph?.cancel()
  morph = undefined
  open.value = false
  shown.value = false
  if (disclosure.value) disclosure.value.open = false
}

function syncDisclosure(): void {
  if (!disclosure.value?.open) resetDisclosure()
}

function close(refocus = false): void {
  if (!open.value) return
  if (refocus) trigger.value?.focus({ preventScroll: true })
  open.value = false
  if (!animatePanel(false)) resetDisclosure()
}

function dismissOnOutsidePress(event: PointerEvent): void {
  if (event.target instanceof Node && !disclosure.value?.contains(event.target)) close()
}

// 快捷键桥接：Cmd/Ctrl + K 切换搜索、Esc 关闭栈顶浮层（全局层在 globalHotkeys.ts）。
const unregisterHotkeyBridge = [
  registerSearchToggle(toggleSearch),
  registerOverlayClose(() => {
    if (!open.value) return false
    close(true)
    return true
  }),
]

onMounted(() => document.addEventListener('pointerdown', dismissOnOutsidePress, true))
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', dismissOnOutsidePress, true)
  for (const unregister of unregisterHotkeyBridge) unregister()
  morph?.cancel()
})

watch([open, query], ([visible, value], _, onCleanup) => {
  if (!visible) return
  remote.value = []
  error.value = false
  loading.value = false
  const needle = value.trim()
  if (!needle) return
  const request = new AbortController()
  loading.value = true
  const timer = window.setTimeout(async () => {
    try {
      const result = await searchWorkspace(needle, request.signal)
      if (!request.signal.aborted) remote.value = Array.isArray(result?.results) ? result.results : []
    } catch {
      if (!request.signal.aborted) error.value = true
    } finally {
      if (!request.signal.aborted) loading.value = false
    }
  }, 250)
  onCleanup(() => { window.clearTimeout(timer); request.abort() })
})
</script>

<style scoped>
summary { display: flex; align-items: center; gap: var(--sp-2); min-height: var(--h-control); width: clamp(240px, 25vw, 380px); padding-inline: var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--surface-feature-card); color: var(--c-ink-2); cursor: pointer; white-space: nowrap; list-style: none; }
summary kbd { margin-inline-start: auto; padding-inline: var(--sp-1); border: 1px solid var(--c-selected-line); border-radius: 5px; background: var(--c-card); color: var(--c-ink-2); font: 11px/19px var(--font-stack); }
@media (max-width: 1023px) { summary kbd { display: none; } }
summary .app-icon { color: var(--c-primary); }
summary::-webkit-details-marker { display: none; }
.search-panel {
  --search-edge: var(--workspace-gutter);
  position: absolute;
  z-index: 1;
  top: calc(50% - var(--h-control) / 2);
  inset-inline-start: var(--search-edge);
  width: min(480px, calc(100% - var(--search-edge) * 2));
  max-height: min(70dvh, 420px);
  overflow: auto;
  overscroll-behavior: contain;
  padding: var(--sp-3);
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  box-shadow: var(--shadow-panel);
  transform-origin: top left;
}
.search-content { display: grid; gap: var(--sp-2); }
.search-panel[data-open="false"] { pointer-events: none; }
.search-row { position: relative; display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: var(--sp-2); }
.search-field-icon { position: absolute; z-index: 1; inset-inline-start: var(--sp-3); color: var(--c-primary); pointer-events: none; }
input { width: 100%; min-height: var(--h-control); padding: 0 var(--sp-2) 0 calc(var(--sp-3) + 26px); border: 1px solid var(--c-input-line); border-radius: var(--r-control); font: inherit; }
.close-search { display: grid; place-items: center; width: var(--h-control); min-height: var(--h-control); padding: 0; border: 1px solid var(--c-line); border-radius: var(--r-control); color: var(--c-primary); background: var(--c-selected); cursor: pointer; }
ul { display: grid; gap: var(--sp-1); margin: 0; padding: 0; list-style: none; }
p { margin: 0; color: var(--c-ink-2); }
a { display: flex; align-items: center; justify-content: space-between; gap: var(--sp-2); padding: var(--sp-2); min-height: var(--h-control); border: 1px solid var(--c-line); border-radius: var(--r-control); background-color: #f5faff; color: var(--c-ink); text-decoration: none; overflow-wrap: anywhere; }
a:is(:hover, :active), summary:is(:hover, :active) { border-color: var(--c-selected-line); }
a:is(:hover, :active) { background-color: var(--c-selected); }
a .app-icon { color: var(--c-primary); }
small { display: block; color: var(--c-ink-2); }
input:focus-visible, a:focus-visible, summary:focus-visible, .close-search:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.close-search:hover { border-color: var(--c-selected-line); }
@media (prefers-reduced-motion: no-preference) {
  .search-content { transition: opacity 100ms var(--ease-arrive); }
  .search-panel[data-open="true"] .search-content { animation: search-content-arrival 260ms 100ms var(--ease-arrive) both; }
  .search-panel[data-open="false"] .search-content { opacity: 0; }
  @keyframes search-content-arrival {
    from { opacity: 0; translate: 0 -5px; }
    to { opacity: 1; translate: 0 0; }
  }
}
@media (max-width: 920px) { summary span { display: none; } summary { justify-content: center; width: var(--h-control); padding: 0; } }
@media (max-width: 767px) { .search-panel { --search-edge: var(--sp-4); } }
@media (min-width: 768px) {
  .workspace-search { position: relative; }
  .search-panel { --search-edge: 0px; top: 0; width: 480px; }
}
.workspace-search--hero { position: relative; width: min(100%, 430px); }
.workspace-search--hero summary { justify-content: start; width: 100%; padding-inline: var(--sp-3); border-color: var(--c-selected-line); }
.workspace-search--hero summary span { display: inline; }
/* Keep the home search visible after scrolling and above phone controls. */
.workspace-search--hero .search-panel {
  position: fixed;
  inset: clamp(84px, 15dvh, 140px) 0 auto;
  margin-inline: auto;
  width: min(520px, calc(100% - 32px));
  max-height: min(420px, calc(100dvh - clamp(84px, 15dvh, 140px) - 78px - env(safe-area-inset-bottom)));
  z-index: 4;
  box-shadow: 0 20px 56px -12px #123c5c55, 0 0 0 100vmax #123c5c27;
}
.workspace-search--hero .search-row { position: sticky; top: 0; z-index: 1; background: var(--c-card); }
</style>
