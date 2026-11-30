"""出海罗盘 · 意图理解（一句话解析产品字段 + 生成/咨询分流）

配置优先级与全局一致：请求头 > .env > 演示模式；密钥不落盘、不写日志。
"""
import json
import re
from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import agents
from . import llm_config
from .config import APP_DIR

DEMO_DATA_PATH = APP_DIR / "prompts" / "demo_answers.json"

MAX_TEXT_LEN = 200

CATEGORIES = (
    "3C电子", "家居生活", "家具家居", "户外运动", "户外用品", "美妆个护",
    "母婴玩具", "医疗器械", "宠物用品", "服饰鞋包", "服装鞋帽", "皮具箱包", "食品饮料",
    "汽车用品", "汽车配件", "五金工具", "办公文具", "珠宝饰品", "运动健身",
    "园艺工具", "其他",
)
PLATFORMS = (
    "Amazon", "TikTok Shop", "Shopee", "Temu", "AliExpress", "eBay", "Walmart",
    "Lazada", "Mercado Libre", "Rakuten", "Coupang", "独立站", "其他",
)
MARKETS = (
    "美国", "加拿大", "墨西哥", "英国", "德国", "法国", "意大利", "西班牙",
    "荷兰", "波兰", "瑞典", "日本", "韩国", "新加坡", "马来西亚", "泰国",
    "越南", "菲律宾", "印度尼西亚", "澳大利亚", "新西兰", "印度",
    "沙特阿拉伯", "阿联酋", "以色列", "巴西", "智利", "哥伦比亚",
    "南非", "尼日利亚", "俄罗斯", "乌克兰", "土耳其", "巴基斯坦",
    "孟加拉国", "埃及", "摩洛哥", "秘鲁", "阿根廷", "全球市场",
)
LANGUAGES = (
    "English", "Español", "Deutsch", "Français", "Italiano", "Português",
    "日本語", "한국어", "العربية", "ไทย", "Tiếng Việt", "Bahasa Indonesia",
    "Bahasa Melayu", "Türkçe", "Nederlands", "Polski",
    "Русский", "Українська", "Čeština", "Română", "Magyar", "Ελληνικά",
    "עברית", "हिन्दी", "বাংলা", "اردو", "فارسی", "Kiswahili",
    "Svenska", "Dansk", "Norsk", "Suomi",
)
INFERRED_FIELDS = ("category", "platform", "market", "languages")
FAIL_NOTE = "解析失败，请手动填写"

router = APIRouter()
_demo_data = None


class ParseIntentRequest(BaseModel):
    """一句话需求描述"""
    text: str = ""


def _load_demo_data() -> dict:
    """读取演示数据（含 intent 预设），首次读取后缓存"""
    global _demo_data
    if _demo_data is None:
        _demo_data = json.loads(DEMO_DATA_PATH.read_text(encoding="utf-8"))
    return _demo_data


def _empty_result(note: str = "") -> dict:
    """全部字段为空；intent 固定 consult，避免前端误跳工作台"""
    return {
        "intent": "consult",
        "product": "",
        "category": "",
        "platform": "",
        "market": "",
        "languages": [],
        "selling_points": "",
        "params": "",
        "note": note,
        "inferred": [],
    }


def _clean_str(value) -> str:
    """字符串字段去空白；非字符串一律视为空"""
    return value.strip() if isinstance(value, str) else ""


# 全角数字/字母/常用符号 → 半角，避免「５００ｍｌ」这类输入识别不到
_FULLWIDTH_MAP = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ　．，；：（）＋－／",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz .,;:()+-/",
)


def _normalize_width(text: str) -> str:
    return (text or "").translate(_FULLWIDTH_MAP)


