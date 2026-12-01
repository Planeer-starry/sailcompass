import { test, expect } from '@playwright/test'

// M5b 全栈 E2E（demo 后端服务 dist，baseURL http://127.0.0.1:8010；sqlite 落库）。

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
  await page.locator('#im-scene').selectOption('home')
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