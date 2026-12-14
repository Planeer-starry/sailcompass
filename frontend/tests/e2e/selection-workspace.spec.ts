import { expect, test, type Page } from '@playwright/test'

const path = '/#/sales-forecast?view=opportunities'
const api = '**/api/v1/selection/'
const sample = {
  id: 'market-bottle', rank: 1, product: '通勤杯', category: '家居生活', keyword: '水杯',
  market: '美国', platform: 'Amazon', observed_at: '2026-12-11', score: 62, coverage: 78,
  scores: { demand: 53, competition: 80, profit: 25, trend: null, coverage: 78 },
  demand: 53, trend: 'unknown', trend_change: null, competition: 'low', competitors: 10, margin: 25,
  price: { currency: 'USD', low: '19.99', high: '26.00', day: '2026-12-11' }, economics: null,
  series: [{ kind: 'market_signal', source: '测试市场观测表', source_url: null, method: '同类目日指数',
    from: '2026-12-10', to: '2026-12-11', points: [{ day: '2026-12-10', value: 50 }, { day: '2026-12-11', value: 56 }] }],
}
const response = { market: '美国', platform: 'Amazon', from: '2026-11-12', to: '2026-12-11', items: [sample] }

test.beforeEach(async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.route('**/api/v1/auth/session', route => route.fulfill({
    json: { user: { id: 'user-selection', username: 'qa', role: 'user' }, ai: { text: false, vision: false, image: false } },
  }))
  await page.route(api + 'pool', route => route.fulfill({ json: [] }))
  await page.route(api + 'datasets', route => route.fulfill({ json: [] }))
  await page.route(api + 'research/jobs', route => route.fulfill({ json: [] }))
})

async function openRanking(page: Page) {
  await page.goto(path)
  const form = page.locator('.scope-panel')
  await form.getByLabel('目标市场').fill('美国')
  await form.getByLabel('销售平台').fill('Amazon')
  await form.getByLabel('商品关键词').fill('通勤杯')
  return form.getByRole('button', { name: '查询机会' })
}

test('收藏初始化失败独立重试，查询失败不是空榜，旧筛选结果不残留', async ({ page }) => {
  let lists = 0
  let queries = 0
  await page.route(api + 'pool', route => ++lists === 1
    ? route.fulfill({ status: 404, json: { detail: 'Not Found' } }) : route.fulfill({ json: [] }))
  await page.route(api + 'opportunities/query', route => {
    queries++
    return queries === 1 ? route.fulfill({ status: 404, json: { detail: 'Not Found' } })
      : route.fulfill({ json: { ...response, items: queries === 2 ? [] : [sample] } })
  })
  const submit = await openRanking(page)
  const panel = page.getByRole('region', { name: '选品机会排行榜' })
  await expect(page.getByText('选品库读取失败', { exact: true })).toBeVisible()
  await expect(page.getByText('Not Found', { exact: true })).toHaveCount(0)
  await expect(panel).not.toContainText('暂无查询结果')
  await submit.click()
  await expect(panel.getByRole('alert')).toContainText('HTTP 404')
  await expect(panel).not.toContainText('查询完成')
  await page.getByRole('button', { name: '重试读取选品库' }).click()
  await expect(page.getByText('选品库读取失败', { exact: true })).toHaveCount(0)
  await panel.getByRole('button', { name: '重试查询' }).click()
  await expect(panel).toContainText('查询完成，此范围没有可用观测或成交记录')
  await expect(page.locator('.scope-panel').getByLabel('商品关键词')).toHaveValue('通勤杯')
  await submit.click()
  await expect(panel.getByRole('link', { name: '通勤杯' })).toBeVisible()
  await page.locator('.scope-panel').getByLabel('目标市场').fill('日本')
  await expect(panel.getByRole('table')).toHaveCount(0)
  expect(lists).toBe(2)
  expect(queries).toBe(3)
})

