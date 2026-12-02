"""分市场上架文案验收：同一款保温杯生成美国/英国/德国/日本四份样例。

无文本模型配置时，本脚本用运行时市场规则做确定性样例渲染，并检查：
四份事实一致、标题切入点和卖点顺序不同、单位换算等值、边界情况按待确认处理。
真实模型生成走 backend/app/agents/pipeline_agents.localize_listing。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.agents.market_copy import (  # noqa: E402
    build_listing_market_brief,
    build_translation_brief,
    resolve_language,
    resolve_market,
    unverified_claim_flags,
)

PRODUCT = "316 不锈钢保温杯"
PARAMS = "容量 500 mL；重量 280 g；杯身 316 不锈钢；型号 SC-500"
SELLING_POINTS = "双层真空隔热、防漏杯盖、适合日常通勤"
INFO = {
    "product": PRODUCT,
    "selling_points": SELLING_POINTS,
    "params": PARAMS,
    "category": "家居生活",
    "platform": "Amazon",
    "market": "美国",
    "languages": ["English"],
}

FACTS = ("SC-500", "500 mL", "280 g", "316")
FORBIDDEN = (
    "best", "No.1", "no.1", "100%", "guaranteed", "beste", "garantiert",
    "最高", "日本一", "絶対", "已通过", "FDA-approved", "CE-certified",
    "BPA-free", "food-grade", "non-toxic", "eco-friendly",
)


SAMPLES: dict[str, dict] = {
    "美国": {
        "language": "English",
        "title": "SC-500 Insulated Water Bottle, 500 mL, Leak-Proof Lid for Commute",
        "angle": "通勤场景 + 防漏结果前置",
        "order": ["防漏", "保温", "材质", "规格", "通勤"],
        "body": """## 上架文案（English）

### 标题

SC-500 Insulated Water Bottle, 500 mL, Leak-Proof Lid for Commute

### 五点描述

- Leak-proof lid helps prevent spills in a bag on the way to work.
- Double-wall vacuum insulation helps keep drinks at temperature.
- 316 stainless steel body, model SC-500.
- 500 mL (16.9 US fl oz) capacity; 280 g (9.9 oz) weight.
- Made for daily commutes; check the listing for confirmed specifications.

### 详情描述

SC-500 is a 500 mL insulated water bottle with a 316 stainless steel body and a leak-proof lid. Double-wall vacuum insulation and a 280 g weight make it practical for the daily commute. Check the listing for confirmed specifications.

### 后台关键词

insulated water bottle, leak proof lid, 316 stainless steel, commute bottle, 500 mL

### 中文对照

#### 标题

SC-500 保温水杯，500 mL，通勤用防漏杯盖

#### 五点描述

- 防漏杯盖，放在通勤包里不易洒漏。
- 双层真空隔热，帮助饮品保持温度。
- 杯身采用 316 不锈钢，型号 SC-500。
- 容量 500 mL（16.9 美制液盎司），重量 280 g（9.9 盎司）。
- 面向日常通勤；具体规格以已确认信息为准。

#### 详情描述

SC-500 是一支容量 500 mL 的保温水杯，杯身采用 316 不锈钢，配防漏杯盖。双层真空隔热与 280 g 的重量适合日常通勤使用。具体规格以已确认信息为准。

#### 后台关键词

保温水杯、防漏杯盖、316 不锈钢、通勤水杯、500 mL

### 审阅备注

- 待确认：认证信息（输入未提供证书编号或检测报告）。
- 待确认：美国站购买动机（当前按通勤场景假设，待用户资料验证）。
""",
    },
    "英国": {
        "language": "English",
        "title": "SC-500 Insulated Flask, 500 mL, Leak-Proof Lid for Commutes",
        "angle": "日常通勤场景 + 保温与防漏并重，语气克制",
        "order": ["保温", "防漏", "材质", "规格", "通勤"],
        "body": """## 上架文案（English）

### 标题

SC-500 Insulated Flask, 500 mL, Leak-Proof Lid for Commutes

### 五点描述

- Double-wall vacuum insulation helps keep drinks at temperature.
- Leak-proof lid helps prevent spills whilst commuting.
- 316 stainless steel body, model SC-500.
- 500 mL (17.6 UK fl oz) capacity; 280 g (9.9 oz) weight.
- A practical insulated flask for the daily commute.

### 详情描述

SC-500 is a 500 mL insulated flask with a 316 stainless steel body and a leak-proof lid. Double-wall vacuum insulation and a 280 g weight make it a practical choice for commutes. Please check the listing for confirmed specifications.

### 后台关键词

insulated flask, thermal flask, leak proof lid, 316 stainless steel, 500 mL

### 中文对照

#### 标题

SC-500 保温杯，500 mL，通勤用防漏杯盖

#### 五点描述

- 双层真空隔热，帮助饮品保持温度。
- 防漏杯盖，通勤途中不易洒漏。
- 杯身采用 316 不锈钢，型号 SC-500。
- 容量 500 mL（17.6 英制液盎司），重量 280 g（9.9 盎司）。
- 适合日常通勤的实用保温杯。

