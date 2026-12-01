<template>
  <section class="home">
    <div class="primary">
      <header class="hero">
        <div class="hero-copy">
          <h1>从产品资料，<br />到出海报告</h1>
          <p>分析市场、起草上架文案、检查合规与内容一致性。填一次资料，四项一起生成。</p>
          <RouterLink class="hero-action" to="/report">新建出海报告 <AppIcon name="arrow" /></RouterLink>
        </div>
      </header>

      <section aria-labelledby="home-fill-title">
        <h2 id="home-fill-title" class="section-title">选择填表方式</h2>
        <div class="entrances">
          <RouterLink
            v-for="entry in FILL_ENTRIES"
            :key="entry.key"
            :to="{ path: '/report', query: entry.key === 'manual' ? {} : { mode: entry.key } }"
            class="entrance"
            :class="`entrance--${entry.key}`"
          >
            <span class="entrance-icon"><AppIcon :name="entry.icon" /></span>
            <AppIcon class="entrance-arrow" name="arrow" />
            <strong>{{ entry.title }}</strong>
            <span class="entrance-desc">{{ entry.description }}</span>
          </RouterLink>
        </div>
      </section>

      <section aria-labelledby="home-steps-title">
        <h2 id="home-steps-title" class="section-title">报告包含四部分</h2>
        <ol class="step-list">
          <li v-for="step in steps" :key="step.title" class="step">
            <AppIcon class="step-icon" :name="step.icon" />
            <strong>{{ step.title }}</strong>
            <span>{{ step.desc }}</span>
          </li>
        </ol>
      </section>
    </div>

    <aside class="rail-panel" aria-labelledby="home-last-title">
      <h2 id="home-last-title" class="rail-title"><AppIcon name="report" /> 最近报告</h2>
      <p v-if="loading" class="rail-message" role="status">正在读取最近报告…</p>
      <div v-else-if="failed" class="rail-empty">
        <p>暂时无法读取最近报告。</p>
        <button type="button" class="rail-action" @click="loadRecent">重试 <AppIcon name="arrow" /></button>
      </div>
      <div v-else-if="!recent.length" class="rail-empty">
        <p>生成第一份报告后，可以在这里继续审阅。</p>
        <RouterLink class="rail-action" to="/report">开始填写 <AppIcon name="arrow" /></RouterLink>
      </div>
      <ul v-else class="recent-list">
        <li v-for="task in recent" :key="task.id">
          <RouterLink :to="`/report/${encodeURIComponent(task.id)}`" class="recent-link">
            <div class="recent-text">
              <strong>{{ task.info.product || '未命名报告' }}</strong>
              <span>{{ contextLabel(task) }}</span>
            </div>
            <span class="recent-status" :class="`recent-status--${task.status}`">{{ statusLabel(task.status) }}</span>
          </RouterLink>
        </li>
      </ul>
    </aside>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { listTasks, type TaskLite } from '@/api/endpoints/tasks'
import AppIcon from '@/components/common/AppIcon.vue'
import { FILL_ENTRIES } from '@/components/workbench/fillEntries'

const steps = [
  { icon: 'insight', title: '市场洞察', desc: '了解市场与买家' },
  { icon: 'report', title: '上架文案', desc: '起草中文商品详情' },
  { icon: 'shield', title: '合规体检', desc: '识别风险与整改项' },
  { icon: 'quality', title: '交叉质检', desc: '复核内容一致性' },
] as const

const recent = ref<TaskLite[]>([])
const loading = ref(true)
const failed = ref(false)
const dateFormat = new Intl.DateTimeFormat('zh-CN', { month: 'numeric', day: 'numeric' })

onMounted(loadRecent)

