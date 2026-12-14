import { expect, test } from '@playwright/test'

const marketResult = {
  demo: false, generated_at: '2026-12-12T12:00:00+08:00',
  scope: { market: '美国', platform: 'Amazon' },
  window: { from: '2026-12-13', to: '2027-01-11' },
  summary: '建议先观察家居产品需求。',
  limitations: ['暂无成交证据。'],
  candidates: [{
    id: 'a', product: '抽屉分隔板', category: '家居生活', decision: 'watch', reason: '用途清晰。',
    risk: '价格和竞品覆盖待核实。', next_step: '核对同站点商品和订单记录。', source_ids: ['search'],
    estimate: { low: 141, high: 260, basis: 'sales_history', confidence: 'low', assumptions: '需要成交数据。' },
  }],
  sources: [{ id: 'search', title: '站内搜索记录', kind: 'search_interest', url: null, through: '2026-12-12' }],
}
const catalog = {
  version: 'test', markets: [{ group: '目录', items: ['美国', '德国'] }],
  platforms: [{ group: '目录', items: ['Amazon', 'eBay'] }],
  categories: ['家居生活', '宠物用品', '户外用品'], languages: [], defaults: {},
}

test.beforeEach(async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.route('**/api/v1/auth/session', (route) => route.fulfill({ json: { user: null, ai: { text: false, vision: false, image: false } } }))
  await page.route('**/api/v1/catalog', (route) => route.fulfill({ json: catalog }))
})

