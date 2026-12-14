<template>
  <section id="home-demo" class="demo" :class="{ 'has-interacted': interacted }" aria-labelledby="home-demo-title">
    <header class="demo-head">
      <h2 id="home-demo-title"><AppIcon name="box" /> 产品演示</h2>
      <span class="market">{{ reportExample.platform }} · {{ reportExample.market }}站</span>
    </header>
    <div ref="switcher" class="demo-tabs" role="group" aria-label="选择演示内容"
      :style="{ '--demo-index': activeIndex }" @keydown="moveBetweenViews">
      <button v-for="view in views" :key="view.id" :aria-pressed="active === view.id"
        aria-controls="home-demo-content" type="button" @click="choose(view.id)">{{ view.label }}</button>
    </div>
    <div id="home-demo-content" class="demo-content" aria-live="polite" aria-atomic="true">
      <figure v-if="active === 'image'" class="product-photo">
        <img :src="bottle" alt="冰川蓝保温杯配深蓝提手杯盖的棚拍示例" width="900" height="600">
        <figcaption>AI 生成素材示例 · 棚拍主图</figcaption>
      </figure>
      <div v-else class="case-body">
        <figure class="case-photo">
          <img :src="bottle" alt="冰川蓝保温杯示例" width="900" height="600">
          <figcaption>示例商品</figcaption>
        </figure>
        <div v-if="active === 'input'" class="case-copy">
          <h3>{{ reportExample.product }}</h3>
          <dl>
            <div><dt>工厂提供的规格</dt>
              <dd class="specs"><span v-for="fact in facts" :key="fact">{{ fact }}</span></dd>
            </div>
            <div><dt>主要卖点</dt><dd>{{ reportExample.selling_points }}</dd></div>
          </dl>
          <button type="button" class="next-view" @click="choose('listing', true)">查看标题如何取材 <AppIcon name="arrow" /></button>
        </div>
        <div v-else-if="active === 'listing'" class="case-copy">
          <h3>英文标题草稿</h3>
          <p lang="en" class="listing-preview">
            <button type="button" v-bind="claimProps('capacity')" @click="claim = 'capacity'">500 mL</button>
            <button type="button" v-bind="claimProps('wall')" @click="claim = 'wall'">Double-Wall</button>
            Water Bottle, <button type="button" v-bind="claimProps('steel')" @click="claim = 'steel'">316 Stainless Steel</button>
          </p>
          <div id="demo-proof" class="proof">
            <small>点选下划线词组，查看原文</small>
            <strong :key="claim"><AppIcon name="link" /> {{ sources[claim] ?? '未找到对应资料，请人工核对' }}</strong>
          </div>
          <button type="button" class="next-view" @click="choose('review', true)">可以写「保温 24 小时」吗？ <AppIcon name="arrow" /></button>
        </div>
        <div v-else class="case-copy">
          <h3 class="risk-title"><AppIcon name="shield" /> 缺少时长依据</h3>
          <p>假设标题写了「保温 24 小时」，工厂只提供了「双层隔热」，没有时长测试记录。</p>
          <button type="button" class="explain-risk" :aria-expanded="showAdvice" aria-controls="demo-advice"
            @click="showAdvice = !showAdvice">{{ showAdvice ? '收起处理建议' : '查看处理建议' }} <AppIcon name="chevron" /></button>
          <small v-show="showAdvice" id="demo-advice">补充测试报告，或删去时长。改稿后重新核验当前版本；待处理的红黄风险会阻止导出。</small>
        </div>
      </div>
    </div>
    <footer>
      <RouterLink v-if="active === 'image'" class="demo-link nav-underlined" :to="{ name: 'ImageStudio' }">
        <span class="nav-underline">打开智能生图</span> <AppIcon name="arrow" />
      </RouterLink>
      <RouterLink v-else class="demo-link nav-underlined" :to="{ name: 'Workbench', query: { example: '1' } }"
        aria-describedby="demo-prepare">
        <span class="nav-underline">用保温杯示例试一遍</span> <AppIcon name="arrow" />
      </RouterLink>
      <small v-if="active !== 'image'" id="demo-prepare" class="visually-hidden">先填入资料，确认后生成。</small>
      <a class="demo-link guide-link" href="/assets/judge-guide.html"><AppIcon name="book" /> 3 分钟导览</a>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'
import { reportExample } from '@/data/reportExample'
import bottle from '@/assets/commuter-bottle-demo.webp'

