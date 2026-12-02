<template>
  <div class="operations">
    <RouterLink class="back" to="/">返回首页</RouterLink>
    <ActivityFeed v-if="kind === 'activity'" full />
    <template v-else-if="kind === 'strategies'">
      <h1>选品策略</h1>
      <RouterLink class="back" to="/sales-forecast">进行销量预测 <AppIcon name="arrow" /></RouterLink>
      <p v-if="strategyLoading" role="status">正在读取选品策略…</p>
      <p v-else-if="strategyError" role="status">暂时无法获取当前推荐。 <button type="button" @click="loadStrategies">重试</button></p>
      <p v-else-if="!strategies?.items?.length">暂无推荐。</p>
      <p v-if="strategies?.demo" class="tag">示例策略</p>
      <article v-for="item in strategies?.items || []" :key="item.id" class="panel">
        <h2>{{ item.title }}</h2><p>{{ item.summary }}</p>
        <ol v-if="item.steps.length"><li v-for="(step, index) in item.steps" :key="index">{{ step }}</li></ol>
      </article>
      <article class="panel">
        <h2>选品验证清单</h2>
        <ol><li>确认类目需求、价格区间和现有竞品。</li><li>把采购、履约和合规成本纳入商品利润测算。</li><li>先用小批量验证转化和退货，再扩大投入。</li></ol>
        <RouterLink class="back" to="/report">创建产品分析报告 <AppIcon name="arrow" /></RouterLink>
      </article>
    </template>
    <template v-else>
      <h1>专业版</h1>
      <p v-if="planLoading" role="status">正在读取套餐…</p>
      <p v-else-if="planError" role="status">暂时无法读取套餐。 <button type="button" @click="loadPlans">重试</button></p>
      <p v-else-if="!plans?.plans?.length">暂无可申请的套餐。</p>
      <article v-for="plan in plans?.plans || []" :key="plan.id" class="panel">
        <h2>{{ plan.name }}</h2><p>{{ plan.description }}</p><strong v-if="plan.price_label">{{ plan.price_label }}</strong>
        <ul v-if="plan.features.length"><li v-for="(feature, index) in plan.features" :key="index">{{ feature }}</li></ul>
        <p v-if="plans?.current_plan_id === plan.id" class="tag">当前套餐</p>
        <p v-else-if="requests[plan.id] || plan.request_status" class="tag">{{ (requests[plan.id] || plan.request_status) === 'approved' ? '申请已通过' : '已提交申请' }}</p>
        <button v-else-if="plan.can_request" type="button" :disabled="!!busy" @click="upgrade(plan.id)">{{ busy === plan.id ? '正在提交…' : '申请升级' }}</button>
      </article>
      <p v-if="notice" role="alert">{{ notice }}</p>
    </template>
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { getPlans, getStrategies, requestUpgrade } from '@/api/endpoints/dashboard'
import AppIcon from '@/components/common/AppIcon.vue'
import ActivityFeed from '@/components/dashboard/ActivityFeed.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'

const props = defineProps<{ kind: 'activity' | 'strategies' | 'plans' }>()
const { data: strategies, loading: strategyLoading, error: strategyError, load: loadStrategies } = useDashboardResource(getStrategies)
const { data: plans, loading: planLoading, error: planError, load: loadPlans } = useDashboardResource(getPlans)
const busy = ref('')
const notice = ref('')
const requests = ref<Record<string, 'pending' | 'approved'>>({})
const controller = new AbortController()
watch(() => props.kind, (kind) => {
  if (kind === 'strategies') void loadStrategies()
  if (kind === 'plans') void loadPlans()
}, { immediate: true })
onBeforeUnmount(() => controller.abort())

async function upgrade(id: string): Promise<void> {
  if (busy.value || requests.value[id]) return
  busy.value = id
  notice.value = ''
  try {
    const result = await requestUpgrade(id, controller.signal)
    if (result.status !== 'pending' && result.status !== 'approved') throw new Error('Invalid upgrade status')
    if (!controller.signal.aborted) requests.value[id] = result.status
  } catch {
    if (!controller.signal.aborted) notice.value = '未能提交升级申请，请稍后重试。'
  } finally {
    busy.value = ''
  }
}
</script>

<style scoped>
.operations { display: grid; gap: var(--sp-3); max-width: 900px; }
.panel { display: grid; gap: var(--sp-3); padding: var(--sp-4); border: 1px solid var(--c-line); border-radius: var(--r-card); background: var(--c-card); }
h1, h2, p, ul, ol { margin: 0; overflow-wrap: anywhere; }
h1 { font-size: var(--fs-title); }
h2 { font-size: var(--fs-section); }
.tag { justify-self: start; padding-inline: var(--sp-2); border-radius: var(--r-control); color: var(--c-primary); background: var(--c-selected); }
.back, button { justify-self: start; display: inline-flex; align-items: center; gap: var(--sp-1); min-height: var(--h-control); color: var(--c-primary); }
button { padding-inline: var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); font: inherit; cursor: pointer; }
</style>