# 规格判定：技术参数 / 数字+单位 / 中文数字+单位 / 材质 / 型号认证 / 颜色 / 尺码
_SPEC_TECH = re.compile(
    r"(?:1080[Pp]|720[Pp]|4[Kk]|8[Kk]|2[Kk]|\d{1,4}\s*(?:GB|TB|MB)|\d+\s*(?:万像素|像素|MP)|[45]G\b|Wi-?Fi\s*\d|Type-?C|USB\s*\d(?:\.\d)?|蓝牙\s*\d(?:\.\d)?)",
    re.IGNORECASE,
)
_SPEC_MEASURE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:mah|毫安|毫升|ml|千克|kg|公斤|厘米|cm|毫米|mm|小时|h|分钟|min|秒|英尺|英寸|寸|加仑|gal|磅|lbs|lb|oz|gb|tb|mb|kpa|mpa|pa|mp|万像素|像素|米|m|升|l|克|g|瓦|w|伏|v|安|a|赫兹|hz|键|斤|天|℃|℉|%|人用|人份|人|件套|件装|只装|支装|个装|双装|对装|套装|组合装|电一充|件|只|支|个|装|片|粒|双|套|卷|张|条|包|盒|袋|瓶|罐|卡|抽|贴|对|枚|颗|杯|碗|码|号|档|层|次|核|线程)",
    re.IGNORECASE,
)
_SPEC_DIMENSION = re.compile(r"\d+(?:\.\d+)?\s*(?:[x×*＋+])\s*\d+(?:\.\d+)?\s*(?:cm|mm|m|英寸|寸)", re.IGNORECASE)
_SPEC_RANGE = re.compile(r"\d+\s*[-~至]\s*\d+\s*(?:人|cm|mm|m|kg|g|ml|l|小时|天|件|个|寸|英寸)", re.IGNORECASE)
_SPEC_CN_NUM = re.compile(
    r"[一二三四五六七八九十百两俩仨]+(?:点[一二三四五六七八九])?\s*(?:毫升|升|厘米|毫米|米|千克|公斤|克|小时|分钟|秒|天|件套|件装|只装|支装|个装|双装|对装|套装|组合装|件|只|支|个|装|片|粒|双|套|包|盒|袋|瓶|罐|人用|人份|人)"
)
_SPEC_GOLD = re.compile(r"\d+(?:\.\d+)?\s*[kK]\s*金?")
_SPEC_MATERIAL = re.compile(
    r"(?:(?:304|316|201|430)\s*)?(?:不锈钢|铝合金|abs|ppsu|tpe|tpr|pp|pc|pe|pet|pvc|tpu|eva|亚克力|树脂|橡胶|乳胶|硅胶|陶瓷|玻璃|皮革|真皮|纯棉|全棉|牛津布|帆布|网布|尼龙|聚酯|涤纶|棉|羊毛|真丝|珍珠|真人发|真发|白鸭绒|鸭绒|鹅绒|羽绒|记忆棉|海绵|钛合金|碳纤维|实木|竹|岩板|大理石|硅藻泥)",
    re.IGNORECASE,
)
_SPEC_CODE = re.compile(
    r"(?:(?<![A-Za-z])(?i:ip[x]?\d{1,2})(?![A-Za-z0-9])|(?<![A-Za-z])(?i:ce|fcc|rohs|ul|fda|reach|ccc|pse|kc|ukca|gs|emc|lfgb|bpa|cb|saa|bsmi|ncc|weee)(?![A-Za-z])|(?<![A-Za-z])[A-Z]{1,4}-?\d{1,4}[A-Za-z0-9-]*)"
)
_SPEC_COLOR = re.compile(r"(?:黑色|白色|红色|蓝色|绿色|灰色|粉色|紫色|黄色|橙色|棕色|米色|卡其色?|藏青|银色|金色|玫瑰金|透明)")
_SPEC_SIZE = re.compile(r"(?<![A-Za-z])(?:XXXL|XXL|XL|XS|S|M|L)(?:\s*/\s*(?:XXXL|XXL|XL|XS|S|M|L))*(?:\s*码)?(?![A-Za-z])|均码|\d{2,3}码")
_BENEFIT_WORDS = (
    "保温", "保冷", "防水", "防尘", "防滑", "防摔", "防漏", "防雨", "防风", "防晒", "防紫外线",
    "便携", "轻便", "适合", "可用", "支持", "一键", "持久", "耐用", "舒适", "安全", "双层",
    "环保", "静音", "速热", "快充", "闪充", "大容量", "小体积", "长续航", "母婴", "送礼", "通勤", "户外",
    "易清洗", "易清洁", "省电", "折叠", "可折叠", "收纳", "易收纳", "抗菌", "除螨", "杀菌", "除臭",
    "速干", "透气", "保暖", "不粘", "不粘锅", "耐高温", "不脱色", "显瘦", "显高", "增高", "百搭",
    "轻奢", "复古", "法式", "加厚", "无刷", "无线", "有线", "大功率", "磁吸", "多功能", "可水洗",
    "可机洗", "免安装", "免打孔", "高颜值", "质感", "背光", "RGB", "rgb", "降噪", "护眼", "防蓝光",
    "无谷", "天然", "低敏", "大号", "加大", "迷你", "烘焙", "新鲜", "醇香", "哑光", "磨砂", "轻薄",
    "抗皱", "免烫", "弹力", "修身", "遮肉", "护脊", "护腰", "防水防油", "自动", "智能", "激光导航", "导航", "大吸力", "吸力", "抗冲击", "抗压", "稳当", "震动",
    "免采血", "人体工学", "一体", "防臭", "全封闭", "护颈", "训练", "成人",
)


