import { expect, test, type Page } from '@playwright/test'

async function upload(page: Page, name: string, content: string) {
  await page.getByRole('main').locator('.import-assistant input[type=file]').setInputFiles({
    name, mimeType: 'text/csv', buffer: Buffer.from(content),
  })
  const preview = page.getByRole('region', { name: '文件导入预览' })
  await expect(preview).toBeVisible()
  return preview
}

test('商品导入先核对原值，确认后只填入空白字段', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 })
  await page.goto('/#/report')
  const product = page.locator('#pf-product')
  const params = page.locator('#pf-params')
  await params.fill('保留已写规格')
  const preview = await upload(page, '商品资料.csv', '商品名称,规格\n保温杯,500 mL')
  await expect(preview.getByText('表格 · A2')).toBeVisible()
  await preview.getByRole('button', { name: '表格 · A2' }).click()
  await expect(preview.getByRole('complementary', { name: '源文件片段' })).toContainText('500 mL')
  await expect(product).toHaveValue('')
  await preview.getByRole('button', { name: '确认填入表单' }).click()
  await expect(product).toHaveValue('保温杯')
  await expect(params).toHaveValue('保留已写规格')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
})

test('仓库手动校正备货量，复用原快照并保持库存草稿未保存', async ({ page }) => {
  await page.route('**/api/v1/auth/session', route => route.fulfill({
    json: { user: { id: 'import-qa', username: 'tester', role: 'user' }, ai: { text: false, vision: false, image: false } },
  }))
  let warehouseWrites = 0
  await page.route('**/api/v1/warehouse/items*', route => {
    if (route.request().method() !== 'GET') warehouseWrites++
    return route.fulfill({ json: [] })
  })
  await page.goto('/#/warehouse-risk')
  const product = page.getByLabel('商品名称', { exact: true })
  await product.fill('已经填写的名称')
  const preview = await upload(page, '库存.csv', '仓库,SKU,备货量,在途量,商品名称\n加拿大仓,00042,35,8,报告里的名称')
  const inventory = page.getByLabel('账面库存（件）', { exact: true })
  await expect(inventory).toHaveValue('0')
  await expect(preview.getByText('在途量样例 8')).toBeVisible()
  await preview.getByText('校正表头与字段').click()
  await preview.locator('.import-column').filter({ hasText: '在途量' }).getByRole('combobox').selectOption('on_hand')
  await expect(preview.getByRole('alert')).toContainText('不能当作账面库存')
  const resolve = page.waitForRequest('**/api/v1/files/import-resolve')
  await preview.locator('.import-column').filter({ hasText: '备货量' }).getByRole('combobox').selectOption('on_hand')
  expect((await resolve).postDataJSON().overrides[0].columns).toEqual([{ column: 2, field: 'on_hand' }])
  await expect(preview.getByText('表格 · C2')).toBeVisible()
  await preview.getByRole('button', { name: '确认填入表单' }).click()
  await expect(inventory).toHaveValue('35')
  await expect(page.getByLabel('SKU', { exact: true })).toHaveValue('00042')
  await expect(product).toHaveValue('已经填写的名称')
  expect(warehouseWrites).toBe(0)
})
