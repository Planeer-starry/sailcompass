<template>
  <div class="plans-page">
    <header class="workspace-header plans-hero">
      <div class="plans-intro">
        <RouterLink class="back-home nav-underlined" to="/"><AppIcon name="chevron" /> <span class="nav-underline">返回首页</span></RouterLink>
        <WorkspaceHeading class="hero-copy" feature="plans" title="专业版">
          <p>{{ session.isAdmin ? '使用平台模型，并在后台管理账号的专业版权益。' : '查看基础版与专业版权益。登录后可提交开通申请，并在此查看进度。' }}</p>
          <RouterLink v-if="session.isAdmin" class="action-button action-button--primary" to="/admin?section=memberships">
            <AppIcon name="shield" /> 管理专业版权益
          </RouterLink>
        </WorkspaceHeading>
      </div>
      <aside v-if="showCatalog" class="plan-path" aria-labelledby="plan-path-title">
        <h2 id="plan-path-title">专业版开通流程</h2>
        <ol>
          <li>登录出海罗盘</li>
          <li>提交专业版申请</li>
          <li>管理员开通权益</li>
        </ol>
      </aside>
    </header>

    <section v-if="showCatalog" class="plan-catalog" aria-labelledby="plan-catalog-title">
      <h2 id="plan-catalog-title" ref="catalogTitle" tabindex="-1">套餐与权益</h2>
      <template v-if="loading && !retrying">
        <p role="status">正在读取套餐…</p>
        <div class="plan-grid" aria-hidden="true">
          <div v-for="index in 2" :key="index" class="plan-skeleton bento-card">
            <span></span><span></span><span></span>
          </div>
        </div>
      </template>
      <div v-else-if="!catalog?.plans.length" class="plan-unavailable bento-card">
        <span class="plan-icon"><AppIcon :name="error || retrying ? 'alert' : 'box'" /></span>
        <div class="state-copy" role="status">
          <h3>{{ retrying ? '正在重新读取套餐' : error ? '套餐暂时无法读取' : '暂无可展示的套餐' }}</h3>
          <p>{{ error || retrying ? '请重试，也可以继续使用下方的工作台工具。' : '有可用套餐时会在这里显示。' }}</p>
        </div>
        <button class="action-button action-button--primary retry-button" type="button"
          :aria-disabled="retrying || undefined" @click="retry">
          <AppIcon name="refresh" />
          {{ retrying ? '读取中…' : '重新加载' }}
        </button>
      </div>
      <div v-else class="plan-grid">
        <article v-for="(plan, index) in displayPlans" :key="plan.id" class="plan-card bento-card"
          :class="{ 'plan-card--pro': plan.id === 'pro' }" :style="{ '--card-delay': index === 0 ? '0ms' : '70ms' }">
          <header class="plan-card-head">
            <span class="plan-icon"><AppIcon :name="plan.id === 'pro' ? 'spark' : 'sail'" /></span>
            <h3>{{ plan.name }}</h3>
            <strong v-if="plan.price_label" class="plan-price">{{ plan.price_label }}</strong>
          </header>
          <p class="plan-description">{{ plan.description }}</p>
          <ul v-if="plan.features.length" class="plan-features">
            <li v-for="(feature, featureIndex) in plan.features" :key="featureIndex"><AppIcon name="check" /> {{ feature }}</li>
          </ul>
          <footer class="plan-card-footer">
            <div class="plan-action" aria-live="polite">
              <span v-if="catalog.current_plan_id === plan.id" class="plan-state"><AppIcon name="check" /> {{ session.user ? '当前套餐' : '默认套餐' }}</span>
              <span v-else-if="plan.request_status" class="plan-state" :data-approved="plan.request_status === 'approved'">
                <AppIcon :name="plan.request_status === 'approved' ? 'check' : 'info'" />
                {{ plan.request_status === 'approved' ? '申请已通过' : '已提交申请' }}
              </span>
              <template v-else-if="plan.can_request">
                <button v-if="session.user" class="action-button action-button--primary" type="button"
                  :aria-disabled="Boolean(busy) || undefined" @click="upgrade(plan.id)">
                  <AppIcon :name="busy === plan.id ? 'refresh' : 'arrow'" />
                  {{ busy === plan.id ? '正在提交…' : '申请升级' }}
                </button>
                <span v-else-if="session.status === 'checking' || session.status === 'idle'" class="plan-state">正在确认账号…</span>
                <RouterLink v-else class="action-button action-button--primary" :to="{ name: 'Account', query: { from: 'plans' } }">
                  <AppIcon name="user" /> 登录后申请
                </RouterLink>
              </template>
              <span v-else class="plan-state">暂未开放申请</span>
            </div>
            <p v-if="requestError?.id === plan.id" class="plan-request-error" role="alert">{{ requestError.message }}</p>
          </footer>
        </article>
      </div>
    </section>

    <PlanModelPicker v-if="showCatalog" :key="session.user?.id ?? 'guest'" :owner="session.user?.id" />

    <section class="plan-tools" aria-labelledby="plan-tools-title">
      <h2 id="plan-tools-title">工作台工具</h2>
      <div class="tool-grid">
        <RouterLink v-for="tool in tools" :key="tool.to" :to="tool.to" class="plan-tool action-card bento-card">
          <span class="tool-icon"><AppIcon :name="tool.icon" /></span>
          <span><strong>{{ tool.label }}</strong><small>{{ tool.description }}</small></span>
          <AppIcon name="arrow" />
        </RouterLink>
      </div>
    </section>

    <section v-if="showCatalog" class="plan-questions bento-card" aria-labelledby="plan-questions-title">
      <h2 id="plan-questions-title">开通与使用</h2>
      <details>
        <summary>如何查看申请结果？ <AppIcon name="chevron" /></summary>
        <p>登录后返回此页，在套餐卡片查看申请进度和当前权益。</p>
      </details>
      <details>
        <summary>开通后在哪里选择平台模型？ <AppIcon name="chevron" /></summary>
        <p>使用本页「选择 AI 模型」，分别选择文本、识图和生图模型。</p>
      </details>
      <details>
        <summary>可以接入自己的模型服务吗？ <AppIcon name="chevron" /></summary>
        <p>普通账号可在 <RouterLink :to="{ name: 'PersonalApi' }">个人 API 配置</RouterLink> 中连接自己的模型。</p>
      </details>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { ApiError } from '@/api/client'
