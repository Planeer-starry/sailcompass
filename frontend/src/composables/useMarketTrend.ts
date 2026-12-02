import { computed, type Ref } from 'vue'
import { getOverview, type TrendDays } from '@/api/endpoints/dashboard'
import { useDashboardResource } from './useDashboardResource'

export function useMarketTrend(days: Ref<TrendDays>) {
  const { data, loading, error, load } = useDashboardResource(async (signal) => {
    const range = days.value
    return { range, overview: await getOverview(range, signal) }
  }, { keepPreviousData: true })

  const overview = computed(() => data.value?.overview ?? null)
  const status = computed(() => {
    const shown = data.value?.range
    if (shown === undefined) return ''
    if (error.value) return `近${days.value}天读取失败，仍显示近${shown}天。再次选择可重试。`
    if (loading.value && shown !== days.value) return `正在加载近${days.value}天，当前显示近${shown}天`
    return ''
  })
  return { overview, status, loading, error, load }
}
