"""3.0 Phase 4c：模型原生 Function Calling（OpenAI 兼容 tools/tool_calls）+ 兼容模式标记。

- 工具定义来自 Tool Registry 的首批三个真实工具：
  1) read_product_context（读取当前商品项目资料，ctx 内绑定 owner+project，模型不能改）
  2) inventory_coverage（库存可售天数：on_hand / daily_sales，Decimal；daily<=0 → None 数据不足）
  3) compliance_risk_query（最新独立审查 + 待处理风险查询）
- 通过现有 `agents/client._get_client(cfg)`（OpenAI 兼容端点）发送 tools / tool_choice="auto"，
  解析 message.tool_calls → 校验名称白名单 + 参数 Schema → 执行 → 以 role=tool 回传 → 有界多轮。
- 模式字段 mode：native_tool_calling（模型真的返回 tool_calls）/ structured_fallback（无模型配置）/
  deterministic_planner（既有确定性 Planner；不是本模块）。
- 不执行任意 Shell/SQL/URL；未知工具、非法参数只回错误文本给模型，不执行。
"""
from __future__ import annotations

import json
import time
from decimal import Decimal, InvalidOperation

MAX_ROUNDS = 4
MAX_TOOL_CALLS = 8

TOOL_SPECS = [
    {"type": "function", "function": {
        "name": "read_product_context", "description": "读取当前商品项目的资料（名称/市场/平台/卖点/规格）。无参数。",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "inventory_coverage",
        "description": "根据当前商品库存与日均销量计算库存可售天数（可售库存 / 日均销量）。",
        "parameters": {"type": "object", "properties": {
            "on_hand": {"type": "integer", "minimum": 0, "maximum": 1000000000, "description": "当前可售库存件数"},
            "daily_sales": {"type": "number", "minimum": 0, "maximum": 1000000, "description": "日均销量（件/天）"},
        }, "required": ["on_hand", "daily_sales"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "compliance_risk_query", "description": "查询当前项目最新一次独立审查结论与待处理风险数量。无参数。",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
]
TOOL_NAMES = {spec["function"]["name"] for spec in TOOL_SPECS}


class ToolCallError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _validate(name: str, arguments) -> dict:
    if name not in TOOL_NAMES:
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
    spec = next(s for s in TOOL_SPECS if s["function"]["name"] == name)["function"]
    properties = spec["parameters"]["properties"]
    for key in arguments:
        if key not in properties:
            raise ToolCallError("UNKNOWN_ARGUMENT", f"未知参数：{key}")
    for key in spec["parameters"].get("required", []):
        if key not in arguments:
            raise ToolCallError("MISSING_ARGUMENT", f"缺少参数：{key}")
    if name == "inventory_coverage":
        on_hand, daily = arguments.get("on_hand"), arguments.get("daily_sales")
        if isinstance(on_hand, bool) or not isinstance(on_hand, int) or not (0 <= on_hand <= 10**9):
            raise ToolCallError("INVALID_ARGUMENT", "on_hand 必须是 0..1e9 的整数")
        if isinstance(daily, bool) or not isinstance(daily, (int, float)) or not (0 <= daily <= 1000000):
            raise ToolCallError("INVALID_ARGUMENT", "daily_sales 必须是 0..1e6 的非负数")
    return arguments


def execute_tool(name: str, arguments, ctx: dict) -> dict:
    """执行真实业务函数（ctx: owner/task/repo 由端点绑定，模型无法伪造）。"""
    args = _validate(name, arguments)
    if name == "read_product_context":
        info = ctx["task"].get("info") or {}
        return {key: info.get(key) for key in ("product", "market", "platform", "selling_points", "params")}
    if name == "inventory_coverage":
        try:
            daily = Decimal(str(args["daily_sales"]))
        except (InvalidOperation, ValueError) as exc:
            raise ToolCallError("INVALID_ARGUMENT", "daily_sales 不是合法数字") from exc
        if daily <= 0:
            return {"coverage_days": None, "status": "insufficient_data",
                    "note": "日均销量为 0，无法计算可售天数，请补充真实销量数据"}
        days = (Decimal(args["on_hand"]) / daily).quantize(Decimal("0.1"))
        return {"coverage_days": float(days), "on_hand": args["on_hand"],
                "daily_sales": args["daily_sales"], "formula": "on_hand / daily_sales",
                "note": "按用户提供的库存与日均销量计算，未核实数据真实性"}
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


def _tool_result_dict(call) -> tuple[str, str, dict]:
    """解析 OpenAI tool_call 对象 → (id, name, arguments)。"""
    fn = getattr(call, "function", None) or {}
    name = getattr(fn, "name", None) or (fn.get("name") if isinstance(fn, dict) else None)
    raw_args = getattr(fn, "arguments", None)
    if raw_args is None and isinstance(fn, dict):
        raw_args = fn.get("arguments")
    return getattr(call, "id", ""), name or "", raw_args


def _resolve_client(cfg):
    from ..agents.client import _get_client
    return _get_client(cfg)


def run_tool_loop(cfg: dict, messages: list[dict], ctx: dict, *, client=None, max_rounds: int = MAX_ROUNDS):
    """有界多轮工具调用。client 可注入（测试用）；返回真实执行记录。"""
    from ..agents.llm_config import text_ready

    if not text_ready(cfg) and client is None:
        return {"mode": "structured_fallback", "available": False, "final_text": None, "tool_calls": [],
                "reason": "未配置文本模型，未发起模型调用"}
    model = (cfg or {}).get("text_model") or ""
    api = client or _resolve_client(cfg)
    history = [dict(m) for m in messages]
    records, rounds = [], 0
    for _ in range(max(1, max_rounds)):
        rounds += 1
        try:
            resp = api.chat.completions.create(model=model, messages=history, tools=TOOL_SPECS,
                                               tool_choice="auto", temperature=0.2, timeout=60)
        except Exception as exc:  # 模型超时/网络错误 → 明确失败，不伪造结果
            return {"mode": "native_tool_calling", "available": True, "final_text": None, "tool_calls": records,
                    "rounds": rounds, "error": {"code": "MODEL_CALL_FAILED", "message": str(exc)[:200]}}
        message = resp.choices[0].message
        calls = list(getattr(message, "tool_calls", None) or [])
        if not calls:
            return {"mode": "native_tool_calling", "available": True, "rounds": rounds,
                    "final_text": (getattr(message, "content", None) or "").strip(), "tool_calls": records,
                    "model": model}
        if len(records) + len(calls) > MAX_TOOL_CALLS:
            return {"mode": "native_tool_calling", "available": True, "rounds": rounds, "final_text": None,
                    "tool_calls": records, "error": {"code": "TOOL_CALL_LIMIT", "message": "超过最大工具调用次数"}}
        assistant_tool_calls = []
        for c in calls:
            fn = c.function
            fn_name = fn.name if hasattr(fn, "name") else fn["name"]
            fn_args = fn.arguments if hasattr(fn, "arguments") else fn.get("arguments", "{}")
            assistant_tool_calls.append({"id": c.id, "type": "function",
                                         "function": {"name": fn_name, "arguments": fn_args}})
        history.append({"role": "assistant", "content": getattr(message, "content", None) or "",
                        "tool_calls": assistant_tool_calls})
        for call in calls:
            call_id, name, raw_args = _tool_result_dict(call)
            started = time.time()
            try:
                args = _validate(name, raw_args)
                output = execute_tool(name, args, ctx)
                status, error_code = "completed", None
            except ToolCallError as exc:
                args = raw_args if isinstance(raw_args, dict) else {}
                output = None
                status, error_code = "rejected", exc.code
            except Exception as exc:  # 业务异常：回传错误给模型，不中断
                args, output, status, error_code = {}, None, "failed", type(exc).__name__
            duration_ms = int((time.time() - started) * 1000)
            records.append({"tool_call_id": call_id, "tool_name": name, "arguments": args, "status": status,
                            "error_code": error_code, "result": output, "duration_ms": duration_ms,
                            "started_at": started})
            history.append({"role": "tool", "tool_call_id": call_id,
                            "content": json.dumps({"ok": status == "completed",
                                                   "result": output if output is not None else None,
                                                   "error": error_code}, ensure_ascii=False)})
    return {"mode": "native_tool_calling", "available": True, "rounds": rounds, "final_text": None,
            "tool_calls": records, "error": {"code": "MAX_ROUNDS_EXCEEDED", "message": "超过最大工具调用轮数"}}