import { getPlans, requestUpgrade } from '@/api/endpoints/dashboard'
import AppIcon from '@/components/common/AppIcon.vue'
import WorkspaceHeading from '@/components/common/WorkspaceHeading.vue'
import { workspaceIcons } from '@/data/workspaceIcons'
import PlanModelPicker from '@/components/settings/PlanModelPicker.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { useSessionStore } from '@/stores/session'

const tools = [
  { to: '/report', icon: workspaceIcons.report, label: '报告工作台', description: '录入商品资料，生成并审阅出海报告' },
  { to: '/brand-operations', icon: workspaceIcons.brand, label: '品牌运营', description: '按目标市场规划品牌定位与内容' },
  { to: '/certificates', icon: workspaceIcons.certificates, label: '证书核验', description: '识别证书编号，查询来源和时效' },
  { to: '/settings/skills?import=1', icon: 'upload', label: '导入 Skill', description: '预览 Skill 文件，开通专业版后可导入' },
] as const

const session = useSessionStore()
const showCatalog = computed(() => !session.isAdmin && !['checking', 'idle'].includes(session.status))
const { data: catalog, loading, error, load } = useDashboardResource(async (signal) => {
  const result = await getPlans(signal)
  if (!Array.isArray(result?.plans)) throw new Error('Invalid plan catalog')
  return result
})
const retrying = ref(false)
const catalogTitle = ref<HTMLElement>()
const busy = ref('')
const requests = ref<Record<string, 'pending' | 'approved'>>({})
const displayPlans = computed(() => catalog.value?.plans.map((plan) => ({
  ...plan,
  request_status: requests.value[plan.id] ?? plan.request_status,
})) ?? [])
const requestError = ref<{ id: string; message: string }>()
let mutation: AbortController | undefined
watch([showCatalog, () => session.user?.id], ([show]) => {
  mutation?.abort()
  busy.value = ''
  requests.value = {}
  requestError.value = undefined
  if (show) void load()
}, { immediate: true })
onBeforeUnmount(() => mutation?.abort())

