import { post } from '@/api/client'
import type { MarketStyle, MarketStyleApplied } from '@/data/marketStyles'

/** 多语翻译结果：translation 为按语言分块的 markdown，demo 标记示例数据。 */
export interface TranslateResult {
  translation: string
  demo?: boolean
  degraded?: boolean
  note?: string
  localization?: MarketStyleApplied
}

/** POST /api/v1/translate → 多语翻译（保留型号、参数、单位、认证编号；上架文案按市场本地化）。 */
export function translate(
  text: string,
  docType: string,
  languages: string[],
  terms?: string,
  market?: string,
  platform?: string,
  signal?: AbortSignal,
  marketStyle?: MarketStyle,
): Promise<TranslateResult> {
  return post<TranslateResult>('/api/v1/translate', {
    text,
    doc_type: docType,
    languages,
    terms: terms ?? '',
    market: market ?? '',
    platform: platform ?? '',
    ...(marketStyle ? { market_style: marketStyle } : {}),
  }, { signal })
}