def _looks_like_benefit(text: str) -> bool:
    return any(word in text for word in _BENEFIT_WORDS)


def _extract_specs(text: str) -> list:
    """按出现顺序提取规格片段，剔除被更长匹配包含的碎片（如 183×61cm 不再重复 61cm）"""
    spans = []
    for pattern in (_SPEC_TECH, _SPEC_DIMENSION, _SPEC_RANGE, _SPEC_CN_NUM, _SPEC_GOLD, _SPEC_MEASURE, _SPEC_MATERIAL, _SPEC_CODE, _SPEC_COLOR, _SPEC_SIZE):
        for item in pattern.finditer(text or ""):
            token = item.group(0).strip()
            if token:
                spans.append((item.start(), item.end(), token))
    spans.sort(key=lambda span: (span[0], -(span[1] - span[0])))
    kept = []
    used_spans = set()
    for start, end, token in spans:
        covered = any(s <= start and end <= e and (e - s) > (end - start) for s, e, _ in spans)
        if covered or (start, end) in used_spans:
            continue
        used_spans.add((start, end))
        kept.append((start, token))
    seen, result = set(), []
    for _, token in kept:
        if token not in seen:
            seen.add(token)
            result.append(token)
    return result


def _strip_specs_from_text(text: str):
    """从文本中剥离规格片段，返回（剩余文本，规格列表）"""
    specs = _extract_specs(text)
    if not specs:
        return (text or "").strip(), []
    cleaned = text or ""
    for token in specs:
        cleaned = cleaned.replace(token, "")
    cleaned = re.sub(r"[，,；;、\s]+", "，", cleaned).strip("，")
    return cleaned, specs


def _is_spec_fragment(text: str) -> bool:
    return bool(_extract_specs(text))


def _merge_params(params: str, items: list) -> str:
    existing = [item.strip() for item in re.split(r"[，,；;、\n]+", params or "") if item.strip()]
    for item in items:
        if item and not any(item in existing_item for existing_item in existing):
            existing.append(item)
    return "；".join(existing)


def _split_points_params(selling_points: str, params: str):
    """把卖点里的规格挪到参数；支持无分隔符长句（先拆规格再保留功效描述）。"""
    selling_points = _normalize_width((selling_points or "").strip())
    params = _normalize_width((params or "").strip())
    if not selling_points:
        return selling_points, params
    parts = [part.strip() for part in re.split(r"[，,；;、\n]+", selling_points) if part.strip()]
    keep, move = [], []
    for part in parts:
        has_spec = _is_spec_fragment(part)
        has_benefit = _looks_like_benefit(part)
        if has_spec and not has_benefit:
            move.extend(_extract_specs(part) or [part])
        elif has_spec and has_benefit:
            cleaned, specs = _strip_specs_from_text(part)
            move.extend(specs)
            if cleaned:
                keep.append(cleaned)
        else:
            keep.append(part)
    if not move:
        return selling_points, params
    return "，".join(keep).strip("，"), _merge_params(params, move)


