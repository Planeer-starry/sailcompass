"""Deterministic intent compiler. Never evaluate arbitrary model or user code."""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Tool:
    label: str
    requires: tuple[str, ...] = ()
    agent: bool = False


REGISTRY = {
    "project.read": Tool("读取当前商品"),
    "evidence.read": Tool("检索项目资料与合规依据", ("project.read",)),
    "market.read": Tool("查看市场洞察", ("project.read",)),
    "listing.read": Tool("查看上架文案", ("project.read",)),
    "gallery.read": Tool("统计已关联的商品图片", ("project.read",)),
    "brand.read": Tool("读取品牌方案", ("project.read",)),
    "risk.read": Tool("核对当前版本审查状态", ("project.read",)),
    "product": Tool("商品分析", ("project.read",), True),
    "insight": Tool("市场洞察", ("product",), True),
    "listing": Tool("生成本地化 Listing", ("product", "insight"), True),
    "compliance": Tool("独立核验前三段", ("product", "insight", "listing"), True),
}
REPORT = ("project.read", "product", "insight", "listing", "compliance")
READS = {
    "evidence.read": "证据|依据|来源|规则|附件|规格|参数|检索",
    "market.read": "市场|调研|洞察|market",
    "listing.read": "listing|标题|文案|卖点",
    "gallery.read": "图片|图集|素材",
    "brand.read": "品牌|运营方案",
    "risk.read": "风险|合规|审查|核验|证据",
}


def compile_tools(intent: str) -> tuple[str, ...]:
    text = intent.strip().lower()
    if re.search(r"删除|发布|导出|跳过|绕过|免审|批准|执行代码|https?://|不(?:要|用)生成", text):
        raise ValueError("本入口仅支持查询项目或生成需审查的完整报告")
    if re.search(r"生图|(?:生成|制作|创建).*(?:图片|海报|主图|视频)|(?:查看|查询|读取|上次|已经).*生成|生成的|不要|不想", text):
        raise ValueError("请将查询与生成操作分开，生图请使用创作工具")
    if re.search(r"(?:生成|制作|重做|优化|撰写|写一|创建|重跑|generate|create).*?(?:报告|listing|上架文案|出海方案|标题|report)", text):
        return REPORT
    if re.search(r"生图|生成|制作|修改|重写|上传|发送|generate|create", text):
        raise ValueError("暂不支持该操作，请进入对应工具处理")
    reads = tuple(key for key, pattern in READS.items() if re.search(pattern, text))
    if not reads and not re.search("资料|商品|项目|规格|产品|product", text):
        raise ValueError("请说明要查阅的商品资料或要生成的报告")
    return ("project.read", *reads)


def validated_steps(names):
    seen = set()
    for name in names:
        if name not in REGISTRY or name in seen or not seen.issuperset(REGISTRY[name].requires):
            raise ValueError("未知工具、重复节点或缺少前置步骤")
        seen.add(name)
    if not names or names[0] != "project.read" or (
        any(REGISTRY[k].agent for k in names) and tuple(names) != REPORT
    ):
        raise ValueError("报告任务必须完整执行四阶段与独立审查")
    return [{"tool": k, "label": REGISTRY[k].label, "dependencies": list(REGISTRY[k].requires),
             "arguments": {"source": "current_project"}, "permission": "owner",
             "approval_required": REGISTRY[k].agent} for k in names]