async function retry(event: MouseEvent): Promise<void> {
  if (loading.value) return
  const hadFocus = event.currentTarget === document.activeElement
  retrying.value = true
  await load()
  retrying.value = false
  if (hadFocus && catalog.value?.plans.length) {
    await nextTick()
    if (document.activeElement === document.body) catalogTitle.value?.focus({ preventScroll: true })
  }
}

async function upgrade(id: string): Promise<void> {
  if (!session.user || session.isAdmin || busy.value || requests.value[id]) return
  const controller = new AbortController()
  mutation = controller
  busy.value = id
  requestError.value = undefined
  try {
    const result = await requestUpgrade(id, controller.signal)
    if (result.status !== 'pending' && result.status !== 'approved') throw new Error('Invalid upgrade status')
    if (!controller.signal.aborted) requests.value[id] = result.status
  } catch (cause) {
    if (!controller.signal.aborted && cause instanceof ApiError && cause.code === 'PLAN_ALREADY_ACTIVE') {
      await load()
      return
    }
    if (!controller.signal.aborted) requestError.value = {
      id,
      message: cause instanceof ApiError && cause.status === 401
        ? '登录状态无法确认，请重新登录后再申请。'
        : '申请暂未提交，请稍后重试。',
    }
  } finally {
    if (!controller.signal.aborted) busy.value = ''
  }
}
</script>

<style scoped>
h1, h2, h3, p, ul { margin: 0; overflow-wrap: anywhere; }
h2 { color: var(--c-ink); font-size: var(--fs-section); line-height: var(--lh-section); }
h3 { color: var(--c-ink); line-height: 1.25; }

.plans-hero { display: grid; grid-template-columns: minmax(0,1.7fr) minmax(0,1fr); align-items: stretch; min-height: 206px; gap: var(--bento-gap); --bento-surface: var(--surface-day); }
.plans-intro { display: grid; align-content: space-between; gap: var(--sp-4); }
.back-home { display: inline-flex; align-items: center; gap: var(--sp-1); min-height: var(--h-control); justify-self: start; color: var(--c-primary); text-decoration: none; }
.back-home .app-icon { rotate: 180deg; }
.plan-path { display: grid; align-content: center; gap: var(--sp-2); padding: var(--bento-padding); border-radius: calc(var(--r-card) - 4px); background: var(--surface-night); color: var(--c-white); }
.plan-path h2 { color: inherit; }
.plan-path ol { margin: 0; padding-inline-start: 1.35em; color: var(--c-night-muted); }
.plan-path li + li { margin-top: var(--sp-1); }
.plans-hero:not(:has(.plan-path)) { grid-template-columns: minmax(0, 1fr); min-height: 0; }

.hero-copy :deep(.workspace-heading) { gap: var(--sp-2); }
.hero-copy a { justify-self: start; }
.hero-copy :deep(h1) { font-size: clamp(30px, 3.6vw, 46px); line-height: 1.15; font-weight: 750; }
.hero-copy p { color: var(--c-ink-2); font-size: clamp(15px, 1.25vw, 17px); }

.plan-catalog, .plan-tools { display: grid; min-width: 0; gap: var(--sp-3); }
.plan-catalog > p, .state-copy p, .plan-description { color: var(--c-ink-2); }
.plan-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 20rem), 1fr));
  gap: var(--bento-gap);
}

.plan-card, .plan-skeleton, .plan-unavailable {
  min-width: 0;
  --bento-surface: var(--surface-feature-card);
}

.plan-card {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: var(--sp-3);
  padding: clamp(16px, 2.15vw, 24px);
}
.plan-card--pro {
  border-color: var(--c-selected-line);
  --bento-surface: var(--surface-day);
}
.plan-card-head { display: flex; align-items: center; gap: var(--sp-3); flex-wrap: wrap; }
.plan-card-head h3 { flex: 1 1 auto; min-inline-size: 0; font-size: var(--fs-section); }
.plan-price { margin-inline-start: auto; color: var(--c-primary); font-size: clamp(26px, 2.65vw, 38px); line-height: 1.2; font-variant-numeric: tabular-nums; }

