"""M24c 合规扫描官方源配置：4 个官方公开 HTTPS 页面（无登录 / 付费墙）。

每项字段：id / kind(certification|requirement) / title / url(https:// 开头) /
market / skill_keywords。skill_keywords 用于把来源变化匹配到受影响的 Skill
（按 skill 的 id 或 name 含关键字判定，大小写不敏感）。
"""
from __future__ import annotations

COMPLIANCE_SOURCES: list[dict] = [
    {
        "id": "gpsr-eur-lex",
        "kind": "requirement",
        "title": "General Product Safety Regulation (EU) 2023/988 - EUR-Lex",
        "url": "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32023R0988",
        "market": "EU",
        "skill_keywords": ["gpsr", "product safety", "certification", "compliance", "translate"],
    },
    {
        "id": "fcc-equipment-authorization",
        "kind": "certification",
        "title": "FCC Equipment Authorization - fcc.gov",
        "url": "https://www.fcc.gov/equipment-authorization",
        "market": "US",
        "skill_keywords": ["fcc", "equipment authorization", "certification", "compliance"],
    },
    {
        "id": "cnca-ccc",
        "kind": "certification",
        "title": "国家认监委（CNCA）CCC 认证公告 - cnca.gov.cn",
        "url": "https://www.cnca.gov.cn/",
        "market": "CN",
        "skill_keywords": ["ccc", "认证", "certification", "compliance", "translate"],
    },
    {
        "id": "gpsr-commission",
        "kind": "requirement",
        "title": "General Product Safety Regulation (GPSR) - European Commission",
        "url": "https://commission.europa.eu/energy-climate-change-environment/standards-goods-and-services/product-safety/general-product-safety-regulation-gpsr_en",
        "market": "EU",
        "skill_keywords": ["gpsr", "product safety", "market surveillance", "compliance"],
    },
]