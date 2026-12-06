export const FILL_ENTRIES = [
  { key: 'manual', icon: 'edit', title: '手动填写', description: '逐项填写已知的产品资料' },
  { key: 'intent', icon: 'spark', title: '一句话填表', description: '描述产品，确认 AI 推断的信息' },
  { key: 'photo', icon: 'camera', title: '拍照填表', description: '识别商品资料表，核对后一键填入' },
  { key: 'link', icon: 'link', title: '链接填表', description: '导入商品名称、规格和卖点' },
] as const

export type FillMode = (typeof FILL_ENTRIES)[number]['key']
