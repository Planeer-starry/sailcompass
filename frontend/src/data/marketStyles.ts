const styles = {
  benefit: { label: '卖点先行', hint: '开头写核心用途与利益点，随后补充规格和具体场景。', reason: '适合核心卖点明确的商品，买家扫读标题和开头就能判断是否符合需求。' },
  evidence: { label: '参数与证据', hint: '突出尺寸、材质、适用条件等可核实信息，措辞克制。', reason: '适合规格会影响购买决策的商品，买家可以更快比较参数、兼容性和使用限制。' },
  usage: { label: '使用细节', hint: '按实际使用顺序说明操作、保养与便利性。', reason: '适合需要理解用法或维护方式的商品，买家更容易判断它能否融入日常使用。' },
  lifestyle: { label: '生活场景', hint: '以具体使用场景组织卖点，说明使用对象和用途。', reason: '适合用途容易在具体场景里展示的商品，让买家能把卖点对应到自己的生活。' },
  studio: { label: '清晰棚拍', hint: '明亮背景与利落构图，让商品主体和轮廓清晰可见。', reason: '商品轮廓在小缩略图中依然容易辨认，适合以主体识别为目标的画面。' },
  detail: { label: '材质特写', hint: '用细节镜头和侧光突出材料与工艺，保留真实参数。', reason: '近景方便买家查看纹理、接缝和结构，适合用细节呈现材质与工艺卖点。' },
  soft: { label: '柔光简约', hint: '以柔和光线、低对比和留白凸显商品。', reason: '低对比和留白能减少背景干扰，让造型、表面质感和色调成为画面重点。' },
  context: { label: '场景实拍感', hint: '用贴合用途的环境和自然光呈现商品比例与用法。', reason: '环境和道具可以提供尺度参照，帮助买家理解商品在实际使用中的大小和位置。' },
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
