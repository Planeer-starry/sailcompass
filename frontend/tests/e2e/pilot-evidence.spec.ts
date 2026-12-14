import { expect, test, type Page } from '@playwright/test'
import { readFile } from 'node:fs/promises'

// 国赛现场可以从交付目录双击使用。全程为本地测试值，不能作为企业试点记录对外展示。
const tool = new URL('../../public/assets/pilot-evidence.html', import.meta.url).href

test.beforeEach(async ({ page }) => {
  test.setTimeout(60_000)
  await page.goto(tool)
  await expect(page.getByRole('heading', { name: '上架交付实测' })).toBeVisible()
})

async function begin(page: Page) {
  await page.getByLabel(/已获得参与者同意/).check()
  await page.locator('#code').selectOption('P01')
  await page.locator('#channel').selectOption('Amazon 美国站')
  await page.locator('#order').selectOption('原流程先做')
  await page.getByLabel('原流程交付状态').selectOption('已交付')
  await page.getByLabel('出海罗盘交付状态').selectOption('已交付')
  await page.getByLabel('原流程操作耗时（分钟）').fill('10')
  await page.getByLabel('出海罗盘操作耗时（分钟）').fill('7.5')
  await page.getByLabel('原流程重填字段数').fill('5')
  await page.getByLabel('出海罗盘重填字段数').fill('0')
  await page.getByLabel('共同抽查事实数').fill('3')
  await page.getByLabel('原流程可回查事实数').fill('1')
  await page.getByLabel('出海罗盘可回查事实数').fill('3')
  await page.getByRole('radio', { name: '愿意', exact: true }).check()
  await page.getByLabel('影响判断的主要因素').selectOption('减少重填')
}

async function readExport(page: Page) {
  const pending = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出 CSV' }).click()
  const download = await pending
  expect(download.suggestedFilename()).toMatch(/^SailCompass-实测-P01-\d{4}-\d{2}-\d{2}\.csv$/)
  const data = await readFile(await download.path(), 'utf8')
  expect(data.charCodeAt(0)).toBe(0xfeff)
  expect(data).not.toContain('保温杯')
  // 表格只使用固定分类值和数字，没有包含英文逗号或换行的开放文本字段。
  const lines = data.slice(1).trimEnd().split('\r\n')
  expect(lines).toHaveLength(2)
  const [headers, values] = lines.map(row => row.split(',').map(cell => cell.replace(/^"|"$/g, '')))
  expect(headers).toHaveLength(values.length)
  return Object.fromEntries(headers.map((key, index) => [key, values[index]]))
}