test('可选择目录、编辑多关键词，显示真实查询进度、失败原因与历史', async ({ page }) => {
  let finishQuery!: () => void
  const delayed = new Promise<void>((resolve) => { finishQuery = resolve })
  const submitted: string[] = []
  await page.route('**/api/v1/sales-forecasts/analyze', async (route) => {
    const { query, market, platform, horizon_days } = route.request().postDataJSON()
    submitted.push(query)
    expect({ market, platform, horizon_days }).toEqual({ market: '美国', platform: 'Amazon', horizon_days: 90 })
    if (query === '露营灯') {
      await delayed
      await route.fulfill({ status: 503, json: { error: { code: 'SOURCE_UNAVAILABLE', message: '来源公开服务超时' } } })
    } else await route.fulfill({ json: marketResult })
  })
  await page.goto('/#/sales-forecast')
  await expect(page.getByRole('heading', { name: '等待启动市场分析' })).toBeVisible()
  const start = page.getByRole('button', { name: '开始 AI 市场分析' })
  await start.click()
  await expect(page.getByRole('combobox', { name: '目标市场' })).toBeFocused()
  await expect(page.getByRole('alert')).toContainText('请填写目标市场和销售渠道。')
  await page.getByRole('button', { name: '展开目标市场选项' }).click()
  await page.getByRole('option', { name: '美国', exact: true }).click()
  await page.getByRole('button', { name: '展开销售渠道选项' }).click()
  await page.getByRole('option', { name: 'Amazon', exact: true }).click()
  await page.getByRole('combobox', { name: '预测周期' }).click()
  await page.getByRole('option', { name: '未来 90 天', exact: true }).click()
  await page.getByRole('button', { name: '家居生活', exact: true }).click()
  const keywords = page.getByLabel('研究关键词', { exact: true })
  await keywords.fill('保温杯，露营灯，忽略词')
  await keywords.press('Enter')
  await page.getByRole('button', { name: '删除关键词 忽略词' }).click()
  await start.click()
  await expect(page.getByText(/已完成 2 \/ 3 个查询/)).toBeVisible()
  finishQuery()
  await expect(page.getByRole('heading', { name: '部分条件分析失败' })).toBeVisible()
  await expect(page.getByText(/来源公开服务超时/)).toBeVisible()
  expect(submitted.sort()).toEqual(['保温杯', '家居生活', '露营灯'].sort())
  await expect(page.getByText('当前结果暂无市场趋势数据')).toBeVisible()
  await expect(page.getByText('141–260 件')).toHaveCount(0)
  await page.getByRole('group', { name: '切换分析条件' }).getByRole('button', { name: '保温杯' }).click()
  await expect(page.getByRole('button', { name: '保温杯', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await page.reload()
  await page.getByRole('button', { name: '历史分析记录' }).click()
  await expect(page.getByText('部分完成', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '查看报告' }).click()
  await expect(page.getByRole('heading', { name: '市场需求分析' })).toBeVisible()
  expect(submitted).toHaveLength(3)
})

test('导入已完成报告与表格，单独绘制真实日销量样本', async ({ page }) => {
  const report = { id: 'completed-forecast', status: 'done', created: 1600000000, demo: false,
    info: { market: '德国', platform: 'eBay', category: '家居生活', product: '保温杯' } }
  const sales = Array.from({ length: 14 }, (_, index) => ({ day: '2026-12-' + String(index + 1).padStart(2, '0'), units: index }))
  let fileCount = 0
  await page.route('**/api/v1/tasks?*', (route) => route.fulfill({ json: { tasks: [report] } }))
  await page.route('**/api/v1/tasks/completed-forecast', (route) => route.fulfill({ json: { task: report } }))
  await page.route('**/api/v1/files/extract', (route) => {
    expect(route.request().headers()['content-type']).toContain('multipart/form-data')
    fileCount++
    const rows = fileCount === 1 ? [['目标市场', '销售渠道', '关键词'], ['美国', 'Amazon', '收纳']]
      : [['日期', '日销量'], ...sales.map((item) => [item.day, String(item.units)])]
    return route.fulfill({ json: { text: '', truncated: false, tables: [{ name: '数据', rows }] } })
  })
  await page.route('**/api/v1/sales-forecasts/history-preview', (route) => {
    const request = route.request().postDataJSON()
    expect(request.sales).toEqual(sales)
    return route.fulfill({ json: { basis: 'sales_history', observed_from: sales[0].day, observed_to: sales[13].day,
      horizon_days: request.horizon_days, units_low: 90, units_high: 300, sales } })
  })
  await page.goto('/#/sales-forecast')
  await page.getByRole('button', { name: '从报告一键填写' }).click()
  await page.getByRole('button', { name: /保温杯/ }).click()
  await expect(page.getByRole('combobox', { name: '目标市场' })).toHaveValue('德国')
  await expect(page.getByRole('combobox', { name: '销售渠道' })).toHaveValue('eBay')
  await expect(page.getByRole('combobox', { name: '商品类目' })).toHaveValue('家居生活')
  const picker = page.locator('.import-pane input[type=file]')
  await picker.setInputFiles({ name: '条件.csv', mimeType: 'text/csv', buffer: Buffer.from('目标市场,销售渠道,关键词\n美国,Amazon,收纳') })
  await expect(page.getByText('条件.csv', { exact: true })).toBeVisible()
  await expect(page.getByRole('combobox', { name: '目标市场' })).toHaveValue('德国')
  await expect(page.getByLabel('已添加关键词')).toContainText('收纳')
  await picker.setInputFiles({ name: '销量.csv', mimeType: 'text/csv', buffer: Buffer.from('日期,日销量\n') })
  await expect(page.getByText('14 条销量记录 · 解析成功')).toBeVisible()
  await expect(page.getByText('90–300 件')).toBeVisible()
  await expect(page.locator('.sales-chart polyline')).toBeVisible()
  await page.getByText('查看历史成交数据', { exact: true }).click()
  await expect(page.getByRole('table', { name: '历史成交样本' }).getByRole('row')).toHaveCount(15)
  await page.getByRole('combobox', { name: '预测周期' }).click()
  await page.getByRole('option', { name: '未来 60 天', exact: true }).click()
  await page.getByRole('button', { name: '按当前周期计算' }).click()
  await expect(page.getByText('未来 60 天参考区间', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '移除已上传文件' }).click()
  await expect(page.getByText('90–300 件')).toHaveCount(0)
  await expect(page.getByText('等待上传', { exact: true })).toBeVisible()
})

test('手机端示例明确标记且可取消请求', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 })
  let releaseRequest!: () => void
  const gate = new Promise<void>((resolve) => { releaseRequest = resolve })
  await page.route('**/api/v1/sales-forecasts/analyze', async (route) => {
    await gate
    await route.fulfill({ json: marketResult }).catch(() => {})
  })
  await page.goto('/#/sales-forecast')
  await page.getByRole('button', { name: '查看分析示例' }).click()
  await expect(page.getByText('示例报告', { exact: true })).toBeVisible()
  await expect(page.locator('.market-results svg polyline')).toHaveCount(0)
  await page.getByRole('combobox', { name: '目标市场' }).fill('美国')
  await page.getByRole('combobox', { name: '销售渠道' }).fill('Amazon')
  await page.getByRole('button', { name: '开始 AI 市场分析' }).click()
  await expect(page.getByRole('heading', { name: '正在请求市场分析' })).toBeVisible()
  await page.getByRole('button', { name: '取消分析' }).click()
  releaseRequest()
  await expect(page.getByText(/本次请求已取消/)).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
})

