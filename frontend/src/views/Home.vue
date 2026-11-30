<template>
  <section class="home">
    <header class="hero">
      <h1 class="title">出海罗盘工作台</h1>
      <p class="lead">
        填写一次产品资料，即可生成市场洞察、上架文案、合规检查与质检报告。
      </p>
    </header>

    <div class="entrances">
      <router-link
        v-for="e in entrances"
        :key="e.title"
        :to="e.to"
        class="entrance"
      >
        <span class="entrance-icon" aria-hidden="true">{{ e.icon }}</span>
        <span class="entrance-title">{{ e.title }}</span>
        <span class="entrance-desc">{{ e.desc }}</span>
      </router-link>
    </div>

    <section class="steps">
      <h2 class="section-title">生成流程</h2>
      <ol class="step-list">
        <li v-for="s in steps" :key="s.no" class="step">
          <span class="step-no">{{ s.no }}</span>
          <span class="step-title">{{ s.title }}</span>
          <span class="step-desc">{{ s.desc }}</span>
        </li>
      </ol>
    </section>

    <section v-if="lastTask" class="last">
      <h2 class="section-title">继续上次结果</h2>
      <router-link :to="`/report/${lastTask.id}`" class="last-card">
        <span class="last-product">{{ lastTask.info.product || '未命名任务' }}</span>
        <span class="last-meta">{{ lastTask.status }} · {{ formatTime(lastTask.created) }}</span>
        <span class="last-arrow">继续 →</span>
      </router-link>
    </section>

    <nav class="aux">
      <span class="aux-label">更多工具</span>
      <router-link
        v-for="a in auxLinks"
        :key="a.to"
        :to="a.to"
        class="aux-link"
      >
        {{ a.label }}
      </router-link>
    </nav>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { listTasks } from '@/api/endpoints/tasks'
import type { TaskLite } from '@/api/endpoints/tasks'

interface EntranceCard {
  icon: string
  title: string
  desc: string
  to: { path: string; query?: Record<string, string> }
}

interface StepItem {
  no: string
  title: string
  desc: string
}

interface AuxLink {
  label: string
  to: string
}

const entrances: EntranceCard[] = [
  { icon: '✍️', title: '手动填表', desc: '逐项填写产品资料，精确可控', to: { path: '/report' } },
  { icon: '💬', title: '一句话生成', desc: '一句话描述产品，自动补全资料', to: { path: '/report', query: { mode: 'intent' } } },
  { icon: '📷', title: '拍照识别', desc: '上传产品图，识别后填充资料', to: { path: '/report', query: { mode: 'photo' } } },
]

const steps: StepItem[] = [
  { no: '1', title: '市场洞察', desc: '分析市场与目标人群' },
  { no: '2', title: '上架文案', desc: '生成商品详情页内容' },
  { no: '3', title: '合规检查', desc: '识别风险并给出整改建议' },
  { no: '4', title: '质检', desc: '输出质量报告' },
]

const auxLinks: AuxLink[] = [
  { label: '自由问答', to: '/ask' },
  { label: '翻译', to: '/translate' },
  { label: '生图', to: '/image' },
  { label: '帮助', to: '/help' },
]

const lastTask = ref<TaskLite | null>(null)

onMounted(async () => {
  try {
    const { tasks } = await listTasks(1)
    lastTask.value = tasks[0] ?? null
  } catch {
    lastTask.value = null
  }
})

/** created 可能是秒级或毫秒级时间戳，统一归一后格式化。 */
function formatTime(ts: number): string {
  if (!ts) return ''
  const ms = ts < 1e12 ? ts * 1000 : ts
  const d = new Date(ms)
  if (Number.isNaN(d.getTime())) return ''
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}
</script>

<style scoped>
.home {
  display: flex;
  flex-direction: column;
  gap: var(--sp-6);
  min-width: 0;
}

.hero {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.title {
  margin: 0;
  font-size: var(--fs-title);
  line-height: var(--lh-title);
  color: var(--c-ink);
}

.lead {
  margin: 0;
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  color: var(--c-ink-2);
}

.section-title {
  margin: 0 0 var(--sp-3);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
  color: var(--c-ink);
}

.entrances {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: var(--sp-4);
  min-width: 0;
}

.entrance {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-4);
  min-width: 0;
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  text-decoration: none;
  color: var(--c-ink);
  transition: border-color 0.15s ease, background 0.15s ease;
}

.entrance:hover {
  border-color: var(--c-primary);
  background: var(--c-selected);
}

.entrance:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.entrance-icon {
  font-size: var(--fs-section);
  line-height: var(--lh-section);
}

.entrance-title {
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  font-weight: 600;
}

.entrance-desc {
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  color: var(--c-ink-2);
}

.step-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: var(--sp-3);
  margin: 0;
  padding: 0;
  list-style: none;
  min-width: 0;
}

.step {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
  padding: var(--sp-3);
  min-width: 0;
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
}

.step-no {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--c-selected);
  color: var(--c-primary);
  font-size: var(--fs-body);
  line-height: 1;
  font-weight: 600;
}

.step-title {
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  font-weight: 600;
  color: var(--c-ink);
}

.step-desc {
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  color: var(--c-ink-2);
}

.last-card {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  padding: var(--sp-4);
  min-width: 0;
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  text-decoration: none;
  color: var(--c-ink);
  transition: border-color 0.15s ease, background 0.15s ease;
}

.last-card:hover {
  border-color: var(--c-primary);
  background: var(--c-selected);
}

.last-card:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.last-product {
  flex: 1 1 auto;
  min-width: 0;
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.last-meta {
  flex: 0 0 auto;
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  color: var(--c-ink-2);
}

.last-arrow {
  flex: 0 0 auto;
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  color: var(--c-primary);
}

.aux {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--sp-3);
  padding-top: var(--sp-3);
  border-top: 1px solid var(--c-line);
  min-width: 0;
}

.aux-label {
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  color: var(--c-ink-2);
}

.aux-link {
  display: inline-flex;
  align-items: center;
  min-height: var(--h-control);
  padding: 0 var(--sp-4);
  border: 1px solid var(--c-line);
  border-radius: var(--r-control);
  background: var(--c-card);
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  text-decoration: none;
}

.aux-link:hover {
  border-color: var(--c-primary);
  background: var(--c-selected);
}

.aux-link:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}
</style>