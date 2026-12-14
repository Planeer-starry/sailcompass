import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'

const reportSections = ['product', 'insight', 'listing', 'compliance']
const demoProduct = '316 不锈钢保温杯'

test('国赛本地样例：从工作台生成，查看四段，处理风险后可导出，重开恢复拦截', async ({ page }) => {
  test.setTimeout(65_000)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.setViewportSize({ width: 1280, height: 800 })
  const pageErrors: string[] = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  await page.goto('/#/report')
  await page.getByRole('button', { name: '填入示例' }).click()
  const taskCreated = page.waitForResponse(
    (r) => new URL(r.url()).pathname === '/api/v1/tasks' && r.request().method() === 'POST',
  )
  await page.getByRole('button', { name: /生成.*报告/ }).first().click()
  const create = await taskCreated
  expect(create.ok()).toBeTruthy()
  const created = (await create.json()).task
  const apiPath = '/api/v1/tasks/' + created.id
  await expect(page).toHaveURL(new RegExp('/report/' + created.id + '(?:[/?]|$)'))

  async function readTask() {
    const response = await page.request.get(apiPath)
    expect(response.ok()).toBeTruthy()
    return (await response.json()).task
  }

  await expect.poll(async () => (await readTask()).status, { timeout: 30_000 }).toBe('done')
  const task = await readTask()
  expect(task.info.product).toContain(demoProduct)
  expect(task.workflow_version).toBe(2)
  for (const section of reportSections) expect(task.sections[section]).toBeTruthy()

  await expect(page.locator('main')).toContainText(demoProduct)
  expect(pageErrors).toEqual([])
  const pending = task.compliance_rows.filter(
    (row: { risk_level: string; action_status: string }) =>
      (row.risk_level === '红' || row.risk_level === '黄') && row.action_status === '待处理',
  )
  expect(pending.length).toBeGreaterThan(0)

  async function requestExport() {
    return page.request.post(apiPath + '/export', { data: { format: 'md' } })
  }

  const blocked = await requestExport()
  expect(blocked.status()).toBe(422)
  expect((await blocked.json()).error.code).toBe('COMPLIANCE_PENDING')

  for (const row of pending) {
    const handled = await page.request.patch(apiPath + '/compliance/' + encodeURIComponent(row.row_key), {
      data: { status: '已确认' },
    })
    expect(handled.ok()).toBeTruthy()
  }

  await page.reload()
  const report = await readTask()
  expect(report.compliance_review.state).toBe('current')
  await expect(page.locator('main')).toContainText(demoProduct)
  const success = await requestExport()
  expect(success.ok()).toBeTruthy()
  expect(success.headers()['content-disposition']).toMatch(/attachment/)
  expect(await success.text()).toContain(demoProduct)

  await page.getByRole('button', { name: '导出报告' }).first().click()
  await page.locator('input[name="export-format"][value="md"]').check()
  const download = page.waitForEvent('download')
  await page.getByRole('dialog').getByRole('button', { name: /导出/ }).last().click()
  const file = await (await download).path()
  const downloaded = await readFile(file, 'utf8')
  expect(downloaded).toContain(demoProduct)
  expect(downloaded).toContain('## 产品分析')

  const reopened = await page.request.patch(
    apiPath + '/compliance/' + encodeURIComponent(pending[0].row_key), { data: { status: '待处理' } },
  )
  expect(reopened.ok()).toBeTruthy()
  const blockedAgain = await requestExport()
  expect(blockedAgain.status()).toBe(422)
  expect((await blockedAgain.json()).error.code).toBe('COMPLIANCE_PENDING')
  await page.setViewportSize({ width: 390, height: 850 })
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  expect(pageErrors).toEqual([])
})
