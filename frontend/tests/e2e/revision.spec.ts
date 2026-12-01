import { test, expect } from '@playwright/test'
import { readFileSync } from 'node:fs'

// M4b 全栈 E2E（demo 后端服务 dist，baseURL http://127.0.0.1:8010）。
const norm = (s: string) => s.replace(/[#>*`_\-|]/g, '').replace(/\s+/g, '')

async function createDone(request: import('@playwright/test').APIRequestContext, product: string) {
  const created = await request.post('/api/v1/tasks', { data: { product, market: '美国' } })
  const tid = (await created.json()).task.id as string
  for (let i = 0; i < 160; i += 1) {
    const snap = await request.get(`/api/v1/tasks/${tid}`)
    const st = (await snap.json()).task.status as string
    if (st === 'done' || st === 'failed') break
    await new Promise((r) => setTimeout(r, 120))
  }
  return tid
}

test('1280 改写→待复核→重质检→删除确认→ChatPanel→上限→回退导出', async ({ page, request }) => {
  const tid = await createDone(request, '316 不锈钢保温杯')
  const before = (await (await request.get(`/api/v1/tasks/${tid}`)).json()).task
  const origListing: string = before.sections.listing

  await page.setViewportSize({ width: 1280, height: 950 })
  await page.goto(`/#/report/${tid}`)
  await page.locator('.section-tabs').waitFor({ timeout: 20000 })

  // 切到 listing 段并改写
  await page.locator('button.tab').filter({ hasText: '上架文案' }).click()
  await page.getByRole('button', { name: '改写本段' }).click()
  await page.locator('#rewrite-instruction').fill('更突出性价比与防漏')
  const rewriteResp = page.waitForResponse(
    (r) => r.url().includes(`/api/v1/tasks/${tid}/sections/listing`) && r.request().method() === 'PATCH',
  )
  await page.getByRole('button', { name: '提交改写' }).click()
  expect((await rewriteResp).status()).toBe(200)

  // 1) quality 出现「待复核」徽标
  const qualityTab = page.locator('.tab-row button.tab').filter({ hasText: '交叉质检' })
  await expect(qualityTab.locator('.tab-review')).toBeVisible({ timeout: 10000 })

  // 2) 重新质检 → quality 徽标消失（切到质检段再操作）
  await page.locator('button.tab').filter({ hasText: '交叉质检' }).click()
  await page.getByRole('button', { name: '重新质检' }).click()
  await expect(qualityTab.locator('.tab-review')).toHaveCount(0, { timeout: 10000 })

  // 3) 删除版本弹确认框
  await page.locator('.revision-history .rh-btn').filter({ hasText: '删除' }).first().click()
  await expect(page.locator('.rh-modal')).toBeVisible()
  await page.locator('.rh-modal .rh-btn').filter({ hasText: '取消' }).click()
  await expect(page.locator('.rh-modal')).toHaveCount(0)

  // 4) ChatPanel 发追问 → 回答气泡（演示）
  await page.locator('button.tab').filter({ hasText: '市场洞察' }).click()
  await page.locator('#chat-input').fill('这个市场准入难吗')
  await page.locator('#chat-input').press('Enter')
  await expect(page.locator('.cp-bubble--assistant').first()).toBeVisible({ timeout: 10000 })
  await expect(page.locator('.cp-bubble--assistant').first()).toContainText('演示')
  await page.screenshot({ path: '../docs/screenshots/M4/1280-report-chat.png', fullPage: true })

  // 5) 清合规待处理（导出 gate），API 循环改写 listing 至上限
  const rows = (await (await request.get(`/api/v1/tasks/${tid}`)).json()).task.compliance_rows as Array<{ row_key: string; risk_level: string }>
  for (const row of rows.filter((r) => ['红', '黄'].includes(r.risk_level))) {
    await request.patch(`/api/v1/tasks/${tid}/compliance/${row.row_key}`, { data: { status: '已整改' } })
  }
  let limited = false
  for (let i = 0; i < 26; i += 1) {
    const r = await request.patch(`/api/v1/tasks/${tid}/sections/listing`, { data: { instruction: `调整第${i}次` } })
    if (r.status() === 409) { limited = true; break }
  }
  expect(limited).toBeTruthy()

  await page.reload()
  await page.locator('.section-tabs').waitFor({ timeout: 20000 })
  await page.locator('button.tab').filter({ hasText: '上架文案' }).click()
  await page.locator('.revision-history').waitFor({ timeout: 20000 })
  await expect(page.locator('.rh-limit')).toContainText('已达')

  // 6) 回退到第 1 版并导出 md，导出文本应含回退版（原始 listing）内容
  await page.locator('.rh-item').filter({ hasText: '第 1 版' }).locator('.rh-btn').filter({ hasText: '回退' }).click()
  await page.waitForTimeout(800)
  const bodyText = norm((await page.locator('.md-body').first().textContent()) || '')
  expect(bodyText).toContain(norm(origListing).slice(0, 16))

  await page.getByRole('button', { name: '导出报告' }).click()
  await page.locator('input[name="export-format"][value="md"]').check()
  const dl = page.waitForEvent('download', { timeout: 20000 })
  await page.locator('.dialog .btn-primary').click()
  const download = await dl
  const savedPath = (await download.path()) as string
  const mdText = readFileSync(savedPath, 'utf8')
  expect(norm(mdText)).toContain(norm(origListing).slice(0, 16))
  await page.screenshot({ path: '../docs/screenshots/M4/1280-restore-export.png', fullPage: true })
})

test('375 窄屏报告无横向滚动', async ({ page, request }) => {
  const tid = await createDone(request, '蓝牙耳机')
  await page.setViewportSize({ width: 375, height: 800 })
  await page.goto(`/#/report/${tid}`)
  await page.locator('.report').waitFor({ timeout: 20000 })
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(0)
  await page.screenshot({ path: '../docs/screenshots/M4/375-report.png', fullPage: true })
})