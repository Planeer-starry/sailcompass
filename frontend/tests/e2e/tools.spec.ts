import { test, expect } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

// M5b 全栈 E2E（demo 后端服务 dist，baseURL http://127.0.0.1:8010；sqlite 落库）。

test('拖入仓库台账后填表，确认保存前保持只读', async ({ page }) => {
  await page.route('**/api/v1/auth/session', (route) => route.fulfill({
    json: { user: { id: 'warehouse-test', username: '仓管', role: 'user' }, ai: { text: false, vision: false, image: false } },
  }))
  const writes: unknown[] = []
  await page.route('**/api/v1/warehouse/items', (route) => {
    if (route.request().method() === 'GET') return route.fulfill({ json: [] })
    const stock = route.request().postDataJSON()
    writes.push(stock)
    return route.fulfill({ status: 201, json: {
      id: 'stock-1', revision: 1, stock, forecast: null,
      overview: { level: 'unknown', available: 28, first_finding: null },
    } })
  })
  await page.goto('/#/warehouse-risk')
  const zone = page.getByRole('region', { name: '导入仓库表格' }).locator('.file-intake')
  await expect(zone.getByRole('button', { name: '选择文件' })).toBeEnabled()
  const source = Array.from(readFileSync(resolve('tests/e2e/fixtures/warehouse-synthetic-ledger.xlsx')))
  const dataTransfer = await page.evaluateHandle(bytes => {
    const transfer = new DataTransfer()
    transfer.items.add(new File([new Uint8Array(bytes)], '合成仓库台账.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    }))
    return transfer
  }, source)
  await zone.dispatchEvent('drop', { dataTransfer })

  const preview = page.getByRole('region', { name: '文件导入预览' })
  const product = page.getByRole('textbox', { name: '商品名称', exact: true })
  await expect(preview).toBeVisible()
  await expect(product).toHaveValue('')
  expect(writes).toEqual([])
  await preview.getByRole('button', { name: '确认填入表单', exact: true }).click()

  await expect(product).toHaveValue('保温杯')
  await expect(page.getByLabel('SKU', { exact: true })).toHaveValue('0032')
  await expect(page.getByLabel('税费金额')).toHaveValue(/^123\.50?$/)
  await expect(page.getByLabel('日销量记录')).toHaveValue('2026-11-14,2\n2026-11-15,0')
  expect(writes).toEqual([])

  await page.getByRole('button', { name: '保存库存与税费' }).click()
  await expect(page.getByText('库存与税费已保存。')).toBeVisible()
  await expect(page.getByLabel('日销量记录')).toHaveValue('2026-11-14,2\n2026-11-15,0')
  expect(writes).toEqual([expect.objectContaining({ sku: '0032', on_hand: 30, product: '保温杯' })])
})

test('窄屏生图可以多选类型并一次提交', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 760 })
  await page.route('**/api/v1/images?*', (route) => route.fulfill({ json: { images: [] } }))
  const kinds: string[] = []
  await page.route('**/api/v1/images/generate', (route) => {
    const { image_kind } = route.request().postDataJSON()
    kinds.push(image_kind)
    return route.fulfill({ json: { images: [{ url: '/icon.svg' }], demo: true } })
  })
  await page.goto('/#/image')
  const outputType = page.locator('#im-kind')
  const menu = page.getByRole('dialog', { name: '图片类型', exact: true })

  await outputType.click()
  await expect(menu.getByRole('checkbox')).toHaveCount(5)
  const bounds = await menu.boundingBox()
  expect(bounds!.x).toBeGreaterThanOrEqual(0)
  expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(375)
  await menu.getByRole('checkbox', { name: '商品详情图', exact: true }).check()
  await menu.getByRole('button', { name: '完成' }).click()
  await expect(outputType).toHaveText('商品主图、商品详情图')
  await page.locator('#im-product').fill('保温杯')
  await page.getByRole('button', { name: '生成 2 张图片' }).click()
  await expect(page.locator('.result-group')).toHaveCount(2)
  expect(kinds.sort()).toEqual(['detail', 'main'])
})