def _normalize(data: dict) -> dict:
    """字段规整：枚举精确匹配，匹配不上留空，绝不猜测"""
    intent = _clean_str(data.get("intent"))
    if intent not in ("generate", "consult"):
        intent = "consult"
    category = _clean_str(data.get("category"))
    if category not in CATEGORIES:
        category = ""
    platform = _clean_str(data.get("platform"))
    if platform not in PLATFORMS:
        platform = ""
    market = _clean_str(data.get("market"))
    if market not in MARKETS:
        market = ""
    languages = []
    raw_languages = data.get("languages")
    if isinstance(raw_languages, list):
        for item in raw_languages:
            lang = _clean_str(item)
            if lang in LANGUAGES and lang not in languages:
                languages.append(lang)
    values = {"category": category, "platform": platform, "market": market, "languages": languages}
    inferred = []
    raw_inferred = data.get("inferred")
    if isinstance(raw_inferred, list):
        for item in raw_inferred:
            field = _clean_str(item)
            # 只保留真正有值的可推断字段，避免「标了推断但字段为空」
            if field in INFERRED_FIELDS and field not in inferred and values.get(field):
                inferred.append(field)
    selling_points, params = _split_points_params(_clean_str(data.get("selling_points")), _clean_str(data.get("params")))
    return {
        "intent": intent,
        "product": _clean_str(data.get("product")),
        "category": category,
        "platform": platform,
        "market": market,
        "languages": languages,
        "selling_points": selling_points,
        "params": params,
        "note": _clean_str(data.get("note")),
        "inferred": inferred,
    }


def _strip_code_fence(text: str) -> str:
    """去掉 ``` 包裹（```json ... ``` 或 ``` ... ```）"""
    text = text.strip()
    if not text.startswith("```"):
        return text
    lines = text.split("\n")
    if len(lines) >= 2 and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1])
    return "\n".join(lines[1:])


def _extract_braces(text: str) -> str:
    """截取首个 { 到最后一个 } 之间的内容（应对前后带说明文字）"""
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return ""
    return text[start:end + 1]


def _parse_json_object(raw: str) -> Optional[dict]:
    """JSON 四级容错：直解析 → 去 ``` → 截取 {}；全失败返回 None"""
    candidates = [raw.strip(), _strip_code_fence(raw), _extract_braces(raw)]
    for text in candidates:
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(data, dict):
            return data
    return None


# ---------- 演示模式：规则解析（不调模型也能填表） ----------
_PLATFORM_ALIASES = (
    ("Amazon", ("亚马逊", "amazon")),
    ("TikTok Shop", ("tiktok", "抖音")),
    ("Shopee", ("shopee", "虾皮")),
    ("Temu", ("temu", "拼多多跨境")),
    ("AliExpress", ("速卖通", "aliexpress")),
    ("eBay", ("ebay", "易贝")),
    ("Walmart", ("沃尔玛", "walmart")),
    ("Lazada", ("lazada",)),
    ("Mercado Libre", ("美客多", "mercado")),
    ("Rakuten", ("乐天", "rakuten")),
    ("Coupang", ("酷澎", "coupang")),
    ("独立站", ("独立站", "自建站", "shopify")),
)

_LANGUAGE_ALIASES = (
    ("English", ("英语", "英文", "english")),
    ("Deutsch", ("德语", "德文", "deutsch", "german")),
    ("Français", ("法语", "法文", "français", "french")),
    ("Español", ("西班牙语", "西语", "español", "spanish")),
    ("日本語", ("日语", "日文", "japanese")),
    ("한국어", ("韩语", "韩文", "korean")),
    ("العربية", ("阿拉伯语", "阿语", "arabic")),
    ("ไทย", ("泰语", "thai")),
    ("Italiano", ("意大利语", "italiano", "italian")),
    ("Português", ("葡萄牙语", "português", "portuguese")),
    ("Türkçe", ("土耳其语", "turkish")),
    ("Tiếng Việt", ("越南语", "vietnamese")),
    ("Bahasa Indonesia", ("印尼语", "indonesian")),
    ("Bahasa Melayu", ("马来语", "malay")),
    ("Nederlands", ("荷兰语", "dutch")),
    ("Polski", ("波兰语", "polish")),
    ("Русский", ("俄语", "russian", "русский")),
    ("Українська", ("乌克兰语", "ukrainian", "українська")),
    ("Čeština", ("捷克语", "czech")),
    ("Română", ("罗马尼亚语", "romanian")),
    ("Magyar", ("匈牙利语", "hungarian")),
    ("Ελληνικά", ("希腊语", "greek")),
    ("עברית", ("希伯来语", "hebrew")),
    ("हिन्दी", ("印地语", "hindi")),
    ("বাংলা", ("孟加拉语", "bengali")),
    ("اردو", ("乌尔都语", "urdu")),
    ("فارسی", ("波斯语", "persian", "farsi")),
    ("Kiswahili", ("斯瓦希里语", "swahili")),
    ("Svenska", ("瑞典语", "swedish")),
    ("Dansk", ("丹麦语", "danish")),
    ("Norsk", ("挪威语", "norwegian")),
    ("Suomi", ("芬兰语", "finnish")),
)