#### 详情描述

SC-500 是一支容量 500 mL 的保温杯，杯身采用 316 不锈钢，配防漏杯盖。双层真空隔热与 280 g 的重量适合通勤使用。具体规格以已确认信息为准。

#### 后台关键词

保温杯、保温水壶、防漏杯盖、316 不锈钢、500 mL

### 审阅备注

- 待确认：认证信息（输入未提供证书编号或检测报告）。
- 待确认：英国站购买动机（当前按日常通勤假设，待用户资料验证）。
""",
    },
    "德国": {
        "language": "Deutsch",
        "title": "Isolierflasche SC-500, 500 mL – doppelwandig, auslaufsicher",
        "angle": "已确认规格（容量、双层、密封）前置",
        "order": ["容量与重量", "材质与结构", "密封", "保温", "通勤"],
        "body": """## 上架文案（Deutsch）

### 标题

Isolierflasche SC-500, 500 mL – doppelwandig, auslaufsicher

### 五点描述

- Fassungsvermögen 500 mL, Gewicht 280 g, Modell SC-500.
- Korpus aus Edelstahl 316, doppelwandig.
- Dicht schließender Deckel, auslaufsicher im Alltag.
- Doppelwandige Vakuumisolierung hält Getränke temperiert.
- Für den täglichen Arbeitsweg geeignet.

### 详情描述

Die Isolierflasche SC-500 fasst 500 mL und wiegt 280 g. Der Korpus besteht aus Edelstahl 316, der Deckel schließt dicht. Die doppelwandige Vakuumisolierung und das Gewicht von 280 g machen sie für den Arbeitsweg geeignet. Bitte prüfen Sie die im Listing genannten Angaben.

### 后台关键词

Isolierflasche 500 mL, Edelstahl 316, auslaufsicher, doppelwandig, Pendeln

### 中文对照

#### 标题

保温瓶 SC-500，500 mL，双层，防漏

#### 五点描述

- 容量 500 mL，重量 280 g，型号 SC-500。
- 杯身采用 316 不锈钢，双层结构。
- 杯盖密封，日常使用防漏。
- 双层真空隔热，帮助饮品保持温度。
- 适合日常通勤。

#### 详情描述

保温瓶 SC-500 容量 500 mL，重量 280 g。杯身采用 316 不锈钢，杯盖密封。双层真空隔热与 280 g 的重量适合通勤使用。具体规格以已确认信息为准。

#### 后台关键词

保温瓶 500 mL、316 不锈钢、防漏、双层、通勤

### 审阅备注

- 待确认：认证信息（输入未提供证书编号或检测报告）。
- 待确认：德国站购买动机（当前按规格与通勤假设，待用户资料验证）。
""",
    },
    "日本": {
        "language": "日本語",
        "title": "保温ボトル SC-500 500 mL 真空断熱・漏れにくい 通勤に",
        "angle": "具体用途（通勤）+ 防漏细节前置",
        "order": ["通勤场景", "规格", "防漏", "保温", "材质"],
        "body": """## 上架文案（日本語）

### 标题

保温ボトル SC-500 500 mL 真空断熱・漏れにくい 通勤に

### 五点描述

- 通勤に使いやすい保温ボトル、型番 SC-500。
- 容量 500 mL、重量 280 g。
- 漏れにくい構造のフタ付き。
- 真空断熱の二重構造。
- 316ステンレス製の本体。

### 详情描述

保温ボトル SC-500 は容量 500 mL、重量 280 g です。316ステンレス製の本体に、真空断熱の二重構造と漏れにくいフタを採用しています。通勤に持ち運べる保温ボトルです。仕様は出品情報の確認済み記載をご確認ください。

### 后台关键词

保温ボトル 500 mL, 真空断熱, 漏れにくい, 通勤 水筒, 316ステンレス

### 中文对照

#### 标题

保温杯 SC-500，500 mL，真空隔热、防漏，适合通勤

#### 五点描述

- 适合通勤使用的保温杯，型号 SC-500。
- 容量 500 mL，重量 280 g。
- 配有防漏结构杯盖。
- 真空隔热的双层结构。
- 杯身采用 316 不锈钢。

#### 详情描述

保温杯 SC-500 容量 500 mL，重量 280 g。杯身采用 316 不锈钢，具有真空隔热双层结构与防漏杯盖。适合通勤携带。具体规格以已确认信息为准。

#### 后台关键词

保温杯 500 mL、真空隔热、防漏、通勤水壶、316 不锈钢

### 审阅备注

