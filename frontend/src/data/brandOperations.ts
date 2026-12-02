import type { BrandBrief } from '@/api/endpoints/brandOperations'

export const brandGoals = [
  { value: 'launch', label: '新品上市' },
  { value: 'awareness', label: '提升认知' },
  { value: 'conversion', label: '提升转化' },
  { value: 'retention', label: '复购与留存' },
] as const

export const brandExampleBrief: BrandBrief = {
  product: '500 mL 通勤保温杯', brand: '北岸日用', market: '英国', channel: 'TikTok Shop',
  goal: 'launch', days: 30, notes: '重点展示可拆洗杯盖和通勤使用场景。预算有限，每周可拍摄两条短视频。',
}

export const brandExamplePlan = `## 品牌定位

**主张**：给通勤者一只好清洁、每天都愿意带出门的杯子。面向搭乘公共交通、在办公室或教室使用水杯的人。

用拆洗实拍和尺寸对比展示使用体验。保温时长只在有同规格实测时写入内容。

## 内容栏目

| 栏目 | 拍摄要点 | 行动引导 |
| --- | --- | --- |
| 通勤包实测 | 展示杯身尺寸、不同背包隔层和真实携带方式 | 查看尺寸图 |
| 一分钟清洁 | 拆开杯盖，展示清洗与装回 | 收藏清洁步骤 |
| 买前核对 | 回应杯架、容量和握持等常见问题 | 到商品页查看规格 |

## 30 天行动计划

1. **第 1 周**：补齐商品页尺寸图和清洁方式，拍摄两条不同开场的短视频。
2. **第 2 周**：复用同一卖点测试通勤、办公室两个场景，记录点击与留言。
3. **第 3 周**：把高频疑问做成短视频和商品页问答。
4. **第 4 周**：按商品页点击率和成交率复盘，选择一条内容继续迭代。

## 衡量与待验证

- 每周记录曝光、商品页点击和成交，将首周作为基线。
- 核对杯盖材质、保温测试和目标市场适用的标签要求。待核验内容保留为内部备忘。
`