_MARKET_DEFAULT_LANG = {
    "美国": "English", "加拿大": "English", "英国": "English", "澳大利亚": "English",
    "新西兰": "English", "新加坡": "English", "菲律宾": "English", "印度": "English",
    "德国": "Deutsch", "法国": "Français", "意大利": "Italiano",
    "西班牙": "Español", "墨西哥": "Español", "荷兰": "Nederlands", "波兰": "Polski",
    "日本": "日本語", "韩国": "한국어", "沙特阿拉伯": "العربية", "阿联酋": "العربية",
    "泰国": "ไทย", "越南": "Tiếng Việt", "印度尼西亚": "Bahasa Indonesia",
    "马来西亚": "Bahasa Melayu", "巴西": "Português", "土耳其": "Türkçe",
    "埃及": "العربية", "摩洛哥": "العربية", "秘鲁": "Español", "阿根廷": "Español",
    "巴基斯坦": "اردو", "孟加拉国": "বাংলা", "俄罗斯": "Русский", "乌克兰": "Українська",
    "瑞典": "Svenska", "以色列": "עברית",
}

_CATEGORY_WORDS = (
    ("3C电子", ("充电宝", "移动电源", "蓝牙耳机", "耳机", "手机壳", "数据线", "充电器", "机械键盘", "键盘", "鼠标", "相机", "运动相机", "蓝牙音箱", "音箱", "显示器", "笔记本电脑", "平板", "智能手表", "手环", "投影仪", "摄像头", "行车记录仪", "扫地机器人", "无人机", "电动滑板车", "路由器", "移动硬盘", "u盘", "电子书", "打印机", "数码", "电子")),
    ("美妆个护", ("口红", "唇膏", "面膜", "护肤", "防晒霜", "防晒", "洗面奶", "精华", "眼影", "粉底", "香水", "洗发水", "沐浴露", "电动牙刷", "牙刷", "剃须刀", "假发", "美甲", "纹身贴", "美容仪", "脱毛仪", "身体乳", "眼霜", "美妆", "个护")),
    ("母婴玩具", ("奶瓶", "纸尿裤", "尿不湿", "婴儿推车", "安全座椅", "辅食机", "吸奶器", "婴儿", "母婴", "玩具", "积木", "拼图", "童车", "童装")),
    ("医疗器械", ("血糖仪", "血压计", "体温计", "雾化器", "制氧机", "轮椅", "血氧仪", "助听器", "医疗器械", "医用")),
    ("宠物用品", ("宠物", "猫粮", "狗粮", "猫砂", "猫爬架", "牵引绳", "宠物碗", "鱼缸", "鸟笼", "宠物推车")),
    ("服饰鞋包", ("连衣裙", "羽绒服", "卫衣", "毛衣", "风衣", "短裤", "泳衣", "睡衣", "西装", "马甲", "围巾", "手套", "腰带", "裙", "T恤", "衬衫", "外套", "牛仔裤", "裤子", "内衣", "袜子", "帽子", "衣服", "服装", "运动鞋", "鞋", "靴子")),
    ("皮具箱包", ("双肩包", "背包", "行李箱", "钱包", "手提包", "单肩包", "箱包", "皮具")),
    ("食品饮料", ("食品", "零食", "饮料", "咖啡豆", "咖啡", "茶叶", "坚果", "饼干", "糖果", "巧克力", "奶粉", "保健品", "维生素", "蜂蜜", "燕窝")),
    ("汽车用品", ("车载支架", "手机支架", "车载", "行车记录仪", "车充", "座套", "脚垫", "胎压计", "洗车机", "雨刮", "汽车")),
    ("五金工具", ("电钻", "扳手", "螺丝刀", "锤子", "卷尺", "水平仪", "电锯", "角磨机", "焊机", "梯子", "工具箱", "五金", "工具")),
    ("办公文具", ("中性笔", "钢笔", "铅笔", "文件夹", "打印纸", "订书机", "胶带", "便签", "白板", "笔记本", "文具", "办公")),
    ("珠宝饰品", ("项链", "戒指", "耳环", "手链", "胸针", "脚链", "珠宝", "饰品", "手表")),
    ("运动健身", ("瑜伽垫", "哑铃", "跑步机", "跳绳", "拉力器", "护膝", "健身车", "划船机", "拳击手套", "游泳镜", "泳镜", "健身", "运动")),
    ("园艺工具", ("花盆", "园艺", "铲子", "修剪", "浇水壶", "割草机", "喷壶", "种子", "花园")),
    ("家居生活", ("保温杯", "水杯", "杯子", "保温壶", "收纳", "收纳箱", "厨具", "锅", "空气炸锅", "电饭煲", "破壁机", "料理机", "咖啡机", "电热水壶", "餐具", "饭盒", "台灯", "小夜灯", "吊灯", "吸顶灯", "灯", "吹风机", "卷发棒", "按摩仪", "足浴盆", "加湿器", "除螨仪", "净水器", "电风扇", "取暖器", "电热毯", "蚊帐", "窗帘", "四件套", "枕头", "被子", "雨伞", "毛巾", "床品", "抱枕", "地毯", "花瓶", "垃圾桶", "衣架")),
    ("家具家居", ("沙发", "椅子", "办公椅", "桌子", "餐桌", "床架", "衣柜", "书架", "茶几", "鞋柜", "电视柜", "家具")),
    ("户外运动", ("帐篷", "睡袋", "登山杖", "登山包", "钓鱼竿", "滑雪板", "头盔", "护具", "骑行服", "露营", "野餐", "户外")),
)