.plan-icon, .tool-icon {
  display: grid;
  flex: none;
  place-items: center;
  inline-size: 44px;
  aspect-ratio: 1;
  border: 1px solid #fff;
  border-radius: 13px;
  background: var(--surface-emblem);
  color: var(--c-primary);
  font-size: 19px;
}
.plan-card--pro .plan-icon { background: var(--surface-night); color: var(--c-white); }

.plan-features { display: grid; list-style: none; gap: var(--sp-1); padding: 0; }
.plan-features li { display: flex; align-items: baseline; gap: var(--sp-2); }
.plan-features .app-icon { align-self: start; margin-top: 2px; color: var(--c-primary); }
.plan-card-footer {
  display: grid;
  gap: var(--sp-2);
  margin-block-start: auto;
  border-top: 1px solid var(--c-line);
  padding-block-start: var(--sp-3);
}
.plan-state {
  display: inline-flex;
  gap: var(--sp-2);
  align-items: center;
  min-height: var(--h-control);
  color: var(--c-ink-2);
  font-weight: 650;
}
.plan-state[data-approved="false"] { color: var(--c-primary); }
.plan-state[data-approved="true"] { color: var(--c-green); }
.plan-request-error { color: var(--c-red); }

.plan-unavailable {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--sp-4);
  padding: clamp(16px, 2.6vw, 30px);
}
.state-copy { display: grid; gap: var(--sp-1); }
.retry-button { min-inline-size: 116px; }
.retry-button[aria-disabled="true"] { cursor: progress; }
.plan-skeleton { display: grid; align-content: start; gap: var(--sp-4); min-height: 210px; padding: var(--sp-6); }
.plan-skeleton span { display: block; width: 75%; height: 13px; border-radius: 8px; background: #dbe9f8; }
.plan-skeleton span:first-child { width: 42%; height: 25px; }
.plan-skeleton span:last-child { width: 56%; }

.tool-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 15rem), 1fr));
  gap: var(--bento-gap);
}
.plan-tool {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--sp-2);
  padding: var(--sp-3);
  min-width: 0;
  color: var(--c-ink);
  background-color: #f7fbff;
  text-decoration: none;
  overflow-wrap: anywhere;
}
.plan-tool small { display: block; color: var(--c-ink-2); }
.plan-tool > .app-icon { color: var(--c-primary); }
.plan-tool:focus-visible, .back-home:focus-visible, .plan-questions :is(summary, a):focus-visible { outline: none; box-shadow: var(--focus-ring); }
.plan-tool:is(:hover, :active) { border-color: var(--c-selected-line); background-color: var(--c-selected); }
.plan-questions { display: grid; gap: var(--sp-2); padding: var(--bento-padding); --bento-surface: var(--surface-feature-card); }
.plan-questions details { border-bottom: 1px solid var(--c-line); }
.plan-questions details:last-child { border-bottom: none; }
.plan-questions summary { display: flex; align-items: center; justify-content: space-between; min-height: var(--h-control); gap: var(--sp-2); cursor: pointer; font-weight: 650; list-style: none; }
.plan-questions summary::-webkit-details-marker { display: none; }
.plan-questions summary .app-icon { color: var(--c-primary); transition: rotate var(--motion-fast); }
.plan-questions details[open] summary .app-icon { rotate: 90deg; }
.plan-questions p { padding-bottom: var(--sp-3); color: var(--c-ink-2); }
.plan-questions a { color: var(--c-primary); }

@media (prefers-reduced-motion: no-preference) {
  .plan-card, .plan-unavailable { animation: panel-arrival 420ms var(--ease-arrive) var(--card-delay, 0ms) backwards; }
  .plan-skeleton span { animation: skeleton-pulse 1.4s ease-in-out infinite alternate; }
  .retry-button[aria-disabled="true"] .app-icon { animation: retry-spin 800ms linear infinite; }
}
@keyframes skeleton-pulse { from { opacity: .55; } to { opacity: 1; } }
@keyframes retry-spin { to { rotate: 360deg; } }

@media (max-width: 767px) {
  .plans-hero { grid-template-columns: minmax(0,1fr); min-height: 0; }
  .plan-card { gap: var(--sp-2); }
  .plan-card-head h3 { flex: 0 1 auto; }
  .plan-unavailable { grid-template-columns: auto minmax(0, 1fr); gap: var(--sp-3); }
  .retry-button { grid-column: 1 / -1; justify-self: start; }
}
</style>