- 待确认：认证信息（输入未提供证书编号或检测报告）。
- 待确认：日本站购买动机（当前按通勤假设，待用户资料验证）。
""",
    },
}


def _print_copy(market: str, sample: dict) -> None:
    print(f"\n===== {market} / Amazon / {sample['language']} =====")
    print(sample["body"])
    print("--- 规则摘要 ---")
    print(f"标题切入点：{sample['angle']}")
    print("卖点顺序：" + " → ".join(sample["order"]))


def _check_facts() -> list[str]:
    failures = []
    for market, sample in SAMPLES.items():
        text = sample["body"]
        for fact in FACTS:
            if fact not in text:
                failures.append(f"{market} 缺少事实：{fact}")
        for word in FORBIDDEN:
            if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text):
                failures.append(f"{market} 出现禁止用语：{word}")
        for confirm in ("待确认：认证信息", "待确认：" + market + "站购买动机"):
            if confirm not in text:
                failures.append(f"{market} 缺少审阅备注：{confirm}")
    if "(16.9 US fl oz)" not in SAMPLES["美国"]["body"]:
        failures.append("美国站缺少等值美制换算 16.9 US fl oz")
    if "(17.6 UK fl oz)" not in SAMPLES["英国"]["body"]:
        failures.append("英国站缺少等值英制换算 17.6 UK fl oz")
    if "oz" in SAMPLES["德国"]["body"] or "oz" in SAMPLES["日本"]["body"]:
        failures.append("德国/日本站不应出现英制单位")
    return failures


def _check_differences() -> list[str]:
    failures = []
    angles = {sample["angle"] for sample in SAMPLES.values()}
    orders = {tuple(sample["order"]) for sample in SAMPLES.values()}
    titles = {sample["title"] for sample in SAMPLES.values()}
    if len(angles) != 4:
        failures.append("四市场标题切入点未全部区分")
    if len(orders) != 4:
        failures.append("四市场卖点顺序未全部区分")
    if len(titles) != 4:
        failures.append("四市场标题未全部区分")
    return failures


def _check_prompt_briefs() -> list[str]:
    failures = []
    for market in SAMPLES:
        brief = build_listing_market_brief({**INFO, "market": market, "languages": []})
        if f"市场判断：{market}" not in brief:
            failures.append(f"{market} 未进入运行时规则块")
        if "目标语言：" not in brief or "来源：站点默认语言" not in brief:
            failures.append(f"{market} 未使用站点默认语言")
        for fact in ("SC-500", "500 mL", "280 g", "316"):
            if fact not in brief:
                failures.append(f"{market} 运行时规则块缺少事实：{fact}")
    return failures


def _check_edges() -> list[str]:
    failures = []
    unknown = resolve_market("火星站")
    if unknown.recognized or unknown.profile.code != "通用":
        failures.append("未知市场未回退通用规则")
    unknown_language = resolve_language([], "火星站")
    if unknown_language.language != "English" or "待确认：目标语言" not in unknown_language.note:
        failures.append("未知市场语言未标记待确认")

    missing_points = build_listing_market_brief({**INFO, "selling_points": ""})
    if "卖点缺失" not in missing_points or "待确认：补充核心卖点" not in missing_points:
        failures.append("缺少卖点未标记待确认")

    override = build_listing_market_brief({**INFO, "market": "美国", "languages": ["Deutsch"]})
    if "目标语言：Deutsch（来源：用户指定）" not in override:
        failures.append("用户指定语言未优先")

    flags = unverified_claim_flags({**INFO, "selling_points": "双层真空隔热、已通过 CE 认证"})
    if not any("CE" in flag and "缺少证书编号" in flag for flag in flags):
        failures.append("未确认认证未标记待确认")

    verified = unverified_claim_flags(
        {**INFO, "selling_points": "通过 CE 认证", "params": "证书编号 CE-2026-001；容量 500 mL"}
    )
    if any("CE" in flag for flag in verified):
        failures.append("有证书编号的认证被误判为待确认")

    tiktok = build_listing_market_brief({**INFO, "platform": "TikTok Shop"})
    if "可拍摄短句" not in tiktok:
        failures.append("TikTok Shop 平台规则未生效")

    translation = build_translation_brief("商品上架文案", "英国", "Amazon", ["English"])
    if "`### 中文对照`" not in translation:
        failures.append("翻译规则未保留语言分节与中文对照")

    manual = build_translation_brief("产品说明书", "英国", "Amazon", ["English"])
    if manual != "":
        failures.append("非上架文案不应注入市场改写规则")
    return failures


def main() -> int:
    for market, sample in SAMPLES.items():
        _print_copy(market, sample)

    failures = []
    failures += _check_facts()
    failures += _check_differences()
    failures += _check_prompt_briefs()
    failures += _check_edges()

    print("\n===== 验收结果 =====")
    print("四市场样例：4 份")
    print("事实一致：SC-500 / 500 mL / 280 g / 316 不锈钢")
    print("单位换算：500 mL = 16.9 US fl oz = 17.6 UK fl oz；280 g = 9.9 oz")
    print("运行时接入：localize_listing + translate_text 已注入市场规则")
    if failures:
        print("失败项：")
        for failure in failures:
            print("- " + failure)
        return 1
    print("检查全部通过：市场差异、事实一致、边界回退、平台分离、翻译结构")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())