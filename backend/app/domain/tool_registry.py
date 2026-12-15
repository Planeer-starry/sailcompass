"""受限工具注册中心（3.0）——**唯一可信的工具定义来源**。

Planner（`planner.REGISTRY` 的依赖/顺序）、Function Calling（OpenAI tools JSON Schema）、
工具目录 API（`GET /api/v1/agent/tools`）都从这里读取元数据与执行函数。

- `enabled=True` 且 `exposed_to_fc=True`：模型可经原生 Function Calling 调用（首批 4 个）。
- `enabled=True, exposed_to_fc=False`：仅 Planner 可调度（读取类 + 四 Agent 步骤）。
- `enabled=False`（catalog_only）：已有业务服务但**未接入受限计划执行**。
- `estimated_cost` 未知一律 None（不估算、不编造金额）。
"""
from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation

from .agent_audit import fingerprint
from .planner import REGISTRY, REPORT

PROTOCOL = "sailcompass.tool-call/1"
CATALOG_VERSION = "2"


class ToolCallError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _evidence_module():
    """队友的 project_evidence.py（Phase 2 WIP）。未就绪时返回 None（不阻断其它工具）。"""
    try:
        from . import project_evidence
        return project_evidence if hasattr(project_evidence, "retrieve") else None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Function Calling 工具（唯一 Schema 来源；function_calling.TOOL_SPECS 从这里导出）
# ---------------------------------------------------------------------------
def _exec_read_product_context(args: dict, ctx: dict) -> dict:
    info = ctx["task"].get("info") or {}
    return {key: info.get(key) for key in ("product", "market", "platform", "selling_points", "params")}


def _exec_inventory_coverage(args: dict, ctx: dict) -> dict:
    try:
        daily = Decimal(str(args["daily_sales"]))
    except (InvalidOperation, ValueError) as exc:
        raise ToolCallError("INVALID_ARGUMENT", "daily_sales 不是合法数字") from exc
    if daily <= 0:
        return {"coverage_days": None, "status": "insufficient_data",
                "note": "日均销量为 0，无法计算可售天数，请补充真实销量数据"}
    days = (Decimal(args["on_hand"]) / daily).quantize(Decimal("0.1"))
    return {"coverage_days": float(days), "on_hand": args["on_hand"], "daily_sales": args["daily_sales"],
            "formula": "on_hand / daily_sales", "note": "按用户提供的库存与日均销量计算，未核实数据真实性"}


def _exec_compliance_risk_query(args: dict, ctx: dict) -> dict:
    task = ctx["task"]
    result = task.get("result") or {}
    audits = [a for a in (result.get("agent_audits") or []) if isinstance(a, dict)]
    audit = audits[-1] if audits else None
    issues = [{"finding_id": f.get("finding_id"), "severity": f.get("severity"), "status": f.get("status"),
               "problem": f.get("problem"), "auto_fixable": f.get("auto_fixable")}
              for f in ((audit or {}).get("findings") or []) if isinstance(f, dict)]
    review = task.get("compliance_review") or {}
    return {"audit_status": (audit or {}).get("overall_status"), "review_state": review.get("state"),
            "findings": issues[:10], "findings_count": len(issues),
            "note": "没有审查记录时 audit_status 为 null（未知），不代表 0 风险"}


def _exec_evidence_read(args: dict, ctx: dict) -> dict:
    module = _evidence_module()
    if module is None:
        return {"status": "unavailable", "retrieval": "keyword_extractive", "citations": [], "count": 0,
                "note": "证据检索模块（project_evidence）尚未就绪"}
    owner, project_id = ctx.get("owner"), ctx.get("project_id")
    try:
        citations = module.retrieve(ctx["repo"], owner, project_id, ctx["task"], args["query"])
    except PermissionError as exc:
        raise ToolCallError("PROJECT_SCOPE", "无权访问该商品项目") from exc
    citations = list(citations or [])
    return {"status": "ok" if citations else "empty", "retrieval": "keyword_extractive",
            "citations": citations, "count": len(citations),
            "note": "关键词/摘录检索（非向量语义检索）；用户资料未独立核实，规则仅供参考"}


