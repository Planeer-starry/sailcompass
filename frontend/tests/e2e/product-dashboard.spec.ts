import { expect, test, type Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

const reports = [
  { status: 'done', day: 0 }, { status: 'done', day: 2 }, { status: 'done', day: 4 },
  { status: 'done', day: 11 }, { status: 'running', day: 16 }, { status: 'failed', day: 40 },
].map(({ status, day }, index) => ({
  id: `qa-${index}`, status, created: Math.floor(Date.now() / 1000) - day * 86400,
  info: { product: `样例报告 ${index + 1}`, category: '家居', market: '美国', platform: 'Amazon' },
}))

async function openDashboard(page: Page): Promise<void> {
  await page.route(url => url.pathname === '/api/v1/tasks', route => route.fulfill({ json: { tasks: reports } }))
  await page.goto('/#/products')
  await expect(page.getByRole('heading', { name: '产品分析', exact: true })).toBeVisible()
}

test('报告趋势按真实日期切换，完成率和状态筛选取自报告', async ({ page }) => {
  await openDashboard(page)
  const trend = page.getByRole('region', { name: '报告创建趋势' })
  await expect(page.getByText('67%', { exact: true })).toBeVisible()
  await expect(trend.locator('.columns button')).toHaveCount(7)
  await expect(trend.locator('.columns button > span')).toHaveCount(3)
  await trend.getByRole('button', { name: '近 30 天' }).click()
  await expect(trend.locator('.columns button > span')).toHaveCount(5)
  await trend.getByRole('button', { name: '近 90 天' }).click()
  await expect(trend.locator('.columns button > span')).toHaveCount(6)
  await trend.locator('.columns button[data-today="true"]').hover()
  await expect(trend.locator('.chart-tip')).toContainText('1 份报告')
  await page.getByRole('button', { name: '生成失败', exact: true }).click()
  const list = page.getByRole('region', { name: '近期产品报告' })
  await expect(list.locator('.task-row')).toHaveCount(1)
  await expect(list.getByRole('link', { name: /样例报告 6/ })).toHaveAttribute('href', '#/report/qa-5/product')
  await page.keyboard.press('Control+k')
  await expect(page.getByRole('searchbox')).toBeFocused()
})

test('辅助菜单集中提供翻译、建议和快捷键', async ({ page }) => {
  await openDashboard(page)
  const dock = page.getByRole('button', { name: '快捷入口', exact: true })
  const menu = page.getByRole('navigation', { name: '小罗盘快捷入口' })
  await dock.focus()
  await dock.press('Enter')
  await expect(menu.getByRole('link', { name: '多语翻译' })).toHaveAttribute('href', '#/translate')
  await menu.getByRole('button', { name: '提建议' }).click()
  await expect(page.getByRole('dialog', { name: '给出海罗盘提建议' })).toBeVisible()
  await page.getByRole('button', { name: '关闭建议弹窗' }).click()
  await dock.press('Enter')
  await menu.getByRole('button', { name: '键盘快捷键' }).click()
  await expect(page.getByRole('dialog', { name: '键盘快捷键' })).toBeVisible()
})

test('产品分析上传校验、读取进度和工作台回填', async ({ page }) => {
  let release!: () => void
  const ready = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/v1/files/extract', async route => {
    await ready
    await route.fulfill({ json: {
      text: '商品资料', truncated: false,
      tables: [{ name: '商品表格', rows: [['产品名称', '产品参数'], ['示例保温杯', '500 mL']] }],
    } })
  })
  await openDashboard(page)
  const fileInput = page.getByRole('main').locator('.file-intake input[type=file]')
  await fileInput.setInputFiles({ name: 'invalid.zip', mimeType: 'application/zip', buffer: Buffer.from('invalid') })
  await expect(page.getByText('文件格式不受支持，请查看上方可用格式。')).toBeVisible()
  await fileInput.setInputFiles({ name: '产品资料.csv', mimeType: 'text/csv', buffer: Buffer.from('产品名称,产品参数') })
  try {
    await expect(page.getByRole('progressbar', { name: '正在上传并读取附件' })).toBeVisible()
  } finally {
    release()
  }
  await expect(page.locator('#pf-product')).toHaveValue('示例保温杯')
  await expect(page.getByText('产品资料已导入，可在工作台核对。')).toBeVisible()
})

for (const width of [1920, 1440, 1280, 768, 375]) {
  test(`产品分析在 ${width}px 无横向溢出`, async ({ page }) => {
    await page.setViewportSize({ width, height: 950 })
    await openDashboard(page)
    await expect(page.getByRole('button', { name: '上传文件' })).toBeVisible()
    await page.getByRole('button', { name: '近 90 天' }).click()
    await expect(page.getByRole('region', { name: '近期产品报告' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    if (width === 1440 || width === 375) {
      const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
      expect(result.violations.filter(issue => ['serious', 'critical'].includes(issue.impact ?? '')).map(issue => issue.id)).toEqual([])
    }
    if (width === 375) {
      await expect(page.getByRole('button', { name: '打开小罗盘' })).toBeHidden()
      await page.getByRole('navigation', { name: '底部导航' }).getByRole('link', { name: '小罗盘' }).click()
      await expect(page.getByRole('dialog', { name: '小罗盘', exact: true })).toBeVisible()
    }
  })
}
