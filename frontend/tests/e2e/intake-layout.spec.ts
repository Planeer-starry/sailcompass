import { expect, test } from '@playwright/test'

const photo = {
  name: 'reference.png',
  mimeType: 'image/png',
  buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aFcUAAAAASUVORK5CYII=', 'base64'),
}

test('窄屏翻译从同一导入区拖入文档和照片，照片核对后追加', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 })
  await page.route('**/api/v1/files/extract', route => route.fulfill({
    json: { text: '说明书第一页', tables: [], truncated: false },
  }))
  await page.route('**/api/v1/translate/ocr', route => route.fulfill({
    json: { text: '照片识别结果', warnings: [], demo: false },
  }))
  await page.goto('/#/translate')
  const zone = page.getByRole('main').locator('.file-intake')
  await expect(zone).toHaveCount(1)
  await expect(zone.getByRole('button', { name: '拍摄文档' })).toBeVisible()
  const dataTransfer = await page.evaluateHandle(() => {
    const transfer = new DataTransfer()
    transfer.items.add(new File(['说明书第一页'], '说明书.txt', { type: 'text/plain' }))
    return transfer
  })
  await zone.dispatchEvent('drop', { dataTransfer })
  const original = page.getByLabel('原文', { exact: true })
  await expect(original).toHaveValue('说明书第一页')

  await zone.locator('input[type=file]:not([capture])').setInputFiles(photo)
  await page.getByRole('button', { name: '识别原文', exact: true }).click()
  await page.getByLabel('核对并编辑识别原文').fill('核对后的第二页')
  await page.getByRole('button', { name: '追加到原文' }).click()
  await expect(original).toHaveValue('说明书第一页\n\n核对后的第二页')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
})

test('证书核验把 PDF 预览状态和拍摄入口放在同一导入区', async ({ page }) => {
  await page.route('**/api/v1/certificates/recognize', route => route.fulfill({
    json: { fields: { number: 'SC-120' }, uncertain: [], warnings: [], demo: false },
  }))
  await page.goto('/#/certificates')
  const zone = page.getByRole('region', { name: '识别证书' }).locator('.file-intake')
  await expect(zone).toHaveCount(1)
  await expect(zone.getByRole('button', { name: '拍摄证书' })).toBeVisible()
  await zone.locator('input[type=file]:not([capture])').setInputFiles({
    name: 'certificate.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.7'),
  })
  await expect(zone.getByText('certificate.pdf')).toBeVisible()
  await page.getByRole('button', { name: '带入空白字段' }).click()
  await expect(page.locator('#certificate-number')).toHaveValue('SC-120')
})

test('生图参考图在上传区内预览和移除', async ({ page }) => {
  await page.goto('/#/image')
  const zone = page.getByRole('main').locator('.file-intake')
  await expect(zone).toHaveCount(1)
  await expect(zone.getByRole('button', { name: '查看参考图大图' })).toHaveCount(0)
  await zone.locator('input[type=file]').setInputFiles(photo)
  await zone.getByRole('button', { name: '查看参考图大图' }).click()
  await expect(page.getByRole('dialog', { name: photo.name })).toBeVisible()
  await page.keyboard.press('Escape')
  await zone.getByRole('button', { name: '移除参考图' }).click()
  await expect(zone.getByText(photo.name)).toHaveCount(0)
})

test('拍照填表模式单区仍可导入原表格', async ({ page }) => {
  await page.route('**/api/v1/files/extract', route => route.fulfill({ json: {
    text: '商品资料', truncated: false,
    tables: [{ name: '商品表格', rows: [['产品名称', '产品参数'], ['示例保温杯', '500 mL']] }],
  } }))
  await page.goto('/#/report?mode=photo')
  const zone = page.getByRole('main').locator('.file-intake')
  await expect(zone).toHaveCount(1)
  await expect(zone.getByRole('button', { name: '拍摄商品表格' })).toBeEnabled()
  await zone.locator('input[type=file]:not([capture])').setInputFiles({
    name: '商品表格.csv', mimeType: 'text/csv', buffer: Buffer.from('产品名称,产品参数\n示例保温杯,500 mL'),
  })
  await expect(page.locator('#pf-product')).toHaveValue('示例保温杯')
  await expect(page.locator('#pf-params')).toHaveValue('500 mL')
})