def _exec_listing_generate(args: dict, ctx: dict) -> dict:
    """Agent 3 工具化：复用 localize_listing；确认凭据绑定 + 会员额度预留/结算/释放 + 幂等。"""
    from ..agents.pipeline_agents import localize_listing
    from . import call_ledger, pipeline, plan_limits

    if not ctx.get("confirmation_ok"):
        raise ToolCallError("CONFIRMATION_REQUIRED", "listing_generate 需要有效的用户确认凭据（由计划预览签发）")
    project_id, repo, task = ctx["project_id"], ctx["repo"], ctx["task"]
    owner = ctx.get("owner") or ""
    info = task.get("info") or {}
    insight = (task.get("result") or {}).get("insight") or ""
    if not str(insight).strip():
        return {"status": "missing_input", "missing": ["市场洞察（insight）"], "note": "请先生成市场洞察再生成 Listing"}
    # 幂等键绑定：工具 + 参数 + 输入版本（product、insight）；商品资料/市场分析更新后不会复用旧结果
    input_versions = {name: repo.get_current_version(project_id, name) for name in ("product", "insight")}
    args_digest = fingerprint([args.get("requirement") or "", args.get("regenerate") or "", input_versions])[:32]
    digest = fingerprint([owner, project_id, "listing_generate", args_digest])[:32]
    token = ctx.get("confirmation") or ""
    try:
        call_ledger.claim_confirmation(repo, owner, project_id, token, "listing_generate", digest)
    except PermissionError as exc:
        raise ToolCallError("CONFIRMATION_BINDING_MISMATCH",
                            "该确认凭据已绑定其它参数或内容版本，请重新预览并确认") from exc
    try:
        claim = call_ledger.reserve(repo, owner, digest, "listing_generate")
    except plan_limits.QuotaExceeded as exc:
        raise ToolCallError("PLAN_LIMIT_REACHED", exc.message) from exc
    if claim == "replay":
        previous = (call_ledger.get_call(repo, owner, digest) or {}).get("result") or {}
        return {**previous, "idempotent_replay": True}
    if claim == "in_progress":
        raise ToolCallError("TOOL_CALL_IN_PROGRESS", "同一请求正在执行，请稍后查询结果")
    call_ledger.touch(repo, owner, digest)
    try:
        content = localize_listing(info, insight, cfg=ctx.get("cfg") or {})
        if not isinstance(content, str) or not content.strip():
            raise ToolCallError("EMPTY_RESULT", "Listing Agent 未返回可用正文")
        before = (task.get("current_versions") or {}).get("listing")
        pipeline._save_stage_version(project_id, "listing", content, True, "Function Calling · listing_generate")
        repo.append_result(project_id, listing=content)
        review = task.get("compliance_review") or {}
        repo.update_task(project_id, compliance_review={"state": "stale", "checks": review.get("checks") or {}})
        after = repo.get_current_version(project_id, "listing")
        out = {"status": "completed", "tool": "listing_generate", "listing_version": after,
               "previous_version": before,
               "input_versions": {name: repo.get_current_version(project_id, name)
                                  for name in ("product", "insight", "listing")},
               "result_reference": f"section:listing@{after}", "chars": len(content), "excerpt": content[:300],
               "review_state": "stale", "quota_settled": True,
               "note": "新 Listing 版本已保存；旧审查快照失效，导出前需重新执行独立审查"}
    except Exception:
        call_ledger.release(repo, owner, digest)
        raise
    call_ledger.settle(repo, owner, digest, out)
    return out