_PRODUCT_WORDS = (
    "保温杯", "水杯", "保温壶", "充电宝", "移动电源", "蓝牙耳机", "耳机", "手机壳", "数据线",
    "机械键盘", "键盘", "鼠标", "相机", "运动相机", "蓝牙音箱", "音箱", "显示器", "笔记本电脑", "平板电脑", "平板",
    "智能手表", "手环", "投影仪", "摄像头", "行车记录仪", "扫地机器人", "无人机", "电动滑板车",
    "双肩包", "背包", "行李箱", "钱包", "手提包", "手机支架", "车载支架",
    "连衣裙", "羽绒服", "卫衣", "毛衣", "风衣", "短裤", "泳衣", "泳镜", "睡衣", "西装", "T恤", "衬衫", "外套", "牛仔裤", "运动鞋", "靴子", "帽子", "围巾",
    "口红", "面膜", "防晒霜", "洗面奶", "洗发水", "香水", "电动牙刷", "剃须刀", "假发", "美容仪", "脱毛仪",
    "奶瓶", "辅食机", "纸尿裤", "婴儿推车", "安全座椅", "玩具", "积木", "拼图",
    "猫粮", "狗粮", "猫砂", "猫砂盆", "宠物碗", "鱼缸", "猫爬架",
    "瑜伽垫", "哑铃", "跑步机", "跳绳", "健身车", "划船机", "拳击手套", "头盔",
"血糖仪", "血压计", "体温计", "血氧仪",
    "电钻", "扳手", "螺丝刀", "卷尺", "电锯", "角磨机",
    "中性笔", "钢笔", "笔记本", "文件夹", "订书机", "打印纸", "收纳盒", "收纳箱",
    "项链", "戒指", "耳环", "手链", "胸针", "手表",
    "花盆", "浇水壶", "割草机", "喷壶",
    "咖啡豆", "咖啡", "茶叶", "坚果", "巧克力", "蜂蜜", "维生素",
    "空气炸锅", "电饭煲", "破壁机", "咖啡机", "电热水壶", "吹风机", "卷发棒", "按摩仪", "加湿器", "净水器", "电风扇", "取暖器", "电热毯", "四件套", "枕头", "被子",
    "台灯", "小夜灯", "吊灯", "吸顶灯", "雨伞", "饭盒", "锅",
    "车载冰箱", "车载吸尘器", "吸尘器", "办公椅",
    "帐篷", "睡袋", "登山杖", "钓鱼竿", "滑雪板",
)

