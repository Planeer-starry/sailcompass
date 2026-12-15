"""受限工具注册中心（3.0）。

Planner 可调度工具的唯一对外元数据来源：`planner.REGISTRY` 的依赖/顺序仍是执行唯一依据，
这里补全对外描述的字段（display_name / description / input_schema / output_schema /
required_permissions / side_effect_level / approval_required / timeout_seconds /
estimated_cost / enabled / version）。

- enabled=True：Planner 可调度的受限工具（读取类 + 四 Agent）。
- enabled=False：已有业务服务只做目录登记，**未接入受限计划执行**；不能把模型文本当成执行结果。
- estimated_cost 未知一律为 None（不估算、不编造金额）。
"""
from __future__ import annotations

from .planner import REGISTRY, REPORT

PROTOCOL = "sailcompass.tool-call/1"
CATALOG_VERSION = "1"

_READ_INPUT = {
    "type": "object",
    "properties": {"source": {"type": "string", "enum": ["current_project"]}},
    "required": ["source"], "additionalProperties": False,
}
_AGENT_INPUT = dict(_READ_INPUT)
_TEXT_OUTPUT = {
    "type": "object",
    "properties": {"tool": {"type": "string"}, "text": {"type": "string"},
                   "citations": {"type": "array", "items": {"type": "object"}}},
    "required": ["tool", "text"],
}

# 每个已接入 planner 的工具：对外字段（按 planner.REGISTRY 的顺序生成）
_ENABLED_META = {
    "project.read": {"description": "读取当前商品项目的基础资料（商品名称/市场/平台/类目/卖点/规格）。",
                     "timeout_seconds": 5},
    "evidence.read": {"description": "在本人项目内检索资料/文档摘录/已核验规则并返回引用；无证据时返回空引用。",
                      "timeout_seconds": 10},
    "market.read": {"description": "读取当前版本的市场洞察报告摘录（非原始证据）。", "timeout_seconds": 5},
    "listing.read": {"description": "读取当前版本的 Listing 文案摘录。", "timeout_seconds": 5},
    "gallery.read": {"description": "统计当前项目已关联的可用商品图片数量。", "timeout_seconds": 5},
    "brand.read": {"description": "读取当前项目已保存的品牌运营方案。", "timeout_seconds": 5},
    "risk.read": {"description": "读取当前版本独立审查状态与待处理风险数量（只读）。", "timeout_seconds": 5},
    "product": {"description": "Agent 1：产品分析。生成一个版本，受流水线与审查约束。", "timeout_seconds": 300},
    "insight": {"description": "Agent 2：市场洞察（依赖 product）。", "timeout_seconds": 300},
    "listing": {"description": "Agent 3：Listing 优化（依赖 product、insight）。", "timeout_seconds": 300},
    "compliance": {"description": "Agent 4：独立质量与合规审查（依赖前三段，不可跳过）。", "timeout_seconds": 300},
}


def _entry(name: str) -> dict:
    tool = REGISTRY[name]
    meta = _ENABLED_META.get(name, {})
    return {
        "tool_name": name,
        "display_name": tool.label,
        "description": meta.get("description", tool.label),
        "input_schema": _AGENT_INPUT if tool.agent else _READ_INPUT,
        "output_schema": _TEXT_OUTPUT, "required_permissions": ["owner"],
        "side_effect_level": "generate" if tool.agent else "none",
        "approval_required": bool(tool.agent),
        "timeout_seconds": int(meta.get("timeout_seconds", 30)),
        "estimated_cost": None,
        "enabled": True,
        "version": CATALOG_VERSION,
        "dependencies": list(tool.requires),
        "kind": "agent" if tool.agent else "tool",
    }


