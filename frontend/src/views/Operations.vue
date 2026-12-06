<template>
  <div class="operations">
    <header class="workspace-header">
      <WorkspaceHeading :feature="kind === 'activity' ? 'activity' : 'strategies'"
        :title="kind === 'activity' ? '近期运营动态' : '选品策略'" />
      <RouterLink v-if="kind === 'activity'" class="action-button" to="/"><AppIcon name="home" /> 返回首页</RouterLink>
      <RouterLink v-else class="action-button action-button--primary" to="/sales-forecast">进行销量预测 <AppIcon name="arrow" /></RouterLink>
    </header>
    <ActivityFeed v-if="kind === 'activity'" full />
    <template v-else>
      <p v-if="strategyLoading" role="status">正在读取选品策略…</p>
      <div v-else-if="strategyError" class="load-error">
        <p role="status">暂时无法获取当前推荐。</p>
        <button class="action-button" type="button" @click="loadStrategies"><AppIcon name="refresh" /> 重试</button>
      </div>
      <p v-else-if="!strategies?.items?.length">暂无推荐。</p>
      <p v-if="strategies?.demo" class="tag">示例策略</p>
      <article v-for="item in strategies?.items || []" :key="item.id" class="panel bento-card">
        <h2>{{ item.title }}</h2><p>{{ item.summary }}</p>
        <ol v-if="item.steps.length"><li v-for="(step, index) in item.steps" :key="index">{{ step }}</li></ol>
      </article>
      <article class="panel bento-card">
        <h2>选品验证清单</h2>
        <ol><li>确认类目需求、价格区间和现有竞品。</li><li>把采购、履约和合规成本纳入商品利润测算。</li><li>先用小批量验证转化和退货，再扩大投入。</li></ol>
        <RouterLink class="action-button" to="/report">创建产品分析报告 <AppIcon name="arrow" /></RouterLink>
      </article>
    </template>
  </div>
</template>

<script setup lang="ts">
import { watch } from 'vue'
import { RouterLink } from 'vue-router'
import { getStrategies } from '@/api/endpoints/dashboard'
import AppIcon from '@/components/common/AppIcon.vue'
import WorkspaceHeading from '@/components/common/WorkspaceHeading.vue'
import ActivityFeed from '@/components/dashboard/ActivityFeed.vue'
import { useDashboardResource } from '@/composables/useDashboardResource'

const props = defineProps<{ kind: 'activity' | 'strategies' }>()
const { data: strategies, loading: strategyLoading, error: strategyError, load: loadStrategies } = useDashboardResource(getStrategies)
watch(() => props.kind, (kind) => {
  if (kind === 'strategies') void loadStrategies()
}, { immediate: true })
</script>

<style scoped>
.panel { display: grid; gap: var(--sp-3); padding: var(--sp-4);  }
h1, h2, p, ul, ol { margin: 0; overflow-wrap: anywhere; }
h2 { font-size: var(--fs-section); }
.tag { justify-self: start; padding-inline: var(--sp-2); border-radius: var(--r-control); color: var(--c-primary); background: var(--c-selected); }
.action-button { justify-self: start; }
.load-error { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
</style>
