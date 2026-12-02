"""拍照录入演示数据：不调用任何模型的内置示例，纯数据、无 IO。"""


def demo_document_result() -> dict:
    """演示文档 OCR：返回含型号/数字/单位/认证编号的说明书片段。"""
    return {
        "text": (
            "便携式电动咖啡杯 使用说明书\n"
            "型号：CM-2000X\n"
            "额定电压：DC 5V\n"
            "额定功率：15W\n"
            "电池容量：3500mAh\n"
            "净重：420g\n"
            "认证编号：CE-2024-8891\n"
            "使用方法：首次使用前请充满电，加入不超过 300ml 的饮用水，旋紧杯盖后按启动键。\n"
            "注意事项：请勿放入微波炉加热；清洗时请勿将整机浸入水中超过 5 分钟。"
        ),
        "warnings": ["右下角批次号因反光无法辨认，请核对实物"],
        "demo": True,
    }


def demo_table_result() -> dict:
    """演示商品资料表：返回可核对的示例行，枚举值均为 catalog 标准值。"""
    return {
        "products": [
            {
                "label": "第 1 行 SKU-1001",
                "fields": {
                    "product": "不锈钢真空保温杯 500ml",
                    "selling_points": "24 小时长效保温、食品级 304 不锈钢、单手开合",
                    "params": "容量 500ml；材质 304 不锈钢；净重 320g",
                    "category": "家居生活",
                    "platform": "Amazon",
                    "market": "美国",
                    "languages": ["English", "Español"],
                },
                "uncertain": [],
                "evidence": {"product": "不锈钢真空保温杯 500ml"},
            },
            {
                "label": "第 2 行 SKU-1002",
                "fields": {
                    "product": "便携折叠户外露营椅",
                    "selling_points": "一秒收纳、承重 150kg、铝合金轻量支架",
                    "params": "展开尺寸 52×48×68cm；净重 1.8kg",
                    "category": "户外运动",
                    "platform": "TikTok Shop",
                    "market": "英国",
                    "languages": ["English", "Deutsch"],
                },
                "uncertain": [],
            },
        ],
        "warnings": [],
        "demo": True,
    }