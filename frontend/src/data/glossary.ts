export interface GlossaryEntry {
  term: string
  tip: string
}

/** 名词解释｜逐字迁自 frontend-legacy/glossary.js，报告术语行与帮助页共用。 */
export const GLOSSARY: GlossaryEntry[] = [
  { term: 'Listing', tip: '商品详情页，包括标题、五点描述、详情和关键词' },
  { term: '五点描述', tip: '详情页最显眼的五条卖点，也叫 Bullet Points' },
  { term: '关键词', tip: '买家在平台搜索时输入的字，决定商品能不能被搜到' },
  { term: 'ASIN', tip: '亚马逊给每个商品分配的唯一编号' },
  { term: '平台', tip: '在哪个渠道卖货，例如 Amazon、TikTok Shop、Shopee' },
  { term: '目标平台', tip: '你打算在哪个平台开店卖货，不等于卖给哪个国家' },
  { term: '站点', tip: '卖给哪个国家或地区，例如美国站、德国站、日本站' },
  { term: '目标站点', tip: '站点属性是市场，按国别或地区选，不是平台' },
  { term: '市场', tip: '一群有购买需求的人所在的国家或地区' },
  { term: '产品种类', tip: '产品属于哪一类，影响平台规则、合规要求和文案风格' },
  { term: '目标语言', tip: '商品详情页要翻译成哪些语言，最多选 3 种' },
  { term: '中文对照', tip: '每段外语文案后面的中文意思，方便核对内容' },
  { term: 'CE 认证', tip: '欧盟强制性安全认证，没它进不了欧洲' },
  { term: 'FDA', tip: '美国食品药品监管机构，食品接触类产品需符合其要求' },
  { term: 'LFGB', tip: '德国食品接触材料检测标准' },
  { term: 'FBA', tip: '亚马逊仓储配送服务，发货售后全托管' },
  { term: 'HS 编码', tip: '海关商品编码，报关交税靠它分类' },
  { term: 'Incoterms', tip: '国际交货规则，定运费和风险谁承担' },
  { term: '独立站', tip: '自己搭的品牌官网，不在平台里开店' },
  { term: '市场洞察', tip: '先判断这个市场值不值得做、卖给谁、靠什么卖' },
  { term: '合规体检', tip: '上架前检查认证、标签、宣传用语等风险' },
  { term: '交叉质检', tip: '让第四个角色检查前三份报告有没有互相矛盾' },
  { term: '风险等级（红黄绿）', tip: '红=必须处理，黄=建议处理，绿=放心' },
  { term: '需人工核实', tip: 'AI 没把握的信息，需要人查证确认' },
  { term: '处理状态', tip: '已整改 / 不适用 / 已确认，红项必须逐条表态' },

]

/** 按术语取释义；未收录时返回 undefined。 */
export function findGlossaryTerm(term: string): GlossaryEntry | undefined {
  return GLOSSARY.find((entry) => entry.term === term)
}

/** 报告页「关键术语」行展示顺序。 */
export const REPORT_KEY_TERMS = [
  'Listing',
  '五点描述',
  '站点',
  '平台',
  '风险等级（红黄绿）',
  '需人工核实',
  '处理状态',
] as const