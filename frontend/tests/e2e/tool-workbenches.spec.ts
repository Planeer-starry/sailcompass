import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

const imageBytes = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aFcUAAAAASUVORK5CYII=', 'base64')
const reference = { name: 'reference.png', mimeType: 'image/png', buffer: imageBytes }

test.beforeEach(async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.route('**/api/v1/auth/session', (route) => route.fulfill({ json: {
    user: { id: 'test-user', username: 'test-user', role: 'user' },
    ai: { text: false, image: false, vision: false },
  } }))
})

async function fitsMobile(page: Page) {
  await page.setViewportSize({ width: 375, height: 850 })
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
}

test('生图使用参考图生成，并可预览、收藏、下载和删除服务端确认的图片', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 })
  const asset = { id: 21, kind: 'main', scene: 'outdoor', url: '/api/v1/images/21/content.png', created_at: 1765702400, demo: false }
  let gallery: typeof asset[] = []
  await page.route('**/api/v1/images?limit=60', (route) => route.fulfill({ json: { images: gallery } }))
  await page.route('**/api/v1/images/21/content.png', (route) => route.fulfill({ body: imageBytes, contentType: 'image/png' }))
  await page.route('**/api/v1/images/generate', (route) => {
    expect(route.request().postDataJSON()).toMatchObject({ product: '通勤保温杯', count: 1, image_kind: 'main', scene: 'outdoor' })
    expect(route.request().postDataJSON().reference_image).toMatch(/^data:image\/png;base64,/)
    gallery = [asset]
    return route.fulfill({ json: { images: [{ id: asset.id, url: asset.url }], demo: false } })
  })
  await page.route('**/api/v1/images/batch-delete', (route) => {
    expect(route.request().postDataJSON()).toEqual({ ids: [21] })
    gallery = []
    return route.fulfill({ json: { deleted_ids: [21] } })
  })
  await page.goto('/#/image')
  await expect(page.getByText('开始创作你的商品视觉内容')).toBeVisible()
  if (process.env.TOOL_WORKBENCH_SHOTS) await page.screenshot({ path: process.env.TOOL_WORKBENCH_SHOTS + '/图片-桌面.png' })
  await page.locator('#im-product').fill('通勤保温杯')
  await page.locator('.image-studio input[type=file]').setInputFiles(reference)
  await expect(page.getByRole('button', { name: '查看参考图大图' })).toBeVisible()
  await page.getByRole('button', { name: '开始生成' }).click()
  const card = page.locator('.gallery-item')
  await expect(card).toHaveCount(1)
  await expect(page.locator('.result-group img')).toHaveCount(0)
  await expect(card.getByText('通勤保温杯')).toBeVisible()
  await card.getByRole('button', { name: /预览图集图片/ }).click()
  await page.getByRole('button', { name: '放大预览' }).click()
  await expect(page.getByRole('button', { name: '适应窗口' })).toBeVisible()
  await page.keyboard.press('Escape')
  await card.getByRole('button', { name: '收藏', exact: true }).click()
  await page.getByRole('button', { name: '已收藏', exact: true }).click()
  await expect(card).toHaveCount(1)
  const download = page.waitForEvent('download')
  await card.getByRole('button', { name: '下载' }).click()
  expect((await download).suggestedFilename()).toBe('image-21.png')
  await card.getByRole('checkbox').check()
  const savedDownload = page.waitForEvent('download')
  await page.getByRole('button', { name: /保存（1）/ }).click()
  expect((await savedDownload).suggestedFilename()).toBe('image-21.png')
  await card.getByRole('button', { name: '删除图片 21' }).click()
  await page.getByRole('button', { name: '确认删除' }).click()
  await expect(page.getByText('已删除 1 张图片')).toBeVisible()
  await expect(card).toHaveCount(0)
  await fitsMobile(page)
})

test('品牌方案使用报告资料和补充背景，支持周期预览、本机保存及两种文档格式导出', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 })
  const source = { id: 'source-1', status: 'done', info: {
    product: '通勤保温杯', market: '英国', platform: 'Amazon', selling_points: '可拆洗杯盖', params: '500 mL',
  } }
  const draft = '## 品牌定位\n\n主打日常通勤。\n\n## 渠道内容栏目\n\n通勤清洁示范。\n\n## 按周期行动清单\n\n- 第 1 周：发布清洁演示。\n- 第 2 周：回顾点击数据。\n'
  await page.route('**/api/v1/tasks/source-1', (route) => route.fulfill({ json: { task: source } }))
  await page.route('**/api/v1/agents/brand-operations/plan', (route) => {
    expect(route.request().postDataJSON().brief).toMatchObject({ product: '通勤保温杯', market: '英国', channel: 'Amazon' })
    expect(route.request().postDataJSON().brief.notes).toContain('品牌调性：简洁')
    return route.fulfill({ json: { plan_markdown: draft, demo: false } })
  })
  await page.route('**/api/v1/agents/brand-operations/export', (route) => {
    const body = route.request().postDataJSON()
    expect(body.plan_markdown).toContain('手动补充')
    expect(['pdf', 'docx']).toContain(body.format)
    return route.fulfill({ body: 'document bytes', contentType: 'application/octet-stream' })
  })
  await page.goto('/#/brand-operations?report=source-1')
  await expect(page.getByText('从定位到执行的运营方案')).toBeVisible()
  if (process.env.TOOL_WORKBENCH_SHOTS) await page.screenshot({ path: process.env.TOOL_WORKBENCH_SHOTS + '/品牌-桌面.png' })
  await page.getByRole('button', { name: '带入来源报告' }).click()
  await expect(page.locator('#brand-product')).toHaveValue('通勤保温杯')
  await page.getByText('补充品牌背景（选填）').click()
  await page.getByLabel('品牌调性').fill('简洁')
  await page.getByRole('button', { name: '生成运营方案' }).click()
  await page.getByRole('button', { name: '内容日历', exact: true }).click()
  await expect(page.locator('.plan-schedule li')).toHaveCount(2)
  await page.getByRole('button', { name: '编辑内容' }).click()
  await page.getByLabel('编辑 Markdown').fill(draft + '\n手动补充。')
  await page.getByRole('button', { name: '应用修改' }).click()
  await page.getByRole('button', { name: '保存到此浏览器' }).click()
  await page.reload()
  await page.getByRole('button', { name: '打开本机方案' }).click()
  await expect(page.getByText('手动补充。')).toBeVisible()
  for (const [label, extension] of [['PDF (.pdf)', 'pdf'], ['Word (.docx)', 'docx']]) {
    await page.getByRole('combobox', { name: '导出格式' }).click()
    await page.getByRole('option', { name: label }).click()
    const download = page.waitForEvent('download')
    await page.getByRole('button', { name: '导出方案' }).click()
    expect((await download).suggestedFilename()).toMatch(new RegExp('\\.' + extension + '$'))
  }
  await fitsMobile(page)
})