test('慢响应不能覆盖新站点；缺失来源结构时不呈现错误数据', async ({ page }) => {
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  let count = 0
  await page.route(api + 'opportunities/query', async route => {
    count++
    if (count === 1) {
      await pending
      await route.fulfill({ json: response }).catch(() => {})
    } else if (count === 2) {
      await route.fulfill({ json: { ...response, market: '日本', items: [{ ...sample, market: '日本', product: '日本站样本' }] } })
    } else {
      await route.fulfill({ json: { ...response, items: [{ ...sample, series: [] }] } })
    }
  })
  const submit = await openRanking(page)
  await submit.click()
  await expect(page.getByText('正在读取市场观测和自有成交记录…')).toBeVisible()
  await page.locator('.scope-panel').getByLabel('目标市场').fill('日本')
  await submit.click()
  await expect(page.getByRole('link', { name: '日本站样本' })).toBeVisible()
  release()
  await submit.click()
  await expect(page.getByText(/返回的选品资料不完整/)).toBeVisible()
  await expect(page.locator('.rank-panel table')).toHaveCount(0)
})

test('收藏不可用仍可读普通详情，指数与销量并列时标出单位，切换渠道清除旧对比', async ({ page }) => {
  await page.route(api + 'pool', route => route.fulfill({ status: 503, json: {} }))
  await page.route(api + 'opportunities/query', route => {
    const { market } = route.request().postDataJSON()
    if (market === '德国') return route.fulfill({ json: { ...response, market, items: [{ ...sample, id: 'sales-cup', market,
      series: [{ ...sample.series[0], kind: 'observed_sales', source: '德国仓', method: '单 SKU 日销量' }] }] } })
    return route.fulfill({ json: response })
  })
  await page.goto('/#/sales-forecast/opportunity/market-bottle?market=美国&platform=Amazon')
  await expect(page.getByRole('heading', { name: '通勤杯' })).toBeVisible()
  await expect(page.getByText('53 / 100', { exact: true })).toBeVisible()
  await expect(page.getByText(/当前商品资料仍可查看/)).toBeVisible()
  await page.getByLabel('对比市场').fill('德国')
  await page.getByRole('button', { name: '查询对比数据' }).click()
  await expect(page.getByText(/两边的指标类型不同/)).toBeVisible()
  const charts = page.locator('.contrast-charts')
  await expect(charts).toContainText('指数 · 0–100')
  await expect(charts).toContainText('件 / 日')
  await page.getByLabel('对比渠道').fill('eBay')
  await expect(charts).toHaveCount(0)
})

test('收藏快照丢失不得静默切换为新数据，失败时可以重读', async ({ page }) => {
  let requests = 0
  let reads = 0
  await page.route(api + 'pool', route => ++reads === 1
    ? route.fulfill({ status: 404, json: { detail: 'Not Found' } }) : route.fulfill({ json: [] }))
  await page.route(api + 'opportunities/query', route => { requests++; return route.fulfill({ json: response }) })
  await page.goto('/#/sales-forecast/opportunity/market-bottle?saved=1&market=美国&platform=Amazon')
  await expect(page.getByRole('alert')).toContainText('HTTP 404')
  await page.getByRole('button', { name: '重新读取' }).click()
  await expect(page.getByRole('alert')).toContainText('此收藏已不可用')
  expect(requests).toBe(0)
})

test('联网调研进度读取中断只重读原任务，不重复提交', async ({ page }) => {
  const job = {
    id: 'research-1', created_at: '2026-12-12T12:30:00Z', updated_at: '2026-12-12T12:30:00Z',
    query: { market: '美国', platform: 'Amazon', query: '通勤杯', days: 30 },
    status: 'running', steps: [], sources: [], error: null, report: null,
  }
  let reads = 0
  let posts = 0
  await page.route(api + 'research/jobs', route => {
    if (route.request().method() === 'POST') posts++
    return route.fulfill({ json: [job] })
  })
  await page.route(api + 'research/jobs/research-1/events', route => route.fulfill({ status: 503, json: {} }))
  await page.route(api + 'research/jobs/research-1', route => {
    reads++
    if (reads === 2) return route.fulfill({ status: 404, json: { detail: 'Not Found' } })
    return route.fulfill({ json: { ...job, status: reads === 1 ? 'running' : 'completed' } })
  })
  await page.goto(path)
  const research = page.getByRole('region', { name: '联网市场调研' })
  await expect(research.getByRole('alert')).toContainText('HTTP 404')
  await research.getByRole('button', { name: '重新读取任务' }).click()
  await expect(research.getByRole('status')).toContainText('调研完成')
  await expect(page.getByRole('button', { name: '联网分析' })).toBeEnabled()
  expect([reads, posts]).toEqual([3, 0])
})