_PRODUCT_EN_ALIASES = (
    ("yoga mat", "瑜伽垫"), ("power bank", "充电宝"), ("earbuds", "蓝牙耳机"),
    ("headphones", "蓝牙耳机"), ("backpack", "背包"), ("dress", "连衣裙"),
    ("pet bowl", "宠物碗"), ("t-shirt", "T恤"), ("smart watch", "智能手表"),
    ("watch", "手表"), ("table lamp", "台灯"), ("lamp", "台灯"),
    ("keyboard", "键盘"), ("mouse", "鼠标"), ("camera", "相机"), ("tent", "帐篷"),
    ("water bottle", "水杯"), ("air fryer", "空气炸锅"), ("rice cooker", "电饭煲"),
    ("robot vacuum", "扫地机器人"), ("drone", "无人机"), ("stroller", "婴儿推车"),
    ("wig", "假发"), ("fishing rod", "钓鱼竿"), ("necklace", "项链"),
    ("lipstick", "口红"), ("sunscreen", "防晒霜"), ("baby bottle", "奶瓶"),
    ("cat food", "猫粮"), ("dog food", "狗粮"), ("office chair", "办公椅"),
    ("sofa", "沙发"), ("desk", "桌子"),
)
_NEGATIVE_WORDS = ("不想", "不要", "不卖", "别卖", "不需要", "不用", "不打算", "无意")

_GENERATE_WORDS = ("生成", "写", "做", "上架", "卖", "出报告", "出文案", "帮我", "优化")
_QUESTION_WORDS = ("怎么", "如何", "能不能", "是否", "为什么", "咋", "啥", "什么", "吗", "?", "？")


