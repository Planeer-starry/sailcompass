import type { CatalogLanguage } from '@/api/endpoints/catalog'

export type ReportFillResult = boolean | 'different-product'

export function fillReportBlanks<K extends string>(target: Record<NoInfer<K>, string>, fields: Partial<Record<K, string>>): boolean {
  let changed = false
  for (const key of Object.keys(fields) as K[]) {
    const value = fields[key]?.trim()
    if (!value || target[key].trim()) continue
    target[key] = value
    changed = true
  }
  return changed
}

export function reportMatchesProduct(current: string, source: string): boolean {
  const normalize = (name: string) => name.trim().normalize('NFKC').toLowerCase()
  return !current.trim() || normalize(current) === normalize(source)
}

export function reportCatalogValue(value: string | undefined, options: string[]): string | undefined {
  const clean = value?.trim()
  if (clean && options.includes(clean)) return clean
}

export function reportLanguages(values: string[] | undefined, options: CatalogLanguage[], limit = 3): string[] {
  return [...new Set(values)].filter((value) => options.some((option) => option.value === value)).slice(0, limit)
}
