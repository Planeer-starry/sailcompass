// Keep recommendations separate from hard upload limits and model capabilities.
export const imagePresets = [
  {
    label: 'Amazon', value: 'amazon',
    source: 'https://sell.amazon.com/blog/product-photos',
    hint: '美国站主图建议纯白背景，商品占画面至少 85%。最长边 500–10,000 px，具体类目以卖家后台为准。',
    prompt: '商品完整居中，占画面至少 85%，纯白背景，无装饰文字或额外道具。',
  },
  {
    label: 'Shopify', value: 'shopify',
    source: 'https://help.shopify.com/en/manual/products/product-media/product-media-types',
    hint: '方形商品图建议 2048 × 2048 px，同组主图比例一致。单张需小于 20 MB。',
    prompt: '正方形构图，与同组商品主图保持一致的留白和拍摄角度。',
  },
  {
    label: 'Etsy', value: 'etsy',
    source: 'https://help.etsy.com/hc/en-us/articles/115015663347-Requirements-and-Best-Practices-for-Images-in-Your-Etsy-Shop?segment=selling',
    hint: '建议宽高均至少 2000 px，首图横向或方形。通常须另附真实背景下未修饰的商品实拍图，例外以官方说明为准。',
    prompt: '方形构图，主体居中，四周留出缩略图裁切空间，保留真实材质与颜色。',
  },
] as const

export type ImagePlatform = typeof imagePresets[number]['value'] | ''
export function dimensionHint(platform: ImagePlatform, width: number, height: number): string {
  if (!width || !height) return ''
  const size = width + ' × ' + height + ' px'
  const longest = Math.max(width, height)
  if (platform === 'amazon' && (longest < 500 || longest > 10000)) return size + ' · 长边超出范围'
  if (platform === 'shopify' && (longest > 5000 || width * height > 25e6)) return size + ' · 超出尺寸上限'
  if (platform === 'shopify' && width === height && width < 2048) return size + ' · 低于建议分辨率'
  if (platform === 'etsy' && Math.min(width, height) < 2000) return size + ' · 低于建议分辨率'
  return size
}
