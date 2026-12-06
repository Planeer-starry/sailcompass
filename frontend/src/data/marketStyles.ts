const styles = {
  benefit: { label: '卖点先行', hint: '开头写核心用途与利益点，随后补充规格和具体场景。' },
  evidence: { label: '参数与证据', hint: '突出尺寸、材质、适用条件等可核实信息，措辞克制。' },
  usage: { label: '使用细节', hint: '按实际使用顺序说明操作、保养与便利性。' },
  lifestyle: { label: '生活场景', hint: '以具体使用场景组织卖点，说明使用对象和用途。' },
  studio: { label: '清晰棚拍', hint: '明亮背景与利落构图，让商品主体和轮廓清晰可见。' },
  detail: { label: '材质特写', hint: '用细节镜头和侧光突出材料与工艺，保留真实参数。' },
  soft: { label: '柔光简约', hint: '以柔和光线、低对比和留白凸显商品。' },
  context: { label: '场景实拍感', hint: '用贴合用途的环境和自然光呈现商品比例与用法。' },
} as const

export type MarketStyle = keyof typeof styles
type Purpose = 'copy' | 'image'
export type MarketStyleApplied = { market: string; market_style: MarketStyle }
type Direction = Record<Purpose, MarketStyle[]>

const defaults: Direction = { copy: ['lifestyle', 'benefit', 'evidence'], image: ['context', 'studio', 'detail'] }
const northAmerica: Direction = { copy: ['benefit', 'lifestyle', 'evidence'], image: ['studio', 'context', 'detail'] }
const detailFirst: Direction = { copy: ['evidence', 'usage', 'benefit'], image: ['detail', 'studio', 'soft'] }
const usageFirst: Direction = { copy: ['usage', 'evidence', 'lifestyle'], image: ['soft', 'detail', 'context'] }
const directions: Record<string, Direction> = {
  美国: northAmerica, 加拿大: northAmerica, 英国: detailFirst, 德国: detailFirst,
  日本: usageFirst, 韩国: usageFirst,
}

export function marketStyles(market: string, purpose: Purpose) {
  return (directions[market] ?? defaults)[purpose].map((value) => ({ value, ...styles[value] }))
}

export function marketStyleLabel(selected: MarketStyleApplied): string {
  return selected.market + ' · ' + styles[selected.market_style].label
}

export function matchesMarketStyle(expected: MarketStyleApplied, actual?: MarketStyleApplied): boolean {
  return expected.market === actual?.market && expected.market_style === actual.market_style
}