def _exec_compliance_review(args: dict, ctx: dict) -> dict:
    """Agent 4 工具化：走 pipeline.run_standalone_audit（与 _run_audit 同一套审查/快照路径，不伪造 execution）。"""
    from . import call_ledger, pipeline, plan_limits

    if not ctx.get("confirmation_ok"):
        raise ToolCallError("CONFIRMATION_REQUIRED", "compliance_review 需要有效的用户确认凭据（由计划预览签发）")
    project_id, repo, task = ctx["project_id"], ctx["repo"], ctx["task"]
    owner = ctx.get("owner") or ""
    versions = {name: repo.get_current_version(project_id, name) for name in ("product", "insight", "listing")}
    auto_fix = bool(args.get("auto_fix", True))
    digest = fingerprint([owner, project_id, "compliance_review", args.get("regenerate") or "",
                          auto_fix, versions])[:32]
    token = ctx.get("confirmation") or ""
    try:
        call_ledger.claim_confirmation(repo, owner, project_id, token, "compliance_review", digest)
    except PermissionError as exc:
        raise ToolCallError("CONFIRMATION_BINDING_MISMATCH",
                            "该确认凭据已绑定其它参数或内容版本，请重新预览并确认") from exc
    try:
        claim = call_ledger.reserve(repo, owner, digest, "compliance_review")
    except plan_limits.QuotaExceeded as exc:
        raise ToolCallError("PLAN_LIMIT_REACHED", exc.message) from exc
    if claim == "replay":
        previous = (call_ledger.get_call(repo, owner, digest) or {}).get("result") or {}
        return {**previous, "idempotent_replay": True}
    if claim == "in_progress":
        raise ToolCallError("TOOL_CALL_IN_PROGRESS", "同一请求正在执行，请稍后查询结果")
    call_ledger.touch(repo, owner, digest)
    try:
        audit = pipeline.run_standalone_audit(project_id, task.get("info") or {}, ctx.get("cfg"), phase="re-audit")
        repair_summary = None
        if auto_fix:
            repair_summary = pipeline.run_standalone_auto_repair(
                project_id, task.get("info") or {}, ctx.get("cfg"), audit)
            latest_audits = ((repo.get_task(project_id) or {}).get("result") or {}).get("agent_audits") or []
            if latest_audits:
                audit = latest_audits[-1]
        latest = repo.get_task(project_id) or {}
        review = latest.get("compliance_review") or {}
        out = {"status": "completed", "tool": "compliance_review", "audit_id": audit.get("audit_id"),
               "audit_status": audit.get("overall_status"), "review_state": review.get("state"),
               "source_versions": audit.get("source_versions"),
               "findings_count": len(audit.get("findings") or []),
               "risk_count": repo.pending_compliance_count(project_id),
               "result_reference": f"audit:{audit.get('audit_id')}",
               "human_review_required": bool(audit.get("human_review_required")), "quota_settled": True,
               "auto_fix": repair_summary,
               "note": "独立审查快照已保存（版本绑定）；仍有待处理风险时正式导出仍被 422 门禁拦截"}
    except ValueError as exc:
        call_ledger.release(repo, owner, digest)
        raise ToolCallError("AUDIT_STALE", str(exc)) from exc
    except Exception:
        call_ledger.release(repo, owner, digest)
        raise
    call_ledger.settle(repo, owner, digest, out)
    return out


_FC_TOOLS: dict[str, dict] = {
    "read_product_context": {
        "display_name": "读取商品资料", "description": "读取当前商品项目的资料（名称/市场/平台/卖点/规格）。无参数。",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
        "execute": _exec_read_product_context, "timeout_seconds": 5},
    "inventory_coverage": {
        "display_name": "库存可售天数", "description": "计算库存可售天数（可售库存 / 日均销量）。",
        "input_schema": {"type": "object", "properties": {
            "on_hand": {"type": "integer", "minimum": 0, "maximum": 1000000000, "description": "当前可售库存件数"},
            "daily_sales": {"type": "number", "minimum": 0, "maximum": 1000000, "description": "日均销量（件/天）"},
        }, "required": ["on_hand", "daily_sales"], "additionalProperties": False},
        "execute": _exec_inventory_coverage, "timeout_seconds": 5},
    "compliance_risk_query": {
        "display_name": "合规风险查询", "description": "查询当前项目最新一次独立审查结论与待处理风险数量。无参数。",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
        "execute": _exec_compliance_risk_query, "timeout_seconds": 5},
    "evidence_read": {
        "planner_name": "evidence.read",
        "display_name": "证据检索", "description": "在本人项目内检索商品资料、文档摘录与已核验规则，返回结构化引用。",
        "input_schema": {"type": "object", "properties": {
            "query": {"type": "string", "minLength": 1, "maxLength": 200, "description": "检索关键词"},
        }, "required": ["query"], "additionalProperties": False},
        "execute": _exec_evidence_read, "timeout_seconds": 10},
    "listing_generate": {
        "display_name": "生成 Listing",
        "description": "调用 Listing Agent（Agent 3）生成新的 Listing 版本（需确认；新版本使旧审查失效）。",
        "input_schema": {"type": "object", "properties": {
            "requirement": {"type": "string", "maxLength": 300, "description": "可选：本次生成的补充要求"},
            "regenerate": {"type": "string", "maxLength": 64,
                           "description": "可选：主动重新生成时传入新的 nonce（UUID）；不传=幂等重放"},
        }, "additionalProperties": False},
        "execute": _exec_listing_generate, "timeout_seconds": 120},
    "compliance_review": {
        "display_name": "独立合规审查", "description": "Agent 4 独立审查，可选有界自动纠错并复审。",
        "input_schema": {"type": "object", "properties": {
            "regenerate": {"type": "string", "maxLength": 64,
                           "description": "可选：主动重新审查时传入新的 nonce（UUID）；不传=同版本幂等重放"},
            "auto_fix": {"type": "boolean", "description": "默认 true：自动定向修正并复审（最多 2 轮）"},
        }, "additionalProperties": False},
        "execute": _exec_compliance_review, "timeout_seconds": 300},
}
FC_TOOL_NAMES = frozenset(_FC_TOOLS)
# OpenAI function name 只允许 [a-zA-Z0-9_-]；evidence.read 的 FC 别名为 evidence_read（planner 名保持不变）
FC_ALIASES = {"evidence.read": "evidence_read"}
_PLANNER_NAMES_COVERED = {meta.get("planner_name") for meta in _FC_TOOLS.values() if meta.get("planner_name")}

