import { expect, test, type Page } from '@playwright/test'

const analysis = {
  summary: '两件产品的容量相同，自家报价更低。',
  strengths: [{ title: '价格优势', detail: '报价低于竞品。', evidence: [{ product_index: 0, field: 'quote' }] }],
  opportunities: [],
  caveats: ['请核对报价时间。'],
}
const info = { product: '通勤杯', params: '500 mL', selling_points: '可拆杯盖', category: '', platform: '', market: '', languages: [] }
const report = { id: 'report-compare', status: 'done', stage: '', progress: 100, created: 1600000000, demo: false, info,
  sections: { insight: '## 市场判断', listing: '', compliance: '', quality: '' }, compliance_rows: [] }

test.beforeEach(async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.route('**/api/v1/auth/session', (route) => route.fulfill({
    json: { user: null, ai: { text: false, vision: false, image: false } },
  }))
})

function product(page: Page, title: string) { return page.getByRole('article', { name: title, exact: true }) }

test('校验商品、编辑竞品、保存草稿，并回看 AI 分析结果', async ({ page }) => {
  let calls = 0
  await page.route('**/api/v1/competitors/compare', (route) => {
    calls++
    expect(route.request().postDataJSON()).toMatchObject({
      own_product: { name: '通勤杯', quote: { currency: 'USD', amount_minor: 2000 } },
      competitors: [{ name: '轻量杯', quote: { currency: 'USD', amount_minor: 2500 } }],
      analyze: true,
    })
    return route.fulfill({
      contentType: 'text/event-stream',
      body: `event: summary_delta\ndata: {"text":"正在比较报价"}\n\nevent: done\ndata: ${JSON.stringify({ analysis, demo: false })}\n\n`,
    })
  })
  await page.goto('/#/compare')
  const own = product(page, '自家商品')
  const first = product(page, '竞品 1')
  const start = page.getByRole('button', { name: '开始 AI 竞品分析' })
  await expect(first.getByLabel(/商品名称/)).toBeHidden()
  await start.click()
  await expect(own.getByLabel(/商品名称/)).toBeFocused()
  await expect(page.getByRole('alert').filter({ hasText: '自家商品' })).toContainText('请输入商品名称。')
  await own.getByLabel(/商品名称/).fill('通勤杯')
  await own.getByLabel('报价').fill('20.001')
  await start.click()
  await expect(own.getByLabel('报价')).toBeFocused()
  await own.getByLabel('报价').fill('20')
  await start.click()
  await expect(first.getByLabel(/商品名称/)).toBeFocused()
  await first.getByLabel(/商品名称/).fill('轻量杯')
  await first.getByLabel('报价').fill('25')
  await expect(page.getByLabel('商品资料状态')).toContainText('29%')
  await first.getByRole('button', { name: '复制资料' }).click()
  const second = product(page, '竞品 2')
  await expect(second.getByLabel(/商品名称/)).toHaveValue('轻量杯')
  await second.getByRole('button', { name: '删除竞品 2' }).click()
  await expect(second).toHaveCount(0)
  await page.getByRole('button', { name: '添加竞品' }).click()
  await page.getByRole('button', { name: '添加竞品' }).click()
  await page.getByRole('button', { name: '添加竞品' }).click()
  await expect(page.getByRole('button', { name: '添加竞品' })).toBeDisabled()
  await page.getByRole('button', { name: '删除竞品 4' }).click()
  await page.getByRole('button', { name: '删除竞品 3' }).click()
  await page.getByRole('button', { name: '删除竞品 2' }).click()
  await page.getByRole('button', { name: '保存草稿' }).click()
  await expect(page.getByText('草稿已保存，可在「历史分析」中恢复。')).toBeVisible()
  await start.click()
  await expect(page.getByText(analysis.summary)).toBeVisible()
  await expect(page.getByRole('table', { name: '商品对比表' })).toContainText('自家低 USD')
  await expect(page.getByLabel('标价对比依据').locator('dd')).toHaveText(['1 件', '0 件', '0 件'])
  expect(calls).toBe(1)
  await page.reload()
  await page.getByRole('button', { name: '历史分析' }).click()
  await page.getByRole('button', { name: '查看结果' }).click()
  await expect(page.getByText(analysis.summary)).toBeVisible()
  expect(calls).toBe(1)
  await page.getByRole('button', { name: '历史分析' }).click()
  await page.getByRole('button', { name: '恢复草稿' }).click()
  await expect(own.getByLabel(/商品名称/)).toHaveValue('通勤杯')
})

