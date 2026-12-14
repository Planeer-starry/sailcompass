import { expect, test } from '@playwright/test'

test('报告执行页显示后端阻断理由并定位产出', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 850 })
  await page.route('**/api/v1/tasks/review-qa', route => route.fulfill({ json: { task: {
    id: 'review-qa', status: 'done', stage: '', progress: 4, error: '', created: 1797040000,
    workflow_version: 2, demo: false, demo_notice: '', compliance_rows: [], needs_review: [],
    info: { product: '样例杯', platform: 'Amazon', market: '加拿大', category: '', selling_points: '', params: '', languages: [] },
    sections: { product: '商品资料', insight: '市场规模为 300 万', listing: '常温携带', compliance: '核验摘要' },
    compliance_review: { state: 'current', checks: {} },
  } } }))
  await page.route('**/api/v1/tasks/review-qa/execution', route => route.fulfill({ json: {
    status: 'done', runs: [{ run_id: 'attempt-1', section: 'compliance', state: 'completed',
      started_at: 1797040000, finished_at: 1797040002, demo: false }],
    calls: [{ section: 'compliance', status: 'success', latency_ms: 2000 }], word_check: null,
    review: { overall_status: 'NEEDS_REVIEW', rules_version: 12, evidence: [], demo: false, findings: [{
      source: 'insight', dimension: 'data_reliability', basis: '当前流程没有接入可验真的该数值来源',
      action: '补证后复核', quote: '市场规模为 300 万',
    }] },
  } }))
  await page.goto('/#/report/review-qa/compliance')
  await expect(page.getByText('执行记录与发布判断', { exact: true })).toBeVisible()
  const decision = page.locator('details[aria-label="发布判断"]')
  await decision.locator('summary').click()
  await expect(decision.getByText('需人工复核', { exact: true })).toBeVisible()
  await expect(decision.getByRole('blockquote')).toHaveText('市场规模为 300 万')
  await expect(page.getByRole('region', { name: '阶段与模型调用记录' })).toContainText('2.0 秒')
  for (const width of [1920, 1440, 1280, 768, 375]) {
    await page.setViewportSize({ width, height: 900 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth), `${width}px 布局`).toBeLessThanOrEqual(width)
  }
  await expect(page.getByRole('button', { name: '展开操作' })).toBeVisible()
  await expect(page.getByRole('heading', { name: '追问本段' })).toBeHidden()
  await page.getByRole('button', { name: '展开操作' }).click()
  await expect(page.getByRole('heading', { name: '追问本段' })).toBeVisible()
})

test('真实判定字段单独阻断当前导出，风险分页和定位使用同一个明细表', async ({ page }) => {
  const id = 'report-blocked'
  const check = { version: 1, status: 'pass', summary: '完成正文核对' }
  const rows = Array.from({ length: 9 }, (_, index) => ({
    row_key: 'risk-' + index, item: index === 8 ? '食品接触认证' : '包装信息 ' + index,
    risk_level: index === 8 ? '红' : '绿', basis: index === 8 ? 'FDA 21 CFR 101' : '需核对标签',
    action: '检查供应商文件', need_verify: index === 8 ? '是' : '否', action_status: '已确认',
  }))
  await page.route('**/api/v1/tasks/' + id, route => route.fulfill({ json: { task: {
    id, status: 'done', stage: '', created: 1797040000, workflow_version: 2, demo: false, compliance_rows: rows,
    info: { product: '保温杯', platform: 'Amazon', market: '美国', category: '家居生活', selling_points: '', params: '', languages: [] },
    sections: { product: '商品资料', insight: '市场趋势', listing: '便携杯', compliance: '核验摘要' },
    compliance_review: { state: 'current', checks: { product: check, insight: check, listing: check } },
  } } }))
  await page.route('**/api/v1/tasks/' + id + '/execution', route => route.fulfill({ json: {
    status: 'done', runs: [], calls: [], word_check: null,
    review: { overall_status: 'BLOCKED', pending_count: 0, rules_version: 12, demo: false, evidence: [], findings: [] },
  } }))
  await page.goto('/#/report/' + id + '/compliance')
  const overview = page.getByRole('region', { name: '报告状态摘要' })
  await expect(overview).toContainText('执行完成')
  await expect(overview).toContainText('发布已阻断')
  const riskTable = page.getByRole('region', { name: '合规体检' })
  await expect(riskTable.getByRole('button', { name: '下一页' })).toBeVisible()
  await riskTable.getByRole('searchbox', { name: '搜索风险' }).fill('食品接触认证')
  await expect(riskTable.getByRole('button', { name: '食品接触认证' })).toBeVisible()
  await riskTable.getByRole('searchbox', { name: '搜索风险' }).fill('包装')
  await page.getByRole('button', { name: '查看人工复核项' }).click()
  await expect(riskTable.getByRole('button', { name: '食品接触认证' })).toBeFocused()
  await expect(riskTable.getByText('FDA 21 CFR 101', { exact: true }).last()).toBeVisible()
  await page.getByRole('button', { name: '导出当前报告' }).click()
  const dialog = page.getByRole('dialog', { name: '导出报告' })
  await expect(dialog.getByRole('button', { name: '导出', exact: true })).toBeDisabled()
  await expect(dialog).toContainText('合规审查已阻断发布')
})