_OUTPUT_SCHEMA = {"type": "object", "properties": {"tool": {"type": "string"}, "text": {"type": "string"},
                                                   "citations": {"type": "array", "items": {"type": "object"}}},
                  "required": ["tool", "text"]}
_READ_INPUT = {"type": "object", "properties": {"source": {"type": "string", "enum": ["current_project"]}},
               "required": ["source"], "additionalProperties": False}
_AGENT_INPUT = dict(_READ_INPUT)


def _fc_entry(name: str) -> dict:
    meta = _FC_TOOLS[name]
    return {
        "tool_name": name, "display_name": meta["display_name"], "description": meta["description"],
        "input_schema": meta["input_schema"], "output_schema": _OUTPUT_SCHEMA,
        "required_permissions": ["owner"],
        "side_effect_level": "generate" if name in ("listing_generate", "compliance_review") else "none",
        "approval_required": name in ("listing_generate", "compliance_review"),
        "timeout_seconds": meta["timeout_seconds"], "estimated_cost": None, "enabled": True,
        "version": CATALOG_VERSION, "dependencies": [], "kind": "tool", "exposed_to_fc": True,
    }


def openai_tools() -> list[dict]:
    """导出 OpenAI tools JSON Schema（唯一来源 = 本注册中心）。"""
    return [{"type": "function", "function": {"name": name, "description": meta["description"],
                                               "parameters": meta["input_schema"]}}
            for name, meta in _FC_TOOLS.items()]


def validate_fc_arguments(name: str, arguments) -> dict:
    """Function Calling 参数校验（白名单 + JSON Schema 子集）。返回规范化后的参数 dict。"""
    name = FC_ALIASES.get(name, name)
    if name not in _FC_TOOLS:
        raise ToolCallError("TOOL_NOT_ALLOWED", f"工具未注册或不在白名单：{name}")
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments or "{}")
        except ValueError as exc:
            raise ToolCallError("INVALID_ARGUMENTS", "工具参数不是合法 JSON") from exc
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise ToolCallError("INVALID_ARGUMENTS", "工具参数必须是对象")
    schema = _FC_TOOLS[name]["input_schema"]
    properties = schema.get("properties") or {}
    for key in arguments:
        if key not in properties:
            raise ToolCallError("UNKNOWN_ARGUMENT", f"未知参数：{key}")
    for key in schema.get("required", []):
        if key not in arguments:
            raise ToolCallError("MISSING_ARGUMENT", f"缺少参数：{key}")
    if name == "inventory_coverage":
        on_hand, daily = arguments.get("on_hand"), arguments.get("daily_sales")
        if isinstance(on_hand, bool) or not isinstance(on_hand, int) or not (0 <= on_hand <= 10**9):
            raise ToolCallError("INVALID_ARGUMENT", "on_hand 必须是 0..1e9 的整数")
        if isinstance(daily, bool) or not isinstance(daily, (int, float)) or not (0 <= daily <= 1000000):
            raise ToolCallError("INVALID_ARGUMENT", "daily_sales 必须是 0..1e6 的非负数")
    regen = arguments.get("regenerate")
    if regen is not None and (not isinstance(regen, str) or not (1 <= len(regen) <= 64)):
        raise ToolCallError("INVALID_ARGUMENT", "regenerate 必须是 1..64 字的字符串")
    if name == "compliance_review" and "auto_fix" in arguments and not isinstance(arguments["auto_fix"], bool):
        raise ToolCallError("INVALID_ARGUMENT", "auto_fix 必须是布尔值")
    if name == "listing_generate":
        req = arguments.get("requirement")
        if req is not None and (not isinstance(req, str) or len(req) > 300):
            raise ToolCallError("INVALID_ARGUMENT", "requirement 必须是不超过 300 字的字符串")
    if name == "evidence_read":
        query = arguments.get("query")
        if not isinstance(query, str) or not (1 <= len(query.strip()) <= 200):
            raise ToolCallError("INVALID_ARGUMENT", "query 必须是 1..200 字的字符串")
        arguments = {**arguments, "query": query.strip()}
    return arguments


