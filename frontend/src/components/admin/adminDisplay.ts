const actions: Record<string, string> = {
  'user.enable': '启用账号',
  'user.disable': '停用账号',
  'membership.grant': '开通专业版',
  'membership.extend': '续期专业版',
  'membership.revoke': '撤销专业版',
  'compliance_rule.create': '新建合规规则',
  'compliance_rule.update': '更新合规规则',
}

export const adminActionLabel = (value: string): string => actions[value] ?? value
export const adminActionOptions = Object.entries(actions)
const time = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Shanghai' })
export function adminTime(value?: string | null): string {
  const parsed = Date.parse(value ?? '')
  return Number.isFinite(parsed) ? time.format(parsed) : '—'
}
