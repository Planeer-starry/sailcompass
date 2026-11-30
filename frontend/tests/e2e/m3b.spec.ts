import { test, expect } from '@playwright/test'

// 全栈 E2E（demo 后端服务 dist）：填写→生成→四段→合规门槛→逐条归零→导出。
// 后端以 REPOSITORY_BACKEND=memory 启动、服务 frontend/dist，baseURL=http://127.0.0.1:8010。

const RISKY_SELECT =
  'tr.row-red select[data-row-key]:visible, tr.row-yellow select[data-row-key]:visible, ' +
  '.compliance-card.level-red select[data-row-key]:visible, .compliance-card.level-yellow select[data-row-key]:visible'

test('1280 主场景：填写→生成→合规归零→导出 md/docx/pdf', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.goto('/#/report')

  // 等枚举加载
  await page.waitForFunction(
    () => {
      const sel = document.querySelector('#pf-category') as HTMLSelectElement | null
      return !!sel && sel.options.length > 1
    },
    { timeout: 20000 },
  )

  await page.locator('#pf-product').fill('316 不锈钢保温杯')
  await page.locator('#pf-selling-points').fill('保温 12 小时、防漏、适合通勤')
  await page.locator('#pf-params').fill('容量 500ml、高 22cm')
  await page.locator('#pf-category').selectOption({ index: 1 })
  await page.locator('#pf-platform').selectOption({ index: 1 })
  await page.locator('#pf-market').selectOption({ index: 1 })
  await page.locator('.lang-option input').first().check()

  await page.getByRole('button', { name: '生成出海报告' }).click()
  await page.waitForURL(/#\/report\/[0-9a-f]{16,}/, { timeout: 30000 })

  // 生成完成、合规区出现
  await page.locator('.pending-bar').waitFor({ timeout: 30000 })
  const pendingText = await page.locator('.pending-bar .pending-text').innerText()
  expect(pendingText).toMatch(/还有\s*\d+\s*项红黄风险待处理/)
  const firstN = Number((pendingText.match(/(\d+)/) || [])[1])
  expect(firstN).toBeGreaterThan(0)

  await page.screenshot({ path: '../docs/screenshots/M3/1280-report.png', fullPage: true })

  // 未归零：导出按钮禁用 + 同屏原因
  await page.getByRole('button', { name: '导出报告' }).click()
  await expect(page.locator('.dialog .btn-primary')).toBeDisabled()
  await expect(page.locator('.gate-reason')).toContainText('红黄风险待处理')
  await page.locator('.dialog-close').click()

  // 逐条把红黄待处理改为「已整改」→ pending 递减归零
  const risky = page.locator(RISKY_SELECT)
  const count = await risky.count()
  expect(count).toBeGreaterThan(0)
  for (let i = 0; i < count; i += 1) {
    await risky.nth(i).selectOption('已整改')
    await page.waitForTimeout(150)
  }
  await expect(page.locator('.pending-bar')).toHaveCount(0, { timeout: 15000 })
  await page.screenshot({ path: '../docs/screenshots/M3/1280-report-compliance-cleared.png', fullPage: true })

  // 归零后导出三种格式各一次
  for (const [fmt, ext] of [['md', '.md'], ['docx', '.docx'], ['pdf', '.pdf']] as const) {
    await page.getByRole('button', { name: '导出报告' }).click()
    await page.locator(`input[name="export-format"][value="${fmt}"]`).check()
    const downloadPromise = page.waitForEvent('download', { timeout: 20000 })
    await page.locator('.dialog .btn-primary').click()
    const download = await downloadPromise
    expect(download.suggestedFilename().toLowerCase()).toContain(ext)
    await page.waitForTimeout(200)
  }
  await page.screenshot({ path: '../docs/screenshots/M3/1280-export-done.png', fullPage: true })
})

test('375 窄屏：合规卡片、无横向滚动', async ({ page, request }) => {
  // 直接经 API 造一个演示任务并轮询完成（复用真实后端），验证窄屏渲染
  const created = await request.post('/api/v1/tasks', { data: { product: '蓝牙耳机', market: '德国' } })
  expect(created.ok()).toBeTruthy()
  const taskId = (await created.json()).task.id as string

  let status = 'running'
  for (let i = 0; i < 120; i += 1) {
    const snapshot = await request.get(`/api/v1/tasks/${taskId}`)
    status = (await snapshot.json()).task.status as string
    if (status === 'done' || status === 'failed') break
    await page.waitForTimeout(300)
  }
  expect(status).toBe('done')

  await page.setViewportSize({ width: 375, height: 800 })
  await page.goto(`/#/report/${taskId}`)
  await page.locator('.compliance').waitFor({ timeout: 20000 })

  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(0)

  await expect(page.locator('.cards .compliance-card').first()).toBeVisible()
  await page.screenshot({ path: '../docs/screenshots/M3/375-report.png', fullPage: true })
})