def execute_tool(name: str, arguments, ctx: dict) -> dict:
    """执行真实业务函数（ctx: owner/task/repo/project_id 由端点绑定，模型无法伪造）。"""
    args = validate_fc_arguments(name, arguments)
    return _FC_TOOLS[FC_ALIASES.get(name, name)]["execute"](args, ctx)


# ---------------------------------------------------------------------------
# 已接入 planner 的工具（依赖/顺序来自 planner.REGISTRY）
# ---------------------------------------------------------------------------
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


def _planner_entry(name: str) -> dict:
    tool = REGISTRY[name]
    meta = _ENABLED_META.get(name, {})
    return {
        "tool_name": name, "display_name": tool.label, "description": meta.get("description", tool.label),
        "input_schema": _AGENT_INPUT if tool.agent else _READ_INPUT, "output_schema": _OUTPUT_SCHEMA,
        "required_permissions": ["owner"], "side_effect_level": "generate" if tool.agent else "none",
        "approval_required": bool(tool.agent), "timeout_seconds": int(meta.get("timeout_seconds", 30)),
        "estimated_cost": None, "enabled": True, "version": CATALOG_VERSION,
        "dependencies": list(tool.requires), "kind": "agent" if tool.agent else "tool", "exposed_to_fc": False,
    }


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


def _catalog_only_entry(name: str, label: str, description: str, side_effect: str) -> dict:
    return {"tool_name": name, "display_name": label, "description": description,
            "input_schema": None, "output_schema": None, "required_permissions": ["owner"],
            "side_effect_level": side_effect, "approval_required": side_effect != "read",
            "timeout_seconds": None, "estimated_cost": None, "enabled": False, "version": CATALOG_VERSION,
            "dependencies": [], "kind": "catalog_only", "exposed_to_fc": False,
            "unavailable_reason": "尚未接入受限计划执行（请在对应工具页面使用）"}


def catalog(include_disabled: bool = True) -> list[dict]:
    rows = [_fc_entry(name) for name in _FC_TOOLS]
    rows += [_planner_entry(name) for name in REGISTRY if name not in _FC_TOOLS and name not in _PLANNER_NAMES_COVERED]
    if include_disabled:
        rows += [_catalog_only_entry(*item) for item in _CATALOG_ONLY]
    return rows


def get_tool(tool_name: str) -> dict | None:
    if tool_name in _FC_TOOLS or tool_name in FC_ALIASES:
        return _fc_entry(FC_ALIASES.get(tool_name, tool_name))
    if tool_name in REGISTRY:
        return _planner_entry(tool_name)
    for item in _CATALOG_ONLY:
        if item[0] == tool_name:
            return _catalog_only_entry(*item)
    return None


def validate_arguments(tool_name: str, arguments: dict) -> list[str]:
    """Planner 调度工具的入参校验（source=current_project）。"""
    spec = get_tool(tool_name)
    if spec is None:
        return ["UNKNOWN_TOOL: 工具未注册"]
    if not spec.get("enabled"):
        return ["TOOL_DISABLED: 工具未接入受限计划执行"]
    if tool_name in _FC_TOOLS or tool_name in FC_ALIASES:
        try:
            validate_fc_arguments(tool_name, arguments)
            return []
        except ToolCallError as exc:
            return [f"{exc.code}: {exc.message}"]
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
            "fc_tools": sorted(FC_TOOL_NAMES),
            "report_pipeline": list(REPORT)}