test('问答：示例填入→发送→回答气泡（演示）', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 950 })
  await page.goto('/#/ask')
  await page.locator('.example-card').first().click()
  const input = page.getByPlaceholder('例如：CE 认证一定要做吗？')
  await expect(input).not.toHaveValue('')
  await expect(page.locator('.bubble--assistant')).toHaveCount(0) // 点示例不自动发送

  await page.locator('button.send').click()
  await expect(page.locator('.bubble--assistant').first()).toBeVisible({ timeout: 15000 })
  await page.screenshot({ path: '../docs/screenshots/M5/1280-ask.png', fullPage: true })
})

test('小罗盘默认收起附件与示例，回复后仍可再次展开', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 760 })
  await page.route('**/api/v1/auth/session', (route) => route.fulfill({
    json: { user: null, ai: { text: false, vision: false, image: false } },
  }))
  const questions: string[] = []
  await page.route('**/api/v1/ask', (route) => {
    questions.push(route.request().postDataJSON().question)
    return route.fulfill({ json: { answer: '请先核对目标市场和商品类别。\n\n'.repeat(24), demo: true } })
  })
  await page.goto('/#/help')
  // 窄屏使用固定底栏而非桌面浮球，打开的是原页上的小罗盘对话框。
  await expect(page.getByRole('button', { name: '打开小罗盘' })).toHaveCount(0)
  await page.getByRole('link', { name: '小罗盘', exact: true }).click()
  await expect(page).toHaveURL(/#\/help$/)
  const panel = page.getByRole('dialog', { name: '小罗盘', exact: true })
  await expect(panel).toBeVisible()
  const tools = panel.getByRole('button', { name: '附件与示例问题' })
  const transcript = panel.getByRole('region', { name: '小罗盘对话' })
  const examples = panel.getByRole('region', { name: '示例问题' })
  const input = panel.getByRole('textbox', { name: '给小罗盘的问题' })
  const first = 'CE 认证一定要做吗？'
  const next = '跨境物流怎么选？'

  await expect(tools).toHaveAttribute('aria-expanded', 'false')
  await expect(examples).toHaveCount(0)
  const height = () => transcript.evaluate((element) => element.clientHeight)
  const collapsedHeight = await height()
  await tools.click()
  await expect(tools).toHaveAttribute('aria-expanded', 'true')
  await expect(examples.getByRole('button')).toHaveCount(4)
  await expect.poll(height).toBeLessThan(collapsedHeight - 60)
  await examples.getByRole('button', { name: first }).click()
  await expect(input).toHaveValue(first)
  await expect(input).toBeFocused()
  await expect(tools).toHaveAttribute('aria-expanded', 'false')
  expect(questions).toEqual([])
  await panel.getByRole('button', { name: '发送', exact: true }).click()
  await expect(panel.getByText('演示回复')).toBeVisible()

  await tools.click()
  await expect(examples.getByRole('button')).toHaveCount(4)
  for (const button of await examples.getByRole('button').all()) {
    await expect(button).toBeInViewport()
  }
  await examples.getByRole('button', { name: next }).click()
  await expect(input).toHaveValue(next)
  expect(questions).toEqual([first])
  await input.press('Enter')
  await expect(panel.getByText('演示回复')).toHaveCount(2)
  expect(questions).toEqual([first, next])
})