test('统一入口完成链接、表格和已有报告导入', async ({ page }) => {
  await page.route('**/api/v1/competitors/import', (route) => {
    expect(route.request().postDataJSON()).toEqual({ url: 'https://example.com/bottle' })
    return route.fulfill({ json: { demo: false, product: { name: '轻量杯', specs: '500 mL', quote: null } } })
  })
  await page.route('**/api/v1/files/extract', (route) => {
    expect(route.request().headers()['content-type']).toContain('multipart/form-data')
    return route.fulfill({ json: { text: '', truncated: false, tables: [{ name: '商品', rows: [
      ['商品名称', '品牌', '报价', '币种'], ['通勤杯', '青舟', '20', 'USD'], ['轻量杯', '碧蓝', '25', 'USD'],
    ] }] } })
  })
  await page.route('**/api/v1/tasks?*', (route) => route.fulfill({ json: { tasks: [report] } }))
  await page.route('**/api/v1/tasks/report-compare', (route) => route.fulfill({ json: { task: report } }))
  await page.goto('/#/compare')
  await page.getByRole('combobox', { name: '填入商品' }).click()
  await page.getByRole('option', { name: '竞品 1', exact: true }).click()
  await page.getByLabel('竞品商品链接', { exact: true }).fill('https://example.com/bottle')
  await page.getByRole('button', { name: '导入资料', exact: true }).click()
  await expect(page.getByText(/未获取到可核实的报价/)).toBeVisible()
  await page.getByRole('button', { name: '填入所选资料' }).click()
  const first = product(page, '竞品 1')
  await expect(first.getByLabel(/商品名称/)).toHaveValue('轻量杯')
  await first.getByText('查看已导入资料').click()
  await expect(first.getByText('商品链接', { exact: true }).last()).toBeVisible()
  await page.getByRole('button', { name: 'Excel / CSV 表格' }).click()
  await page.locator('.compare-intake input[type=file]').setInputFiles({ name: 'products.csv', mimeType: 'text/csv', buffer: Buffer.from('name,price\na,20') })
  await expect(page.getByText(/导入成功 · 2 件商品/)).toBeVisible()
  const own = product(page, '自家商品')
  await expect(own.getByLabel('品牌')).toHaveValue('青舟')
  await expect(first.getByLabel('报价')).toHaveValue('25')
  await page.getByRole('button', { name: '产品分析报告', exact: true }).click()
  await page.getByRole('button', { name: '从报告一键填写' }).click()
  await page.getByRole('button', { name: /通勤杯/ }).click()
  await expect(own.getByLabel('核心规格')).toHaveValue('500 mL')
  await expect(page.getByText('已导入报告资料', { exact: true })).toBeVisible()
})

test('窄屏操作栏跟随滚动，商品图片可上传和预览', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 })
  await page.goto('/#/compare')
  const bar = page.getByLabel('竞品分析操作')
  const bottom = () => bar.evaluate((node) => window.innerHeight - node.getBoundingClientRect().bottom)
  await expect.poll(bottom).toBeGreaterThanOrEqual(60)
  const own = product(page, '自家商品')
  const sampleImage = await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = 16
    canvas.getContext('2d')!.fillRect(0, 0, 16, 16)
    return canvas.toDataURL('image/png').split(',')[1]
  })
  await own.getByLabel('自家商品图片文件').setInputFiles({
    name: 'product.png', mimeType: 'image/png', buffer: Buffer.from(sampleImage, 'base64'),
  })
  await own.getByRole('button', { name: '预览自家商品图片' }).click()
  await expect(page.getByRole('dialog', { name: '自家商品图片预览' })).toBeVisible()
  await page.getByRole('button', { name: '关闭图片预览' }).click()
  await expect(page.getByRole('dialog', { name: '自家商品图片预览' })).toBeHidden()
  await page.evaluate(() => window.scrollTo(0, 350))
  await expect.poll(bottom).toBeLessThanOrEqual(85)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
})

test('来源报告可随分析提交，失败后仍可看差异并重新分析', async ({ page }) => {
  let calls = 0
  await page.route('**/api/v1/tasks/report-compare', (route) => route.fulfill({ json: { task: report } }))
  await page.route('**/api/v1/competitors/compare', (route) => {
    calls++
    expect(route.request().postDataJSON()).toMatchObject({
      report_context: { task_id: report.id },
      own_product: { quote: { currency: 'USD' } },
      competitors: [{ quote: { currency: 'EUR' } }],
    })
    if (calls === 1) return route.fulfill({ status: 503, json: { error: { code: 'LLM_UNAVAILABLE', message: '模型暂不可用' } } })
    return route.fulfill({ json: { analysis: { ...analysis, summary: '两件商品使用不同币种。' }, demo: false } })
  })
  await page.goto('/#/compare?report=report-compare')
  await expect(page.getByText('已导入报告资料', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '查看分析示例', exact: true }).first().click()
  await expect(page.getByText('示例分析', { exact: true })).toBeVisible()
  expect(calls).toBe(0)
  await page.getByLabel('将来源报告内容纳入本次 AI 分析', { exact: true }).check()
  await product(page, '自家商品').getByLabel('报价').fill('20')
  const first = product(page, '竞品 1')
  await first.getByRole('button', { name: '展开竞品 1' }).click()
  await first.getByLabel(/商品名称/).fill('竞品杯')
  await first.getByLabel('报价').fill('22')
  await first.getByRole('combobox', { name: '币种' }).click()
  await page.getByRole('option', { name: /EUR/ }).click()
  await page.getByRole('button', { name: '开始 AI 竞品分析' }).click()
  await expect(page.getByRole('alert').filter({ hasText: '模型暂不可用' })).toBeVisible()
  await expect(page.getByRole('table', { name: '商品对比表' })).toContainText('币种不同')
  await expect(page.getByLabel('标价对比依据').locator('dd')).toHaveText(['0 件', '1 件', '0 件'])
  await page.getByRole('button', { name: '生成 AI 分析' }).click()
  await expect(page.getByText('两件商品使用不同币种。')).toBeVisible()
  expect(calls).toBe(2)
})
