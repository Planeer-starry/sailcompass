<template>
  <section class="watch-page workspace-readable">
    <header class="workspace-header">
      <div class="workspace-intro">
        <span class="workspace-emblem"><AppIcon name="shield" /></span>
        <div class="workspace-heading">
          <h1>合规变化 Agent</h1>
          <p>查看认证要求和合规条目更新，核对官方来源后同步受影响的知识库 Skill。</p>
        </div>
      </div>
      <RouterLink class="action-button" :to="{ name: 'Skills' }"><AppIcon name="book" /> 项目 Skill</RouterLink>
    </header>

    <section class="watch-panel bento-card" aria-labelledby="watch-scan">
      <header class="watch-heading">
        <div>
          <h2 id="watch-scan">变化检查</h2>
          <p v-if="checkedAt">上次检查 {{ checkedAt }}</p>
          <p v-else-if="ready && !scan">暂无检查记录。</p>
        </div>
        <div class="watch-actions">
          <button type="button" class="action-button" :disabled="!!busy" @click="load">
            <AppIcon name="refresh" /> 刷新状态
          </button>
          <button type="button" class="action-button action-button--primary" :disabled="!canScan || !!busy || running" @click="start">
            <AppIcon name="search" /> {{ running ? '检查中…' : '检查变化' }}
          </button>
        </div>
      </header>
      <p v-if="busy === 'load' && !ready" role="status">正在读取检查记录…</p>
      <p v-if="running" role="status">正在检查认证与合规来源，完成后会自动显示结果。</p>
      <p v-if="ready && !canScan">当前账号可查看已有结果。发起检查需要管理权限。</p>
      <p v-if="scan?.status === 'failed'" role="alert">本次检查失败，可重新发起检查。</p>
      <p v-for="warning in scan?.warnings ?? []" :key="warning" class="watch-warning">{{ warning }}</p>
      <p v-if="error" class="watch-error" role="alert">{{ error }}</p>
      <p v-if="notice" role="status">{{ notice }}</p>
    </section>

    <template v-if="scan?.status === 'succeeded'">
      <section v-for="group in groups" :key="group.kind" class="watch-panel bento-card" :aria-labelledby="'watch-' + group.kind">
        <h2 :id="'watch-' + group.kind">{{ group.title }}</h2>
        <p v-if="!group.changes.length">本次未发现这类变化。</p>
        <ul v-else class="watch-list">
          <li v-for="change in group.changes" :key="change.id" class="watch-item bento-inset">
            <div class="watch-heading">
              <h3 :id="'change-' + change.id">{{ change.title }}</h3>
              <span>{{ [change.market, change.effective_date ? '生效 ' + change.effective_date : '生效日期待确认'].filter(Boolean).join(' · ') }}</span>
            </div>
            <p>{{ change.summary }}</p>
            <ul class="watch-sources" aria-label="核查来源">
              <li v-for="source in change.sources.filter(({ url }) => isSourceLink(url))" :key="source.url">
                <a class="action-button" :href="source.url" target="_blank" rel="noopener noreferrer">{{ source.title }} <AppIcon name="arrow" /></a>
              </li>
            </ul>
          </li>
        </ul>
      </section>

      <section class="watch-panel bento-card" aria-labelledby="watch-skills">
        <header class="watch-heading">
          <div>
            <h2 id="watch-skills">待更新的知识库 Skill</h2>
            <p v-if="scan.skills.length">可直接更新的条目会预选。需要人工复核的条目请先查阅关联变化。</p>
          </div>
          <button v-if="canApply" type="button" class="action-button action-button--primary" :disabled="!selected.size || !!busy" @click="apply">
            <AppIcon name="check" /> {{ busy === 'apply' ? '正在更新…' : `一键更新（${selected.size}）` }}
          </button>
        </header>
        <p v-if="!scan.skills.length">本次没有需要更新的 Skill。</p>
        <p v-else-if="!canApply">当前账号拥有查看权限。</p>
        <ul v-if="scan.skills.length" class="watch-list">
          <li v-for="skill in scan.skills" :key="skill.skill_id" class="watch-item bento-inset">
            <label class="watch-heading">
              <strong><input v-if="canApply && skill.status === 'ready'" type="checkbox" :checked="selected.has(skill.skill_id)"
                :disabled="!!busy" @change="toggle(skill.skill_id)" /> {{ skill.name }}</strong>
              <span>{{ candidateStatus[skill.status] }}</span>
            </label>
            <p>{{ skill.summary }}</p>
            <p v-if="skill.change_ids.length" class="watch-links">
              <button v-for="id in skill.change_ids" :key="id" type="button" class="action-button" @click="jumpToChange(id)">
                {{ scan.changes.find((change) => change.id === id)?.title ?? '查看关联变化' }}
              </button>
            </p>
          </li>
        </ul>
      </section>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { ApiError } from '@/api/client'
import { applyComplianceUpdates, getComplianceScan, getComplianceWatch, startComplianceScan, type ComplianceScan } from '@/api/endpoints/complianceWatch'
import AppIcon from '@/components/common/AppIcon.vue'

