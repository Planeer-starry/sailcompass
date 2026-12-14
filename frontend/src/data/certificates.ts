import type { CertificateScheme, CertificateValidity, RegistryMatch } from '@/api/endpoints/certificates'

export const certificateSchemes: Record<CertificateScheme, string> = {
  fcc: 'FCC 设备授权', ul: 'UL 认证', ccc: 'CCC 认证', ce: 'CE 符合性文件', rohs: 'RoHS 符合性文件',
  management: '管理体系认证（如 ISO 9001）', other: '其他证书或报告',
}

export const matchLabels: Record<RegistryMatch, string> = {
  matched: '登记记录匹配', not_found: '该来源未查到记录', mismatch: '登记信息不一致', unverified: '暂无法核实',
}
export const validityLabels: Record<CertificateValidity, string> = {
  active: '记录显示有效', expired: '已过期', suspended: '已暂停', revoked: '已撤销',
  not_yet_valid: '尚未生效', unknown: '有效状态未知',
}

const euDeclaration = {
  title: '欧盟 CE 标志与符合性声明指引',
  url: 'https://europa.eu/youreurope/business/product-rules-compliance/general-product-compliance/ce-marking/index_en.htm',
}
export const officialSources: Partial<Record<CertificateScheme, { title: string; url: string }[]>> = {
  fcc: [{ title: 'FCC ID 查询', url: 'https://www.fcc.gov/oet/ea/fccid' }],
  ul: [{ title: 'UL Product iQ 查询入口', url: 'https://www.ul.com/software/product-sourcing-and-certifications-database' }],
  ccc: [{ title: '国家认监委查询平台指引', url: 'https://www.cnca.gov.cn/xwjj/xydt/art/2021/art_0bdba59558854d738768489eb3627ce9.html' }],
  ce: [euDeclaration, { title: '欧盟公告机构及其授权范围', url: 'https://single-market-economy.ec.europa.eu/single-market/goods/building-blocks/notified-bodies_en' }],
  rohs: [
    { title: '欧盟 RoHS 指令与实施指引', url: 'https://environment.ec.europa.eu/topics/waste-and-recycling/rohs-directive_en' },
    euDeclaration,
  ],
  management: [{ title: 'IAF CertSearch 核验入口', url: 'https://www.iafcertsearch.org/search/certified-entities' }],
}

export function httpsEvidence(value: string): string {
  try {
    const url = new URL(value)
    return url.protocol === 'https:' && !url.username && !url.password ? url.href : ''
  } catch {
    return ''
  }
}

/** Reminder based on the date printed on the document, never an official validity verdict. */
export function certificateExpiry(expiresOn: string, now = new Date()): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(expiresOn)) return ''
  const expiry = Date.parse(expiresOn)
  if (!Number.isFinite(expiry) || new Date(expiry).toISOString().slice(0, 10) !== expiresOn) return ''
  const today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate())
  const days = (expiry - today) / 86_400_000
  if (days < 0) return '证面到期日期已过'
  if (days === 0) return '证面日期今天到期'
  return days <= 30 ? `按证面日期还有 ${days} 天到期` : ''
}
