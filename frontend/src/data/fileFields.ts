import type { ExtractedFile } from '@/api/endpoints/fileIntake'
import type { TaskInfo } from '@/api/endpoints/tasks'

export const productFileFields = {
  product: ['商品', '产品', '商品名', '商品名称', '产品名', '产品名称', 'product', 'name', 'title'],
  selling_points: ['卖点', '主要卖点', '核心卖点', 'selling points', 'selling_points'],
  params: ['规格', '产品参数', '核心规格', '商品规格', '参数', 'specs', 'params'],
  category: ['分类', '类目', '品类', '产品种类', 'category'],
  market: ['市场', '目标站点', '目标市场', '销售市场', 'market', 'country'],
  platform: ['平台', '渠道', '目标平台', '销售渠道', 'platform', 'channel'],
} as const

type FileRow<K extends string> = Partial<Record<K, string>>

function fieldKey(value: string): string {
  return value.normalize('NFKC').toLowerCase().replace(/\(.*?\)/g, '').replace(/[\s_/-]/g, '')
}

export function fileRows<K extends string>(
  source: ExtractedFile, aliases: Record<K, readonly string[]>, accepts: (keys: K[]) => boolean,
): FileRow<K>[] {
  const labels = new Map<string, K>()
  for (const key of Object.keys(aliases) as K[]) {
    for (const label of [key, ...aliases[key]]) labels.set(fieldKey(label), key)
  }
  const labelOf = (text: string) => labels.get(fieldKey(text))
  const rows: FileRow<K>[] = []
  function readPairs(pairs: string[][]): FileRow<K> {
    const values: FileRow<K> = {}
    for (const [label, value] of pairs) {
      const key = labelOf(label ?? '')
      if (key && value?.trim()) values[key] = value.trim()
    }
    return values
  }
  for (const table of source.tables) {
    const headerIndex = table.rows.findIndex((row) => {
      const keys = row.map(labelOf).filter((key): key is K => key !== undefined)
      return accepts(keys) && (keys.length > 1 || row.filter(Boolean).length === 1)
    })
    if (headerIndex >= 0) {
      const headers = table.rows[headerIndex].map(labelOf)
      for (const row of table.rows.slice(headerIndex + 1)) {
        const values: FileRow<K> = {}
        headers.forEach((key, i) => { if (key && row[i]?.trim()) values[key] = row[i].trim() })
        if (Object.keys(values).length) rows.push(values)
      }
    } else {
      const values = readPairs(table.rows)
      if (accepts(Object.keys(values) as K[])) rows.push(values)
    }
  }
  if (rows.length || source.tables.length) return rows
  const values = readPairs(source.text.split(/\r?\n/).map((line) => {
    const match = /^\s*(?:[-*]\s*)?(.+?)[：:\t]\s*(.*)$/.exec(line)
    return match ? [match[1], match[2]] : []
  }))
  return accepts(Object.keys(values) as K[]) ? [values] : []
}

export function fileProduct(source: ExtractedFile): Partial<TaskInfo> {
  const rows = fileRows(source, productFileFields, (keys) => keys.length > 0)
  if (rows.length > 1) throw new Error('文件中有多件商品，请保留要分析的一件后重新导入。')
  const row = rows[0]
  if (!row) return {}
  const limits = { product: 120, selling_points: 500, params: 500, category: 80, market: 80, platform: 80 }
  for (const key of Object.keys(row) as Array<keyof typeof limits>) {
    row[key] = row[key]?.slice(0, limits[key])
  }
  return row
}