test('证书识别后核对官方来源，人工逐项结果通过既有复核接口保存', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 1000 })
  const reviews: unknown[] = []
  await page.route('**/api/v1/certificates/history', route => route.fulfill({ json: { reviews, lookups: [] } }))
  await page.route('**/api/v1/certificates/recognize', (route) => route.fulfill({
    json: { fields: { scheme: 'fcc', number: 'SC-120', holder: '样例公司' }, uncertain: ['holder'], warnings: [], demo: false },
  }))
  await page.route('**/api/v1/certificates/verify', (route) => {
    expect(route.request().postDataJSON().certificate.number).toBe('SC-120')
    return route.fulfill({ json: {
      id: 'lookup-1', match: 'not_found', validity: 'unknown', checked_at: '2026-12-14T01:00:00Z',
      summary: '当前来源未查到公开记录。', record: null, sources: [{ title: 'FCC 查询', url: 'https://www.fcc.gov/oet/ea/fccid' }], demo: false,
    } })
  })
  let rejectReview = true
  await page.route('**/api/v1/certificates/reviews', (route) => {
    const payload = route.request().postDataJSON()
    expect(payload).toMatchObject({ lookup_id: 'lookup-1', checked_fields: ['number'], outcome: 'inconsistent' })
    expect(payload.note).toContain('商品型号：存在差异')
    if (rejectReview) {
      return route.fulfill({ status: 503, json: { error: { code: 'TEMP_UNAVAILABLE', message: '暂时不可用' } } })
    }
    reviews.push({ ...payload, id: 'review-1', context_task_id: '', created_at: '2026-12-14T01:02:00Z' })
    return route.fulfill({ json: { id: 'review-1', created_at: '2026-12-14T01:02:00Z' } })
  })
  await page.goto('/#/certificates')
  await expect(page.getByRole('heading', { name: '原件与 OCR 识别' })).toBeVisible()
  if (process.env.TOOL_WORKBENCH_SHOTS) await page.screenshot({ path: process.env.TOOL_WORKBENCH_SHOTS + '/证书-桌面.png' })
  await page.locator('.certificate-page input[type=file]:not([capture])').setInputFiles(reference)
  await expect(page.getByText('需要核对', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '带入空白字段' }).click()
  await expect(page.locator('#certificate-number')).toHaveValue('SC-120')
  await page.getByRole('button', { name: '联网查询' }).click()
  await expect(page.getByRole('heading', { name: '官方记录与时效' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'FCC 查询', exact: true })).toBeVisible()
  await expect(page.getByText('已获取官方记录')).toHaveCount(0)
  await page.getByRole('button', { name: /进入人工复核/ }).click()
  await page.getByRole('combobox', { name: '证书编号', exact: true }).click()
  await page.getByRole('option', { name: '已核对' }).click()
  await page.getByRole('combobox', { name: '商品型号', exact: true }).click()
  await page.getByRole('listbox', { name: '商品型号' }).getByRole('option', { name: '存在差异' }).click()
  await page.getByRole('combobox', { name: '人工结论' }).click()
  await page.getByRole('listbox', { name: '人工结论' }).getByRole('option', { name: '存在差异' }).click()
  await page.getByLabel(/复核说明/).fill('对照材料中的型号与当前商品不同。')
  await page.getByRole('button', { name: '记录复核' }).click()
  await expect(page.getByText('记录已整理，可复制留存。本次未保存到服务器。')).toBeVisible()
  await expect(page.getByText('人工复核已保存。')).toHaveCount(0)
  rejectReview = false
  await page.getByRole('button', { name: '记录复核' }).click()
  await expect(page.getByText('人工复核已保存。')).toBeVisible()
  await expect(page.getByRole('region', { name: '证书档案', exact: true })).toContainText('SC-120 · 发现不一致')
  await expect(page.getByText('存在差异 · 已保存', { exact: true }).last()).toHaveAttribute('data-tone', 'danger')
  await expect(page.getByRole('heading', { name: '证书核验摘要' })).toBeVisible()
  await fitsMobile(page)
  if (process.env.TOOL_WORKBENCH_SHOTS) {
    await page.evaluate(() => window.scrollTo(0, 0))
    await page.screenshot({ path: process.env.TOOL_WORKBENCH_SHOTS + '/证书-手机.png', fullPage: true })
  }
})