const views = [
  { id: 'input', label: '商品资料' }, { id: 'listing', label: '上架文案' },
  { id: 'review', label: '风险复核' }, { id: 'image', label: '商品图片' },
] as const
type View = typeof views[number]['id']
const route = useRoute()
const active = ref<View>('input')
const activeIndex = computed(() => views.findIndex(view => view.id === active.value))
const showAdvice = ref(false)
const interacted = ref(false)
const switcher = ref<HTMLElement>()
const facts = reportExample.params.split(/[，,]/u).map(fact => fact.trim()).filter(Boolean)
const sources = {
  capacity: facts.find(fact => fact.includes('500 mL')),
  wall: reportExample.selling_points.split('、').find(fact => fact.includes('双层隔热')),
  steel: facts.find(fact => fact.includes('316 不锈钢')),
}
type Claim = keyof typeof sources
const claim = ref<Claim>('capacity')
function claimProps(item: Claim) {
  return { 'aria-pressed': claim.value === item, 'aria-controls': 'demo-proof' }
}

// Only allow named sample views. Links from the guide never select or load a real task.
watch(() => route.query.demo, value => {
  active.value = views.find(view => view.id === value)?.id ?? 'input'
  showAdvice.value = false
}, { immediate: true })

function choose(view: View, moveFocus = false) {
  interacted.value = true
  active.value = view
  if (moveFocus) switcher.value?.querySelectorAll('button')[activeIndex.value]?.focus({ preventScroll: true })
}

