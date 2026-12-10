<template>
  <section id="home-plans" class="pricing" aria-labelledby="home-plans-title">
    <header class="pricing-head">
      <div><h2 id="home-plans-title">套餐与权益</h2><p>{{ session.isAdmin ? '平台模型与账号权益可在后台查看。' : '对照基础版与专业版，按需申请开通。' }}</p></div>
      <RouterLink class="action-button" :to="{ name: 'Plans' }">查看专业版 <AppIcon name="arrow" /></RouterLink>
    </header>
    <template v-if="loading && !session.isAdmin">
      <span class="visually-hidden" role="status">正在读取套餐…</span>
      <div class="pricing-grid" aria-hidden="true">
        <div v-for="index in 2" :key="index" class="bento-card price-card" :class="{ 'price-card--pro': index === 2 }">
          <Skeleton width="38%" height="34px" />
          <Skeleton width="80%" />
          <Skeleton width="58%" :count="3" />
          <Skeleton width="104px" height="40px" rounded="10px" />
        </div>
      </div>
    </template>
    <p v-else-if="error" role="status">暂时无法读取套餐，详细权益可在专业版页面查看。</p>
    <div v-else-if="catalog?.plans.length && !session.isAdmin" class="pricing-grid">
      <article v-for="plan in catalog.plans" :key="plan.id" class="bento-card price-card" data-home-ready
        :class="{ 'price-card--pro': plan.id === 'pro' }">
        <header>
          <h3><span class="section-emblem"><AppIcon :name="plan.id === 'pro' ? 'spark' : 'sail'" /></span>{{ plan.name }}</h3>
          <strong v-if="plan.price_label" class="price">{{ plan.price_label }}</strong>
        </header>
        <p>{{ plan.description }}</p>
        <ul>
          <li v-for="feature in plan.features" :key="feature"><AppIcon name="check" /> {{ feature }}</li>
        </ul>
        <p v-if="plan.id === catalog.current_plan_id" class="plan-state">{{ session.user ? '当前套餐' : '默认套餐' }}</p>
        <RouterLink v-else class="action-button action-button--primary" :to="{ name: 'Plans' }">
          {{ plan.request_status ? '查看申请进度' : '查看权益与申请方式' }} <AppIcon name="arrow" />
        </RouterLink>
      </article>
    </div>
  </section>
</template>

<script setup lang="ts">
import { watch } from 'vue'
import { getPlans } from '@/api/endpoints/dashboard'
import AppIcon from '@/components/common/AppIcon.vue'
import Skeleton from '@/components/common/Skeleton.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
const { data: catalog, loading, error, load } = useDashboardResource(async (signal) => {
  const result = await getPlans(signal)
  if (!Array.isArray(result?.plans)) throw new Error('Invalid plan catalog')
  return result
})
watch(() => session.status, (status) => {
  if (status !== 'checking' && status !== 'idle' && !session.isAdmin) void load()
}, { immediate: true })
</script>

<style scoped>
.pricing { display: grid; gap: var(--sp-4); }
.pricing-head, .price-card header { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: var(--sp-2); }
h2, h3, p, ul { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: clamp(24px, 2.1vw, 32px); line-height: 1.25; }
h3 { display: flex; align-items: center; gap: var(--sp-2); font-size: var(--fs-section); }
p { color: var(--c-ink-2); }
.pricing-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: var(--bento-gap); }
.price-card { display: flex; flex-direction: column; align-items: stretch; gap: var(--sp-3); padding: var(--bento-padding); --bento-surface: var(--c-white); }
.price-card--pro { --bento-surface: var(--surface-day); border-color: var(--c-selected-line); }
.price { color: var(--c-primary); font-size: clamp(22px, 2.1vw, 32px); line-height: 1.2; }
ul { display: grid; gap: var(--sp-1); margin-bottom: var(--sp-2); padding: 0; list-style: none; }
li { display: flex; align-items: baseline; gap: var(--sp-2); }
li .app-icon { flex: none; color: var(--c-primary); }
.plan-state, .price-card .action-button { margin-top: auto; align-self: start; }
.plan-state { display: flex; align-items: center; min-height: var(--h-control); font-weight: 650; }
@media (max-width: 600px) { .pricing-grid { grid-template-columns: minmax(0,1fr); } }
</style>
