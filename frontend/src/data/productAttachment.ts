import { extractFile, isImageFile } from '@/api/endpoints/fileIntake'
import { parseIntent } from '@/api/endpoints/intent'
import { recognizeProductTable } from '@/api/endpoints/photoIntake'
import type { TaskInfo } from '@/api/endpoints/tasks'
import { fileProduct } from './fileFields'

export async function readProductAttachment(file: File, signal: AbortSignal): Promise<Partial<TaskInfo>> {
  if (isImageFile(file)) {
    const result = await recognizeProductTable(file, signal)
    if (result.demo) throw new Error('图片自动填表需要配置识图模型。也可直接导入原表格。')
    if (result.products.length !== 1) throw new Error('请导入只包含一件商品的图片。')
    const { fields, uncertain } = result.products[0]
    return Object.fromEntries(Object.entries(fields).filter(([key]) => !uncertain.includes(key as keyof TaskInfo)))
  }
  const content = await extractFile(file, signal)
  const fields = fileProduct(content)
  if (Object.keys(fields).length) return fields
  if (content.tables.length) throw new Error('请添加商品名称、产品参数或目标市场等表头。')
  const parsed = await parseIntent(Array.from(content.text).slice(0, 200).join(''), signal)
  const { product, selling_points, params, category, platform, market, languages } = parsed
  return { product, selling_points, params, category, platform, market, languages }
}