async function loadRecent(): Promise<void> {
  loading.value = true
  failed.value = false
  try {
    const { tasks } = await listTasks(5)
    recent.value = tasks
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}

function statusLabel(status: string): string {
  if (status === 'done') return '已生成'
  if (status === 'failed') return '失败'
  return status === 'running' ? '生成中' : '待查看'
}

function contextLabel(task: TaskLite): string {
  const date = new Date(task.created < 1e12 ? task.created * 1000 : task.created)
  const dateLabel = task.created && !Number.isNaN(date.getTime()) ? dateFormat.format(date) : ''
  return [task.info.market, task.info.platform, dateLabel].filter(Boolean).join(' · ') || '查看报告'
}
</script>

<style scoped>
.home {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 292px;
  align-items: start;
  gap: var(--sp-6);
}

.primary {
  display: grid;
  min-width: 0;
  gap: var(--sp-6);
}

.hero {
  display: grid;
  min-height: clamp(310px, 30vw, 398px);
  align-items: center;
  padding: clamp(24px, 3.6vw, 58px);
  overflow: hidden;
  border-radius: 22px;
  background:
    linear-gradient(90deg, rgb(4 11 32 / 86%) 0%, rgb(4 11 32 / 56%) 38%, transparent 72%),
    #081229 url('../assets/compass-hero.webp') center center / cover no-repeat;
  box-shadow: 0 16px 32px rgb(22 34 81 / 12%);
}

.hero-copy {
  width: min(100%, 27rem);
  animation: title-in var(--motion-enter) both;
}

.hero h1 {
  margin: 0;
  color: #fff;
  font-size: clamp(34px, 4.1vw, 62px);
  font-weight: 800;
  line-height: 1.12;
  letter-spacing: -.045em;
}

.hero p {
  max-width: 23rem;
  margin: var(--sp-4) 0 var(--sp-6);
  color: #d9e3fa;
  font-size: 15px;
  line-height: 1.65;
}

.hero-action {
  display: inline-flex;
  min-height: 48px;
  align-items: center;
  gap: 16px;
  padding-inline: 17px;
  border-radius: var(--r-control);
  background: #b9c8ff;
  color: #101b43;
  font-weight: 750;
  text-decoration: none;
  transition: background var(--motion-fast);
}

.hero-action:hover {
  background: #e0e8ff;
}

.hero-action:focus-visible {
  outline: 2px solid #e3ecff;
  outline-offset: 3px;
}

@keyframes title-in {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}

.section-title,
.rail-title {
  margin: 0 0 14px;
  font-size: var(--fs-section);
  line-height: var(--lh-section);
  font-weight: 750;
}

.entrances {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.entrance {
  display: grid;
  grid-template-columns: 1fr auto;
  align-items: center;
  gap: 6px 9px;
  min-width: 0;
  min-height: 126px;
  padding: 15px;
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--card-tint);
  color: var(--c-ink);
  text-decoration: none;
  transition: transform var(--motion-fast), box-shadow var(--motion-fast), border-color var(--motion-fast);
}

.entrance--manual { --card-tint: #f8f9ff; --icon-tint: #e5eaff; --icon-active: #3948bc; }
.entrance--intent { --card-tint: #fbf8ff; --icon-tint: #f0e7ff; --icon-active: #6844a1; }
.entrance--photo { --card-tint: #f3fcfc; --icon-tint: #d9f2f4; --icon-active: #166975; }

.entrance:hover {
  transform: translateY(-3px);
  border-color: var(--icon-active);
  box-shadow: var(--shadow-panel);
}

.entrance-icon {
  display: grid;
  width: 42px;
  height: 42px;
  place-items: center;
  border-radius: 12px;
  background: var(--icon-tint);
  color: var(--icon-active);
  font-size: 18px;
}

.entrance-arrow {
  color: var(--icon-active);
}

.entrance strong {
  grid-column: 1 / -1;
  font-size: 16px;
}

.entrance-desc {
  grid-column: 1 / -1;
  color: var(--c-ink-2);
  overflow-wrap: anywhere;
}

.step-list {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin: 0;
  padding: 0;
  list-style: none;
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-card);
}

.step {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-content: start;
  align-items: center;
  gap: 4px 7px;
  padding: 14px;
}

.step + .step {
  border-left: 1px solid var(--c-line);
}

.step-icon {
  color: var(--c-primary);
}

.step > span {
  grid-column: 2;
  color: var(--c-ink-2);
  font-size: 13px;
  line-height: 19px;
}

.rail-panel {
  min-width: 0;
  padding: 17px;
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  background: var(--c-card);
}

.rail-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  font-size: 17px;
}

.rail-title .app-icon {
  color: var(--c-primary);
}

.rail-message {
  margin: 0;
  padding: 12px;
  color: var(--c-ink-2);
}

.rail-empty {
  margin-top: 12px;
  padding: 13px;
  border-radius: var(--r-control);
  background: var(--c-bg);
  color: var(--c-ink-2);
}

.rail-empty p {
  margin: 0;
}

.rail-action {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: var(--h-control);
  padding: 0;
  border: 0;
  border-radius: 6px;
  background: none;
  color: var(--c-primary);
  font: inherit;
  font-weight: 700;
  text-decoration: none;
  cursor: pointer;
}

.recent-list {
  display: grid;
  gap: 3px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.recent-link {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 7px;
  padding: 9px 6px;
  min-height: var(--h-control);
  border-radius: var(--r-control);
  color: var(--c-ink);
  text-decoration: none;
}

.recent-link:hover {
  background: var(--c-selected);
}

.recent-text {
  display: grid;
  min-width: 0;
}

.recent-text strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.recent-text > span {
  color: var(--c-ink-2);
  font-size: 12px;
  overflow-wrap: anywhere;
}

.recent-status {
  flex: none;
  padding: 2px 6px;
  border-radius: 6px;
  background: var(--c-bg);
  color: var(--c-ink-2);
  font-size: 12px;
}

.recent-status--done { background: var(--c-green-bg); color: var(--c-green); }
.recent-status--failed { background: var(--c-red-bg); color: var(--c-red); }
.recent-status--running { background: var(--c-selected); color: var(--c-primary); }

.entrance:focus-visible,
.recent-link:focus-visible,
.rail-action:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

@media (max-width: 1090px) {
  .home {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 767px) {
  .home,
  .primary {
    gap: var(--sp-4);
  }

  .hero {
    min-height: 268px;
    padding: 20px;
    border-radius: var(--r-card);
    background-position: center, 63% center;
    background-image:
      linear-gradient(90deg, rgb(4 11 32 / 93%) 0%, rgb(4 11 32 / 62%) 58%, rgb(4 11 32 / 15%) 100%),
      url('../assets/compass-hero.webp');
  }

  .hero h1 {
    font-size: clamp(29px, 8vw, 38px);
  }

  .hero p {
    max-width: 15rem;
    margin-bottom: var(--sp-4);
  }

  .entrances {
    grid-template-columns: minmax(0, 1fr);
    gap: 8px;
  }

  .entrance {
    grid-template-columns: auto minmax(0, 1fr) auto;
    min-height: 68px;
    gap: 2px 10px;
    padding: 9px 12px;
  }

  .entrance-icon { grid-row: 1 / 3; }
  .entrance-arrow { grid-area: 1 / 3 / 3; }
  .entrance strong { grid-column: 2; }
  .entrance-desc { grid-column: 2; font-size: 13px; line-height: 19px; }

  .step-list {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .step:nth-child(odd) { border-left: 0; }
  .step:nth-child(n+3) { border-top: 1px solid var(--c-line); }
}
</style>