test('小罗盘收起工具后继续读取附件并保留发送内容', async ({ page }) => {
  await page.route('**/api/v1/auth/session', (route) => route.fulfill({
    json: { user: null, ai: { text: false, vision: false, image: false } },
  }))
  let finishExtraction!: () => void
  const extractionReady = new Promise<void>((resolve) => { finishExtraction = resolve })
  await page.route('**/api/v1/files/extract', async (route) => {
    await extractionReady
    await route.fulfill({ json: { text: 'SKU 42 的可售库存为 30 件。', truncated: false, tables: [] } })
  })
  await page.route('**/api/v1/ask', (route) => route.fulfill({ json: { answer: '附件已收到。', demo: true } }))

  await page.goto('/#/help')
  await page.getByRole('button', { name: '打开小罗盘' }).click()
  const panel = page.getByRole('dialog', { name: '小罗盘', exact: true })
  const toggle = panel.getByRole('button', { name: '附件与示例问题' })
  await toggle.click()
  await panel.locator('input[type=file]').setInputFiles({ name: '库存.txt', mimeType: 'text/plain', buffer: Buffer.from('库存') })
  await expect(panel.getByText('正在读取附件…')).toBeVisible()
  await toggle.click()
  finishExtraction()
  await expect(toggle).toHaveAttribute('aria-expanded', 'false')
  await expect(panel.getByRole('group', { name: '已添加的附件' })).toContainText('库存.txt')
  const outgoing = page.waitForRequest('**/api/v1/ask')
  await panel.getByRole('button', { name: '发送', exact: true }).click()
  expect((await outgoing).postDataJSON().attachment_text).toBe('SKU 42 的可售库存为 30 件。')
  await expect(panel.getByText('附件已收到。')).toBeVisible()
  await panel.getByRole('button', { name: '移除附件' }).click()
  await expect(panel.getByRole('group', { name: '已添加的附件' })).toHaveCount(0)
})

test('翻译：选 3 语言→结果带中文对照', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 950 })
  await page.goto('/#/translate')
  await page.locator('#tr-text').fill('这款 316 不锈钢保温杯保温 12 小时，适合通勤。')
  for (const zh of ['英语', '德语', '法语']) {
    await page.locator('.lang-chip').filter({ hasText: zh }).click()
  }
  await page.getByRole('button', { name: '开始翻译' }).click()
  await expect(page.getByText('翻译完成', { exact: false })).toBeVisible({ timeout: 15000 })
  await expect(page.getByText('中文对照').first()).toBeVisible()
  await page.screenshot({ path: '../docs/screenshots/M5/1280-translate.png', fullPage: true })
})

test('生图：演示生成→图集→刷新后仍在（落库）', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 950 })
  await page.goto('/#/image')
  await page.locator('#im-product').fill('不锈钢保温杯 500ml')
  await page.getByRole('combobox', { name: '场景', exact: true }).click()
  await page.getByRole('option', { name: '家居', exact: true }).click()
  await page.getByRole('button', { name: '开始生成' }).click()
  await expect(page.locator('.gallery-item').first()).toBeVisible({ timeout: 30000 })
  await expect(page.locator('.gallery-item .ai-badge').first()).toBeVisible()
  await page.screenshot({ path: '../docs/screenshots/M5/1280-image.png', fullPage: true })

  // 刷新：后端 image_asset 落库，图集仍可读回
  await page.reload()
  await expect(page.locator('.gallery-item').first()).toBeVisible({ timeout: 20000 })
})

test('设置：测试连通显示四态之一（失败原因）', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 950 })
  await page.route('**/api/v1/auth/session', (route) => route.fulfill({ status: 404, json: {} }))
  await page.goto('/#/settings')
  await page.getByRole('button', { name: '测试连通' }).first().click()
  await expect(page.getByText(/请填写|延迟\s*\d+ms|连通成功|失败/).first()).toBeVisible({ timeout: 15000 })
  await page.screenshot({ path: '../docs/screenshots/M5/1280-settings.png', fullPage: true })
})

for (const [name, route] of [
  ['ask', '/#/ask'],
  ['translate', '/#/translate'],
  ['image', '/#/image'],
  ['help', '/#/help'],
  ['about', '/#/about'],
  ['settings', '/#/settings'],
] as const) {
  test(`375 ${name} 单列无横向滚动`, async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 800 })
    await page.goto(route)
    await page.waitForLoadState('domcontentloaded')
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    expect(overflow, `${name} 横向溢出`).toBeLessThanOrEqual(0)
    if (name === 'ask') await page.screenshot({ path: '../docs/screenshots/M5/375-ask.png', fullPage: true })
  })
}