# 已有服务但**未接入** Planner 受限执行：仅登记元数据（enabled=False），不声称可执行。
_CATALOG_ONLY = (
    ("competitor.analysis", "竞品分析", "竞品对比服务（对应「竞品分析」页面），尚未接入受限计划执行。", "read"),
    ("sales.forecast", "销量预测", "销量预测服务，需要真实销量数据；尚未接入受限计划执行。", "read"),
    ("profit.calculate", "利润计算", "选品利润计算器，尚未接入受限计划执行。", "read"),
    ("warehouse.risk", "仓库风险", "仓库库存与补货规划服务，尚未接入受限计划执行。", "read"),
    ("translate.text", "多语言翻译", "翻译服务，尚未接入受限计划执行。", "generate"),
    ("brand.operations", "品牌运营", "品牌运营方案服务，尚未接入受限计划执行。", "generate"),
    ("image.generate", "智能生图", "智能生图服务（需用户确认后调用付费模型），尚未接入受限计划执行。", "generate"),
    ("certificate.verify", "证书核验", "证书 OCR / 人工复核服务，尚未接入受限计划执行。", "read"),
    ("report.export", "报告导出", "报告导出（docx/pdf/md），仍需通过服务端正式导出门禁。", "generate"),
    ("product.selection", "智能选品", "选品与机会评分服务，尚未接入受限计划执行。", "read"),
)


def catalog(include_disabled: bool = True) -> list[dict]:
    rows = [_entry(name) for name in REGISTRY]
    if include_disabled:
        for name, label, description, side_effect in _CATALOG_ONLY:
            rows.append({
                "tool_name": name, "display_name": label, "description": description,
                "input_schema": None, "output_schema": None, "required_permissions": ["owner"],
                "side_effect_level": side_effect, "approval_required": side_effect != "read",
                "timeout_seconds": None, "estimated_cost": None, "enabled": False,
                "version": CATALOG_VERSION, "dependencies": [], "kind": "catalog_only",
                "unavailable_reason": "尚未接入受限计划执行（请在对应工具页面使用）",
            })
    return rows


def get_tool(tool_name: str) -> dict | None:
    if tool_name in REGISTRY:
        return _entry(tool_name)
    for name, label, description, side_effect in _CATALOG_ONLY:
        if name == tool_name:
            return {"tool_name": name, "display_name": label, "description": description,
                    "input_schema": None, "output_schema": None, "required_permissions": ["owner"],
                    "side_effect_level": side_effect, "approval_required": side_effect != "read",
                    "timeout_seconds": None, "estimated_cost": None, "enabled": False,
                    "version": CATALOG_VERSION, "dependencies": [], "kind": "catalog_only",
                    "unavailable_reason": "尚未接入受限计划执行（请在对应工具页面使用）"}
    return None


def validate_arguments(tool_name: str, arguments: dict) -> list[str]:
    """校验工具入参（当前协议只有 source=current_project）。返回错误字符串列表。"""
    spec = get_tool(tool_name)
    if spec is None:
        return ["UNKNOWN_TOOL: 工具未注册"]
    if not spec.get("enabled"):
        return ["TOOL_DISABLED: 工具未接入受限计划执行"]
    if not isinstance(arguments, dict):
        return ["INVALID_ARGUMENTS: 参数必须是对象"]
    schema = spec.get("input_schema") or {}
    errors = []
    for key in schema.get("required") or []:
        if key not in arguments:
            errors.append(f"MISSING_ARGUMENT: {key}")
    allowed = set((schema.get("properties") or {}).keys())
    for key in arguments:
        if key not in allowed:
            errors.append(f"UNKNOWN_ARGUMENT: {key}")
    source = arguments.get("source")
    if source is not None and source not in ("current_project",):
        errors.append("INVALID_ARGUMENT: source 只允许 current_project")
    return errors


def summary() -> dict:
    rows = catalog()
    return {"catalog_version": CATALOG_VERSION, "protocol": PROTOCOL,
            "total": len(rows), "enabled": sum(1 for row in rows if row["enabled"]),
            "disabled": sum(1 for row in rows if not row["enabled"]),
            "report_pipeline": list(REPORT)}