test('仅重试失败项保留成功报告和原条件，成交区间不混到搜索热度下', async ({ page }) => {
  const calls: string[] = []
  await page.route('**/api/v1/sales-forecasts/analyze', route => {
    const { query, platform } = route.request().postDataJSON()
    calls.push(query + '/' + platform)
    if (query === '杯子' && calls.filter(c => c.startsWith('杯子/')).length === 1) return route.fulfill({ status: 503, json: {} })
    const sources = [{ ...marketResult.sources[0], kind: 'observed_sales', title: '单品历史成交' }]
    return route.fulfill({ json: query === '杯子' ? { ...marketResult, sources } : marketResult })
  })
  await page.goto('/#/sales-forecast')
  await page.getByRole('combobox', { name: '目标市场' }).fill('美国')
  await page.getByRole('combobox', { name: '销售渠道' }).fill('Amazon')
  await page.getByLabel('研究关键词', { exact: true }).fill('收纳,杯子')
  await page.getByRole('button', { name: '开始 AI 市场分析' }).click()
  await expect(page.getByText('只有市场线索，不能据此估算销量。')).toBeVisible()
  await expect(page.getByText('141–260 件')).toHaveCount(0)
  await page.getByRole('combobox', { name: '销售渠道' }).fill('eBay')
  await page.getByRole('button', { name: /仅重试失败项/ }).click()
  await page.getByRole('group', { name: '切换分析条件' }).getByRole('button', { name: '杯子' }).click()
  await page.getByText(/单店销量参考/).click()
  await expect(page.getByText('141–260 件')).toBeVisible()
  expect(calls.slice(0, 2).sort()).toEqual(['收纳/Amazon', '杯子/Amazon'].sort())
  expect(calls.slice(2)).toEqual(['杯子/Amazon'])
})

test('导入成交记录不会混合多站点或跳过缺失日期', async ({ page }) => {
  let calls = 0
  let mixed = true
  await page.route('**/api/v1/files/extract', route => {
    const rows = [['日期', '日销量', '市场', '渠道', 'SKU'], ...Array.from({ length: 14 }, (_, i) => [
      '2026-12-' + String(i + 1 + (!mixed && i === 13 ? 1 : 0)).padStart(2, '0'), '0',
      mixed && i === 0 ? '德国' : '美国', 'Amazon', 'SC-500',
    ])]
    return route.fulfill({ json: { text: '', truncated: false, tables: [{ name: '日销量', rows }] } })
  })
  await page.route('**/api/v1/sales-forecasts/history-preview', route => { calls++; return route.abort() })
  await page.goto('/#/sales-forecast')
  const picker = page.locator('.import-pane input[type=file]')
  const upload = (name: string) => picker.setInputFiles({ name, mimeType: 'text/csv', buffer: Buffer.from('日期,日销量,市场,渠道,SKU') })
  await upload('多个市场.csv')
  await expect(page.getByText(/每次仅支持同一市场/)).toBeVisible()
  mixed = false
  await upload('缺少日期.csv')
  await expect(page.getByText(/销售日期必须连续且不能重复/)).toBeVisible()
  expect(calls).toBe(0)
})