const scan = ref<ComplianceScan | null>(null)
const selected = ref(new Set<string>())
const ready = ref(false)
const canScan = ref(false)
const canApply = ref(false)
const busy = ref<'load' | 'scan' | 'apply'>()
const error = ref('')
const notice = ref('')
const controller = new AbortController()
let poll: ReturnType<typeof setTimeout> | undefined
const running = computed(() => scan.value?.status === 'queued' || scan.value?.status === 'running')
const format = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Shanghai' })
const checkedAt = computed(() => {
  const time = Date.parse(scan.value?.checked_at ?? '')
  return Number.isFinite(time) ? format.format(time) : ''
})
const groups = computed(() => ([
  { kind: 'certification', title: '认证变化' },
  { kind: 'requirement', title: '合规条目变化' },
] as const).map((group) => ({ ...group, changes: scan.value?.changes.filter(({ kind }) => kind === group.kind) ?? [] })))
const candidateStatus = { ready: '可更新', review_required: '待人工复核', applied: '已更新', stale: '需重新检查' }

function isSourceLink(value: string): boolean {
  try { return new URL(value).protocol === 'https:' } catch { return false }
}

function toggle(id: string): void {
  if (selected.value.has(id)) selected.value.delete(id)
  else selected.value.add(id)
}

function jumpToChange(id: string): void {
  document.getElementById('change-' + id)?.scrollIntoView({ block: 'center' })
}

function accept(result: ComplianceScan | null): void {
  if (result && (!result.id || !Array.isArray(result.changes) || !Array.isArray(result.skills) || !Array.isArray(result.warnings))) {
    throw new Error('Invalid compliance scan')
  }
  const isNewResult = result?.id !== scan.value?.id || scan.value?.status !== 'succeeded'
  scan.value = result
  selected.value = new Set(result?.status === 'succeeded'
    ? result.skills.filter(({ skill_id, status }) => status === 'ready' && (isNewResult || selected.value.has(skill_id))).map(({ skill_id }) => skill_id)
    : [])
}

function fail(cause: unknown, fallback: string): void {
  if (controller.signal.aborted) return
  const status = cause instanceof ApiError ? cause.status : 0
  error.value = [404, 501].includes(status) ? '合规变化服务尚未接入。'
    : status === 409 ? '检查记录或 Skill 版本已变化，请刷新状态后重试。'
      : status === 403 ? '当前账号没有这项操作的权限。' : fallback
}

function schedulePoll(): void {
  clearTimeout(poll)
  const id = scan.value?.id
  if (!id || !running.value || controller.signal.aborted) return
  poll = setTimeout(async () => {
    try {
      const result = await getComplianceScan(id, controller.signal)
      if (controller.signal.aborted || scan.value?.id !== id || busy.value === 'load') return
      accept(result.scan)
      schedulePoll()
    } catch (cause) {
      if (scan.value?.id === id && !busy.value) fail(cause, '无法读取检查进度，可手动刷新状态。')
    }
  }, 2500)
}

async function load(): Promise<void> {
  if (busy.value) return
  clearTimeout(poll)
  busy.value = 'load'
  error.value = ''
  try {
    const result = await getComplianceWatch(controller.signal)
    if (controller.signal.aborted) return
    accept(result.latest)
    canScan.value = result.can_scan === true
    canApply.value = result.can_apply === true
    ready.value = true
    schedulePoll()
  } catch (cause) {
    fail(cause, '暂时无法读取合规变化检查记录。')
  } finally {
    busy.value = undefined
  }
}

async function start(): Promise<void> {
  if (busy.value || running.value || !canScan.value) return
  busy.value = 'scan'
  error.value = ''
  notice.value = ''
  try {
    const result = await startComplianceScan(controller.signal)
    if (controller.signal.aborted) return
    accept(result.scan)
    schedulePoll()
  } catch (cause) {
    fail(cause, '暂时无法发起检查，请稍后重试。')
  } finally {
    busy.value = undefined
  }
}

async function apply(): Promise<void> {
  const current = scan.value
  if (busy.value || !canApply.value || current?.status !== 'succeeded') return
  const updates = current.skills.filter(({ skill_id, status }) => status === 'ready' && selected.value.has(skill_id))
    .map(({ skill_id, revision }) => ({ skill_id, expected_revision: revision }))
  if (!updates.length) return
  busy.value = 'apply'
  error.value = ''
  notice.value = ''
  try {
    const result = await applyComplianceUpdates(current.id, updates, controller.signal)
    if (controller.signal.aborted) return
    accept(result.scan)
    const applied = result.scan.skills.filter(({ skill_id, status }) => status === 'applied' && updates.some((update) => update.skill_id === skill_id)).length
    notice.value = `已确认更新 ${applied} / ${updates.length} 个 Skill。`
  } catch (cause) {
    fail(cause, '暂时无法确认更新结果，请刷新状态后再试。')
  } finally {
    busy.value = undefined
  }
}

onMounted(load)
onBeforeUnmount(() => {
  clearTimeout(poll)
  controller.abort()
})
</script>

<style scoped>
.watch-panel, .watch-item { display: grid; min-width: 0; gap: var(--sp-3); padding: var(--bento-padding); }
.watch-heading, .watch-actions, .watch-sources, .watch-links { display: flex; align-items: center; gap: var(--sp-2); flex-wrap: wrap; }
.watch-heading { justify-content: space-between; }
.watch-heading p { margin-top: var(--sp-1); }
h1, h2, h3, p, ul { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: var(--fs-section); }
h3 { font-size: var(--fs-section-m); scroll-margin-top: calc(var(--topbar-h) + 12px); }
p, .watch-heading span { color: var(--c-ink-2); }
.watch-list, .watch-sources { list-style: none; padding: 0; }
.watch-list { display: grid; gap: var(--sp-2); }
.watch-warning { color: var(--c-yellow); }
.watch-error { color: var(--c-red); }
</style>