def _demo_intent(text: str) -> dict:
    """演示模式规则解析：不调模型也能识别平台/市场/语言/品类/产品，并拆分卖点与参数"""
    text = _normalize_width(text)
    lowered = text.lower()

    platform = ""
    for name, aliases in _PLATFORM_ALIASES:
        if any(alias in lowered for alias in aliases):
            platform = name
            break

    market = next((name for name in MARKETS if name in text), "")
    if not market:
        for alias, full in (("印尼", "印度尼西亚"), ("马来", "马来西亚"), ("澳洲", "澳大利亚"), ("沙特", "沙特阿拉伯")):
            if alias in text:
                market = full
                break
    if not market:
        for name, pattern in (
            ("美国", r"(?<![A-Za-z0-9])(?:us|usa|america)(?![A-Za-z0-9])"),
            ("英国", r"(?<![A-Za-z0-9])(?:uk|britain)(?![A-Za-z0-9])"),
            ("德国", r"(?<![A-Za-z0-9])germany(?![A-Za-z0-9])"),
            ("法国", r"(?<![A-Za-z0-9])france(?![A-Za-z0-9])"),
            ("意大利", r"(?<![A-Za-z0-9])italy(?![A-Za-z0-9])"),
            ("西班牙", r"(?<![A-Za-z0-9])spain(?![A-Za-z0-9])"),
            ("日本", r"(?<![A-Za-z0-9])japan(?![A-Za-z0-9])"),
            ("韩国", r"(?<![A-Za-z0-9])korea(?![A-Za-z0-9])"),
            ("加拿大", r"(?<![A-Za-z0-9])canada(?![A-Za-z0-9])"),
            ("澳大利亚", r"(?<![A-Za-z0-9])australia(?![A-Za-z0-9])"),
            ("墨西哥", r"(?<![A-Za-z0-9])mexico(?![A-Za-z0-9])"),
            ("巴西", r"(?<![A-Za-z0-9])brazil(?![A-Za-z0-9])"),
            ("印度", r"(?<![A-Za-z0-9])india(?![A-Za-z0-9])"),
        ):
            if re.search(pattern, lowered):
                market = name
                break

    languages = [name for name, aliases in _LANGUAGE_ALIASES if any(alias in lowered for alias in aliases)]
    inferred = []
    if not languages and market in _MARKET_DEFAULT_LANG:
        languages = [_MARKET_DEFAULT_LANG[market]]
        inferred.append("languages")

    category = ""
    best_len = 0
    for name, words in _CATEGORY_WORDS:
        for word in words:
            if word in text and len(word) > best_len:
                best_len = len(word)
                category = name

    product = ""
    for word in _PRODUCT_WORDS:
        if word in text and len(word) > len(product):
            product = word
    if not product:
        for en, zh in _PRODUCT_EN_ALIASES:
            if en in lowered:
                product = zh
                break
    if not category and product:
        for name, words in _CATEGORY_WORDS:
            if product in words:
                category = name
                break

    spec_source = text.replace(product, "") if product else text
    selling_points, params = _split_points_params(spec_source, "")
    filler_words = ["帮我", "生成", "写", "做", "上架", "卖", "一份", "报告", "文案", "到", "在", "要", "婴儿", "儿童"]
    noise_for_check = filler_words + ([product] if product else []) + ["材质", "规格", "参数", "型号", "重量", "容量", "尺寸", "送"]
    kept = []
    for part in re.split(r"[，,；;、\s]+", selling_points):
        if not part:
            continue
        check = part
        for item in noise_for_check:
            if item:
                check = check.replace(item, "")
        check = re.sub(r"[/+×]+", "", check)
        if check and _looks_like_benefit(check):
            kept.append(check)
    selling_points = "，".join(kept)

    alias_noise = []
    for name, aliases in _PLATFORM_ALIASES:
        if name == platform:
            alias_noise.extend(aliases)
    for name, aliases in _LANGUAGE_ALIASES:
        if name in languages:
            alias_noise.extend(aliases)
    if market:
        alias_noise.append(market)
    for alias in alias_noise:
        selling_points = selling_points.replace(alias, "")
    selling_points = re.sub(r"[，,；;、\s]+", "，", selling_points).strip("，")

    has_generate = any(word in text for word in _GENERATE_WORDS) or any(
        word in lowered for word in ("sell", "write", "create", "generate", "launch", "help me")
    )
    is_question = any(word in text for word in _QUESTION_WORDS)
    is_negative = any(word in text for word in _NEGATIVE_WORDS)
    intent = "generate" if has_generate and not is_question and not is_negative else "consult"
    if intent == "generate" and not (product or category or selling_points or params):
        # 没识别出任何实质内容（如「卖到欧洲」）时不进入生成，避免空表单
        intent = "consult"

    note_parts = []
    if not category: note_parts.append("类目")
    if not product: note_parts.append("产品")
    if not platform: note_parts.append("平台")
    if not market: note_parts.append("站点")
    note = ("没听出：" + "、".join(note_parts)) if note_parts else ""

    return {
        "intent": intent,
        "product": product,
        "category": category,
        "platform": platform,
        "market": market,
        "languages": languages,
        "selling_points": selling_points,
        "params": params,
        "note": note,
        "inferred": inferred,
    }


@router.post("/api/parse-intent")
def parse_intent(req: ParseIntentRequest, request: Request):
    """一句话解析：先判演示模式，正常模式调 intent prompt 并做 JSON 容错"""
    text = (req.text or "").strip()
    if not text:
        return JSONResponse(status_code=400, content={"error": "请先输入需求描述"})
    if len(text) > MAX_TEXT_LEN:
        return JSONResponse(status_code=400, content={"error": "描述太长了，请精简到 200 字以内"})

    forced = request.headers.get("X-Force-Mode", "").strip().lower() == "demo"
    cfg = llm_config.resolve_llm_config(request)
    if forced or not llm_config.text_ready(cfg):
        return {**_demo_intent(text), "demo": True}

    agent_cfg = cfg if cfg.get("from_header") else None
    try:
        raw = agents.call_llm(agents.load_prompt("intent"), text, temperature=0, cfg=agent_cfg)
    except Exception:
        # 模型调用失败不抛 500：返回空结果，前端可退回咨询路径
        return _empty_result(FAIL_NOTE)
    data = _parse_json_object(raw)
    if data is None:
        return _empty_result(FAIL_NOTE)
    return _normalize(data)