test('演示服务完整执行四段，待处理时拦截、确认后下载带标记草稿', async ({ page, request }) => {
  test.setTimeout(60000)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const created = await request.post('/api/v1/tasks', {
    data: { product: '316 不锈钢保温杯', platform: 'Amazon', market: '美国', params: '容量 500 mL' },
    headers: { 'X-Force-Mode': 'demo' },
  })
  expect(created.ok()).toBeTruthy()
  const id = (await created.json()).task.id
  const route = '/api/v1/tasks/' + id
  await expect.poll(async () => (await (await request.get(route)).json()).task.status).toBe('done')
  await page.goto('/#/report/' + id + '/compliance')
  await expect(page.getByText('执行记录与发布判断', { exact: true })).toBeVisible()
  const timeline = page.getByRole('region', { name: '阶段与模型调用记录' })
  await timeline.getByText('合规检测', { exact: true }).click()
  await expect(timeline.locator('details[open]').getByText('演示执行', { exact: true })).toBeVisible()
  const blocked = await request.post(route + '/export', { data: { format: 'md' } })
  expect(blocked.status()).toBe(422)
  const task = (await (await request.get(route)).json()).task
  for (const row of task.compliance_rows.filter((item: { risk_level: string }) => ['红', '黄'].includes(item.risk_level))) {
    expect((await request.patch(route + '/compliance/' + row.row_key, { data: { status: '已确认' } })).ok()).toBeTruthy()
  }
  await page.reload()
  await expect(page.getByRole('region', { name: '报告状态摘要' })).toContainText('可导出演示稿')
  for (const format of ['md', 'docx', 'pdf']) {
    await page.getByRole('button', { name: '导出当前报告', exact: true }).click()
    const dialog = page.getByRole('dialog', { name: '导出报告' })
    await dialog.locator(`input[value="${format}"]`).check()
    const pendingDownload = page.waitForEvent('download')
    await dialog.getByRole('button', { name: '导出', exact: true }).click()
    expect((await pendingDownload).suggestedFilename()).toMatch(new RegExp(`\\.${format}$`))
    await expect(dialog).toBeHidden()
  }
  const document = await request.post(route + '/export', { data: { format: 'md' } })
  expect(document.ok()).toBeTruthy()
  expect(await document.text()).toContain('演示资料，仅供流程展示')
  await page.goto('/#/report/' + id + '/listing')
  await page.getByText('Listing 关键词', { exact: true }).click()
  await expect(page.locator('.listing-keywords').getByRole('listitem').first()).toBeVisible()
})

test('审查面板分别呈现规则与模型观察，不猜测旧记录的来源', async ({ page }) => {
  const id = 'audit-origin-qa'
  const check = { version: 2, status: 'pass', summary: '已核对正文' }
  await page.route('**/api/v1/tasks/' + id, route => route.fulfill({ json: { task: {
    id, status: 'done', stage: '', progress: 4, error: '', created: 1797040000,
    workflow_version: 2, demo: false, compliance_rows: [], needs_review: [],
    info: { product: '样例杯', platform: 'Amazon', market: '美国', category: '', selling_points: '', params: '', languages: [] },
    sections: { product: '商品资料', insight: '市场趋势', listing: '保冷 18 小时', compliance: '核验摘要' },
    compliance_review: { state: 'current', checks: { product: check, insight: check, listing: check } },
  } } }))
  const finding = {
    source: 'listing', dimension: 'data_reliability', status: 'NEEDS_REVIEW',
    category: 'FACTUAL', severity: 'HIGH', confidence: 'UNVERIFIED', quote: '保冷 18 小时',
    evidence: [], action: '补证后复核', requires_human_review: true,
  }
  await page.route('**/api/v1/tasks/' + id + '/execution', route => route.fulfill({ json: {
    status: 'done', runs: [], calls: [{ section: 'opportunity_score', status: 'success', latency_ms: 42 }], word_check: null,
    review: { overall_status: 'NEEDS_REVIEW', pending_count: 0, rules_version: 1, demo: false, evidence: [], findings: [] },
    audits: [{
      audit_id: 'test', audit_version: 2, phase: 'human-recheck', reviewed_at: 1797040000,
      source_versions: { listing: 2, product: 2, insight: 2 }, agent_results: {},
      summary: '审查了 Listing v2', overall_status: 'NEEDS_REVIEW', final_recommendation: '补证后复核',
      findings: [
        { ...finding, finding_id: 'one', field: 'thermal_cold', basis: '规则发现缺资料', origin: 'rule' },
        { ...finding, finding_id: 'two', field: '时长', basis: '模型定位到声明', origin: 'model' },
        { ...finding, finding_id: 'three', field: '时长', basis: '历史未分类发现' },
      ],
    }],
  } }))
  await page.goto('/#/report/' + id + '/compliance')
  const audit = page.getByRole('region', { name: '独立审查与修订记录' })
  await expect(audit).toBeVisible()
  for (const basis of ['规则发现缺资料', '模型定位到声明', '历史未分类发现']) {
    await audit.getByText(basis, { exact: true }).click()
  }
  await expect(audit.getByText('发现方式', { exact: true })).toHaveCount(2)
  await expect(audit.getByText('规则对照', { exact: true })).toBeVisible()
  await expect(audit.getByText('模型观察 · 待核实', { exact: true })).toBeVisible()
  await expect(audit.getByText('Listing 优化 · 保冷时长', { exact: true })).toBeVisible()
  const score = page.locator('details[aria-label="机会评分调用"]')
  await score.locator('summary').click()
  await expect(score).toContainText('成功 · 42 ms')
})