test('默认不记录；示例只读隔离，离线使用，无整页横向滚动', async ({ page }) => {
  const requests: string[] = []
  const errors: string[] = []
  page.on('request', request => { if (/^https?:/i.test(request.url())) requests.push(request.url()) })
  page.on('pageerror', error => errors.push(error.message))
  await page.context().setOffline(true)
  await page.reload()
  await expect(page.locator('#code')).toBeDisabled()
  await expect(page.locator('#export')).toBeDisabled()
  await expect(page.locator('.scope')).toContainText('计划试点 10 家，尚未确认')
  await page.setViewportSize({ width: 360, height: 780 })
  await page.getByRole('button', { name: '查看填写示例' }).click()
  await expect(page.getByRole('dialog')).toContainText('虚构数据')
  await expect(page.getByRole('dialog')).toContainText('不代表已完成试点')
  await expect(page.getByRole('dialog').getByRole('button')).toHaveCount(1)
  await page.getByRole('button', { name: '返回实测表' }).click()
  await expect(page.locator('#beforeTime')).toHaveValue('')
  await expect(page.locator('#consent')).not.toBeChecked()
  await expect(page.locator('#deltaTime')).toHaveText('待记录')
  for (const width of [320, 390, 1280]) {
    await page.setViewportSize({ width, height: 800 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  }
  expect(requests).toEqual([])
  expect(errors).toEqual([])
})

test('同任务配对可导出 CSV 并打印，修改后撤销确认，清空不保留记录', async ({ page }) => {
  await begin(page)
  await expect(page.locator('#deltaTime')).toContainText('少用 2.5 分钟（25%）')
  await expect(page.locator('#deltaFields')).toHaveText('少重填 5 个')
  await expect(page.locator('#deltaTrace')).toHaveText('多回查 2 项')
  await expect(page.locator('#print')).toBeDisabled()
  await page.getByLabel(/已核对：同一人/).check()
  expect(await readExport(page)).toMatchObject({
    '比较口径': '配对完成', '节省分钟（原减新）': '2.5', '节省比例（%）': '25',
    '少重填字段数（原减新）': '5', '可回查率增加（百分点）': '66.7', '下一款复用意愿': '愿意',
  })
  await page.emulateMedia({ media: 'print' })
  await expect(page.locator('.paper')).toBeVisible()
  await expect(page.locator('.paper')).toContainText('P01')
  await expect(page.locator('.paper')).not.toContainText('保温杯')
  await page.emulateMedia({ media: 'screen' })
  await page.getByRole('button', { name: '查看填写示例' }).click()
  await page.emulateMedia({ media: 'print' })
  await expect(page.locator('.paper')).toBeHidden()
  await expect(page.locator('.print-lock')).toBeVisible()
  await page.emulateMedia({ media: 'screen' })
  await page.keyboard.press('Escape')
  await expect(page.locator('#afterTime')).toHaveValue('7.5')
  await page.locator('#afterTime').fill('12')
  await expect(page.locator('#deltaTime')).toContainText('多用 2 分钟（20%）')
  await expect(page.locator('#export')).toBeDisabled()
  await page.locator('#confirm').check()
  expect(await readExport(page)).toMatchObject({ '节省分钟（原减新）': '-2', '节省比例（%）': '-20' })
  await page.getByRole('button', { name: '清空本次' }).click()
  await page.getByRole('button', { name: '保留记录' }).click()
  await expect(page.locator('#afterTime')).toHaveValue('12')
  await page.getByRole('button', { name: '清空本次' }).click()
  await page.getByRole('button', { name: '确认清空' }).click()
  await expect(page.locator('#afterTime')).toHaveValue('')
  await expect(page.locator('#confirm')).toBeDisabled()
  await expect(page.locator('#printRows')).toBeEmpty()
})

test('未完成或未询问不充当成功、零或节省，未配对行保留阻塞原因', async ({ page }) => {
  await begin(page)
  await page.locator('#afterState').selectOption('未完成')
  await expect(page.locator('#confirm')).toBeDisabled()
  await page.getByLabel('出海罗盘未完成原因').selectOption('风险待核验')
  await page.locator('#afterTrace').fill('')
  await page.getByRole('radio', { name: '未询问' }).check()
  await expect(page.locator('#afterTraceValue')).toHaveText('未测量')
  await expect(page.locator('#deltaTime')).toHaveText('未配对，不比较')
  await page.locator('#confirm').check()
  expect(await readExport(page)).toMatchObject({
    '出海罗盘未完成原因': '风险待核验', '节省分钟（原减新）': '', '少重填字段数（原减新）': '',
    '出海罗盘重填字段数': '0', '出海罗盘可回查项数': '', '可回查率增加（百分点）': '',
    '下一款复用意愿': '未询问', '主要因素': '未询问',
  })
  await page.locator('#afterState').selectOption('已交付')
  await expect(page.locator('#confirm')).toBeDisabled()
  await page.locator('#consent').uncheck()
  await expect(page.locator('#code')).toHaveValue('')
  await expect(page.locator('#beforeTime')).toHaveValue('')
})

test('拒绝超范围、公式样式与无效观测，刷新不恢复任何实测值', async ({ page }) => {
  const storageBefore = await page.evaluate(() => [localStorage.length, sessionStorage.length])
  await begin(page)
  const time = page.locator('#beforeTime')
  for (const invalid of ['0', '-5', '1e3', '1.01', '=1+1', '1441']) {
    await time.fill(invalid)
    await expect(time).toHaveAttribute('aria-invalid', 'true')
    await expect(page.locator('#confirm')).toBeDisabled()
  }
  await time.fill('9')
  await page.locator('#afterTrace').fill('4')
  await expect(page.locator('#comparisonError')).toContainText('不得超过共同抽查事实数')
  await page.locator('#afterTrace').fill('2')
  await page.locator('#day').fill('2999-09-09')
  await expect(page.locator('#confirm')).toBeDisabled()
  await page.locator('#day').fill('2026-01-01')
  await expect(page.locator('#confirm')).toBeEnabled()
  await page.reload()
  await expect(page.locator('#code')).toHaveValue('')
  await expect(page.locator('#afterTrace')).toHaveValue('')
  await expect(page.locator('#confirm')).toBeDisabled()
  expect(await page.evaluate(() => [localStorage.length, sessionStorage.length])).toEqual(storageBefore)
})