function moveBetweenViews(event: KeyboardEvent) {
  if (event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return
  const buttons = switcher.value?.querySelectorAll('button')
  if (!buttons || !(event.target instanceof HTMLButtonElement)) return
  const index = Array.from(buttons).indexOf(event.target)
  const target = event.key === 'ArrowRight' ? (index + 1) % views.length
    : event.key === 'ArrowLeft' ? (index + views.length - 1) % views.length
    : event.key === 'Home' ? 0 : event.key === 'End' ? views.length - 1 : -1
  if (target === -1) return
  event.preventDefault()
  choose(views[target].id, true)
}
</script>

<style scoped>
.demo {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 13px;
  min-width: 0;
  padding: clamp(16px, 1.6vw, 23px) clamp(16px, 1.6vw, 23px) 10px;
  color: var(--glacier-ink);
  border: 1px solid #c4dfed;
  border-radius: 21px;
  background: rgb(255 255 255 / 97%);
  box-shadow: 0 16px 36px -14px rgb(17 81 118 / 22%), 0 2px 6px rgb(17 81 118 / 4%);
}
.demo-head, h2, footer, .demo-link, .risk-title, .explain-risk { display: flex; align-items: center; gap: 8px; }
.demo-head, footer { justify-content: space-between; flex-wrap: wrap; }
h2, h3, dl, dd, figure, p { margin: 0; }
h2 { font-size: 18px; line-height: 1.5; }
h2 .app-icon { width: 21px; height: 21px; color: var(--c-primary); }
.market { font-size: 13px; font-weight: 650; color: #225f76; }
.demo-tabs { position: relative; isolation: isolate; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); padding: 3px; background: #eff7fb; border-radius: 12px; }
button { border: 0; background: transparent; color: var(--c-ink-2); font: inherit; cursor: pointer; }
.demo-tabs button { min-height: 42px; padding: 0 3px; border-radius: 9px; font-weight: 650; font-size: 14px; }
.demo-tabs::before { content: ''; position: absolute; z-index: -1; inset: 3px auto 3px 3px; width: calc((100% - 6px) / 4); transform: translateX(calc(var(--demo-index) * 100%)); border-radius: 9px; background: white; box-shadow: 0 2px 6px #225f7621, inset 0 0 0 1px #c9e3f0; }
.demo-tabs button[aria-pressed="true"] { color: #0c5077; }
.demo-tabs button:hover { color: var(--c-primary-hover); }
.demo-content { min-width: 0; overflow-wrap: anywhere; }
.case-body { display: grid; grid-template-columns: minmax(0, 37%) minmax(0, 1fr); gap: clamp(12px, 1.5vw, 21px); min-height: 232px; }
figure { position: relative; border-radius: 13px; overflow: hidden; background: #c9e5f0; }
figure img { display: block; position: absolute; width: 100%; height: 100%; object-fit: cover; }
figcaption { position: absolute; bottom: 8px; left: 8px; padding: 2px 8px; border-radius: 6px; background: #f6fdfff2; color: #235571; font-size: 12px; font-weight: 600; }
.product-photo { height: 232px; }
.product-photo img { object-fit: contain; }
.case-copy { min-width: 0; display: grid; align-content: center; gap: 7px; padding: 4px 0; }
h3 { font-size: clamp(16px, 1.3vw, 19px); line-height: 1.45; }
dl { display: grid; gap: 10px; }
dl div { display: grid; gap: 3px; }
dt, small { color: var(--c-ink-2); line-height: 1.6; font-size: 13px; }
dd { font-weight: 550; line-height: 1.65; }
.specs { display: flex; flex-wrap: wrap; gap: 5px; }
.specs span { padding: 3px 8px; color: #145475; background: #edf7fc; border-radius: 6px; font-size: 14px; font-weight: 650; }
@media (max-width: 500px) {
  .specs { gap: 4px; }
  .specs span { font-size: 12px; padding: 2px 5px; }
}
.listing-preview { font-weight: 620; font-size: 16px; line-height: 1.75; }
.listing-preview button { display: inline; text-align: start; padding: 0 2px; color: #0c597e; text-decoration: underline dotted; text-underline-offset: 4px; border-radius: 4px; }
.listing-preview button[aria-pressed="true"] { background: #d5f0fb; text-decoration-style: solid; }
.proof { display: grid; gap: 2px; border-inline-start: 3px solid #388da9; padding: 5px 9px; background: #f1f9fd; border-radius: 0 8px 8px 0; }
.proof strong { display: flex; gap: 5px; align-items: center; font-size: 14px; color: #165776; }
.next-view { display: inline-flex; justify-self: start; align-items: center; gap: 4px; min-height: 36px; padding: 0; text-align: left; font-size: 14px; font-weight: 650; color: #0b6474; }
.next-view:hover, .guide-link:hover { text-decoration: underline; text-underline-offset: 3px; }
.risk-title { color: var(--c-yellow); }
.explain-risk { justify-self: start; min-height: 40px; border-radius: 8px; padding: 4px 10px; color: var(--c-primary); background: var(--glacier-wash); font-weight: 650; }
.explain-risk[aria-expanded="true"] .app-icon { transform: rotate(90deg); }
footer { border-top: 1px solid var(--glacier-line); padding-top: 4px; }
.demo-link { min-height: 44px; color: var(--c-primary); font-weight: 700; text-decoration: none; }
.guide-link { gap: 5px; color: #2b607a; font-size: 14px; }
@media (prefers-reduced-motion: no-preference) {
  .demo-tabs::before { transition: transform 310ms cubic-bezier(.18, .83, .23, 1); }
  .has-interacted :is(.case-copy, .product-photo) { animation: reveal-copy 260ms var(--ease-arrive) both; }
  .proof strong, #demo-advice { animation: reveal-copy 190ms var(--ease-arrive) both; }
  .next-view .app-icon, .explain-risk .app-icon { transition: transform 240ms var(--ease-arrive); }
  .next-view:hover .app-icon { transform: translateX(3px); }
}
@keyframes reveal-copy { from { opacity: .45; translate: 0 6px; } to { opacity: 1; translate: none; } }
@media (prefers-reduced-motion: reduce) {
  .demo-tabs::before, .demo :is(button, a, .app-icon) { transition-property: none; }
}
:is(button, a):focus-visible { outline: 2px solid var(--c-primary); outline-offset: 2px; }
@media (min-width: 768px) and (max-width: 980px), (max-width: 500px) {
  .demo { padding: 14px 12px 8px; gap: 11px; }
  .demo-tabs button { font-size: 13px; padding-inline: 0; min-height: 44px; }
  .case-body { grid-template-columns: minmax(0, 33%) minmax(0, 1fr); min-height: 202px; }
  footer { gap: 2px; }
  .demo-link { font-size: 13px; gap: 4px; }
  .next-view { font-size: 13px; line-height: 1.5; }
  .listing-preview button { min-height: 30px; }
  .proof strong, .proof small { font-size: 12px; }
  h2 { font-size: 16px; }
  dd, .case-copy p { font-size: 14px; line-height: 1.55; }
  .case-copy, dl { gap: 6px; }
  figcaption { font-size: 11px; left: 4px; bottom: 4px; }
}
@media (max-width: 359px) {
  .demo-tabs button { font-size: 12px; }
  .guide-link .app-icon { display: none; }
  .demo-link { font-size: 12px; gap: 2px; }
  .case-body { grid-template-columns: minmax(0, 1fr); }
  .case-photo { height: 132px; }
  .case-photo img { object-fit: contain; }
}
</style>
