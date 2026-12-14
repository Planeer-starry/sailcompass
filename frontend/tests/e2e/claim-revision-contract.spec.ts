import { expect, test } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

test('同一 SC-500 任务的证据卡和影响预览绑定当前版，不自动放行', async ({ page, request }) => {
  test.setTimeout(90000)
  const created = await request.post('/api/v1/tasks', {
    headers: { 'X-Force-Mode': 'demo' },
    data: {
      product: 'SC-500 保温杯', category: '家居生活', platform: 'Amazon', market: '美国',
      params: '容量 500 mL，材质 316 不锈钢', selling_points: '双层隔热', languages: ['English'],
    },
  })
  expect(created.ok()).toBeTruthy()
  const root = '/api/v1/tasks/' + (await created.json()).task.id
  const task = async () => (await (await request.get(root)).json()).task
  await expect.poll(async () => (await task()).status, { timeout: 25000 }).toBe('done')
  const initial = '容量 500 mL\n材质 316 不锈钢\n\n双层隔热。'
  const listing = root + '/sections/listing'
  expect((await request.patch(listing, { data: { content: initial } })).ok()).toBeTruthy()
  expect((await request.post(root + '/compliance/recheck')).ok()).toBeTruthy()
  const versionBefore = (await (await request.get(listing + '/revisions')).json()).current_version
  const claimsBefore = await request.get(root + '/listing-claims')
  expect(claimsBefore.ok()).toBeTruthy()
  const before = await claimsBefore.json()
  expect(before.listing_version).toBe(versionBefore)
  expect(JSON.stringify(before.claims)).toContain('500 mL')
  expect(JSON.stringify(before.claims)).toContain('316')

  expect(claimsBefore.headers()['cache-control']).toContain('no-store')
  const pdf = readFileSync(resolve('tests/e2e/fixtures/sc500-synthetic-spec.pdf'))
  const fileHeaders = { 'If-Match': '"' + before.content_sha256 + '"', 'Content-Type': 'application/octet-stream' }
  const locate = root + '/listing-claims/locate?format=pdf&listing_version=' + before.listing_version
  const matched = await request.post(locate, { data: pdf, headers: fileHeaders })
  expect(matched.ok()).toBeTruthy()
  const locations = (await matched.json()).matches
  expect(locations).toEqual(expect.arrayContaining([
    expect.objectContaining({ kind: 'capacity', location: expect.stringContaining('2') }),
    expect.objectContaining({ kind: 'steel', location: expect.stringContaining('2') }),
  ]))
  expect(JSON.stringify(locations)).not.toContain('Packing carton volume')
  const claimsAfterLocate = (await (await request.get(root + '/listing-claims')).json()).claims
  expect(claimsAfterLocate).toEqual(before.claims)

  await page.setViewportSize({ width: 1390, height: 960 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/#/report/' + root.split('/').at(-1) + '/listing')
  const card = page.getByRole('region', { name: '上架主张证据' })
  await expect(card.getByRole('button', { name: /500 mL/ })).toBeVisible({ timeout: 25000 })
  await card.getByRole('button', { name: /500 mL/ }).click()
  await card.getByLabel('选择对照原件').setInputFiles({
    name: 'SC-500-合成规格样例.pdf', mimeType: 'application/pdf', buffer: pdf,
  })
  await expect(card.getByText('Bottle capacity: 500 mL', { exact: false })).toBeVisible()
  await expect(card.getByText('仅定位同值文字', { exact: false })).toBeVisible()
  if (process.env.SAILCOMPASS_RELEASE_CAPTURE) {
    await card.screenshot({ path: process.env.SAILCOMPASS_RELEASE_CAPTURE })
  }

  const unchanged = await request.post(listing + '/impact', { data: { content: initial, original: initial } })
  expect(unchanged.ok()).toBeTruthy()
  expect((await unchanged.json()).kind).toBe('unchanged')
  const layoutDraft = initial.replace('500 mL', '500mL')
  const formatted = await request.post(listing + '/impact', { data: { content: layoutDraft, original: initial } })
  expect(formatted.ok()).toBeTruthy()
  const formattingImpact = await formatted.json()
  expect(formattingImpact.kind).toBe('formatting')
  expect(formattingImpact.requires_recheck).toBe(true)

  const amended = initial.replace('500 mL', '750 mL') + '\n保冷 18 小时'
  const preview = await request.post(listing + '/impact', { data: { content: amended, original: initial } })
  expect(preview.ok()).toBeTruthy()
  const impact = await preview.json()
  expect(impact.kind).toBe('facts_changed')
  expect(impact.current_version).toBe(versionBefore)
  expect(impact.requires_recheck).toBe(true)
  expect(impact.changes).toEqual(expect.arrayContaining([expect.objectContaining({ field: 'capacity' })]))
  await page.getByRole('button', { name: '编辑正文', exact: true }).click()
  await page.getByLabel('编辑本段正文').fill(amended)
  const panel = page.getByRole('region', { name: '保存影响预览' })
  await expect(panel).toHaveAttribute('data-kind', 'facts_changed')
  await expect(panel).toContainText('750')
  await expect(panel).toContainText('500')
  expect((await task()).compliance_review.state).toBe('current')
  expect((await (await request.get(listing + '/revisions')).json()).current_version).toBe(versionBefore)

  const otherDraft = amended + '\n另一窗口已保存的备注'
  expect((await request.patch(listing, { data: { content: otherDraft } })).ok()).toBeTruthy()
  const saved = await task()
  expect(saved.compliance_review.state).toBe('stale')
  const claimsAfter = await (await request.get(root + '/listing-claims')).json()
  expect(claimsAfter.listing_version).toBeGreaterThan(versionBefore)
  expect(JSON.stringify(claimsAfter.claims)).toContain('保冷 18 小时')
  expect((await request.post(locate, { data: pdf, headers: fileHeaders })).status()).toBe(409)
  const newLocate = root + '/listing-claims/locate?format=pdf&listing_version=' + claimsAfter.listing_version
  const revisedMatches = await request.post(newLocate, {
    data: pdf,
    headers: { ...fileHeaders, 'If-Match': '"' + claimsAfter.content_sha256 + '"' },
  })
  expect(revisedMatches.ok()).toBeTruthy()
  const updatedSources = (await revisedMatches.json()).matches
  expect(updatedSources).toEqual(expect.arrayContaining([expect.objectContaining({ kind: 'steel' })]))
  expect(updatedSources).not.toEqual(expect.arrayContaining([expect.objectContaining({ kind: 'capacity' })]))
  const exportAttempt = await request.post(root + '/export', { data: { format: 'md' } })
  expect(exportAttempt.status()).toBe(422)
  expect((await exportAttempt.json()).error.code).toBe('COMPLIANCE_REVIEW_STALE')
  const stalePreview = await request.post(listing + '/impact', { data: { content: initial, original: initial } })
  expect(stalePreview.status()).toBe(409)

  // 预览成功后，另一个窗口抢先写入。原编辑器必须提交打开时的原稿，而非覆盖对方。
  const editor = page.getByRole('dialog', { name: /编辑.*正文/ })
  const save = editor.getByRole('button', { name: '保存正文', exact: true })
  const patchResponse = page.waitForResponse(response =>
    new URL(response.url()).pathname === listing && response.request().method() === 'PATCH')
  await save.click()
  const conflict = await patchResponse
  expect(conflict.request().postDataJSON().original).toBe(initial)
  expect(conflict.status()).toBe(409)
  expect((await conflict.json()).error.code).toBe('REVISION_VERSION_CONFLICT')
  await expect(editor.getByRole('alert')).toContainText('请先复制草稿')
  const draft = editor.getByLabel('编辑本段正文')
  await expect(draft).toHaveValue(amended)
  await expect(save).toBeDisabled()
  await draft.fill(amended + '\n暂存的补充说明')
  await expect(save).toBeDisabled()
  expect((await task()).sections.listing).toBe(otherDraft)
  expect((await (await request.get(listing + '/revisions')).json()).current_version).toBe(claimsAfter.listing_version)
})
