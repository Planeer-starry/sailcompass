"""M10 规则库 v1 路由 + M25 权限收紧：读取 / 新建 / 修改三个端点。

M25 变更：
- can_edit = 部署允许写入 且 当前为启用中的管理员会话（user/visitor/machine/legacy 一律不可写）；
- 规则写入与成功审计同一事务提交；业务拒绝（重复 / 版本冲突 / 不存在 / 字段不合法）写 rejected 审计；
- 只读模式拒绝保持既有错误码 FORBIDDEN。
"""
from fastapi import APIRouter, Request

from ...domain.admin_audit import new_audit_event
from ...domain.admin_console import record_rejected_audit
from ...domain.rules import (
    DuplicateRuleError,
    RevisionConflictError,
    RuleNotFoundError,
    RuleValidationError,
    create_rule,
    list_rules,
    update_rule,
)
from ... import auth
from ...settings import get_settings
from ...storage.repository import get_repository
from .errors import ApiError
from .schemas import RuleWriteRequest

router = APIRouter()

READ_ONLY_MESSAGE = "当前为只读模式，无法修改合规规则"
FORBIDDEN_MESSAGE = "仅管理员可修改合规规则"


def _can_edit(request: Request) -> bool:
    """写权限 = 部署允许写入 且 当前为启用中的管理员会话（文档 4 节）。"""
    if get_settings().compliance_rules_read_only:
        return False
    return auth.principal(request) == "admin"


def _actor(request: Request) -> dict:
    return (auth.current_session(request) or {}).get("user") or {}


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "") or ""


def _ensure_writable(request: Request) -> None:
    """权限判定放在调用 domain 之前，避免无权请求仍执行校验与写库。"""
    if not _can_edit(request):
        raise ApiError("FORBIDDEN", READ_ONLY_MESSAGE if get_settings().compliance_rules_read_only else FORBIDDEN_MESSAGE, 403)


@router.get("/api/v1/compliance/rules")
def list_compliance_rules_v1(request: Request):
    """返回含停用记录在内的完整规则列表与当前是否可写。"""
    return {"rules": list_rules(), "can_edit": _can_edit(request)}


@router.post("/api/v1/compliance/rules", status_code=201)
def create_compliance_rule_v1(req: RuleWriteRequest, request: Request):
    _ensure_writable(request)
    repo = get_repository()
    actor = _actor(request)
    request_id = _request_id(request)
    event = new_audit_event(actor, "compliance_rule.create", "compliance_rule", "", "success", request_id,
                            new_value=dict(req.model_dump()))
    # target_id 由 domain 层生成规则 ID 后补齐（create 时路由层无法预知）
    try:
        rule = create_rule(req.model_dump(), audit_event=event)
    except RuleValidationError as exc:
        _rejected(repo, actor, request_id, req.model_dump(), exc)
        raise ApiError("VALIDATION_ERROR", "规则字段不合法", 400, dict(exc.details)) from exc
    except DuplicateRuleError as exc:
        _rejected(repo, actor, request_id, req.model_dump(), exc)
        raise ApiError("RULE_DUPLICATE", "已存在同类型、同范围的规则", 409) from exc
    return {"rule": rule}


@router.patch("/api/v1/compliance/rules/{rule_id}")
def update_compliance_rule_v1(rule_id: str, req: RuleWriteRequest, request: Request):
    _ensure_writable(request)
    repo = get_repository()
    actor = _actor(request)
    request_id = _request_id(request)
    event = new_audit_event(actor, "compliance_rule.update", "compliance_rule", rule_id, "success", request_id,
                            new_value=dict(req.model_dump()))
    try:
        rule = update_rule(rule_id, req.model_dump(), audit_event=event)
    except RuleValidationError as exc:
        _rejected(repo, actor, request_id, req.model_dump(), exc, rule_id=rule_id, action="compliance_rule.update")
        raise ApiError("VALIDATION_ERROR", "规则字段不合法", 400, dict(exc.details)) from exc
    except RuleNotFoundError as exc:
        _rejected(repo, actor, request_id, req.model_dump(), exc, rule_id=rule_id, action="compliance_rule.update")
        raise ApiError("NOT_FOUND", "规则不存在", 404) from exc
    except RevisionConflictError as exc:
        _rejected(repo, actor, request_id, req.model_dump(), exc, rule_id=rule_id, action="compliance_rule.update")
        raise ApiError("RULE_REVISION_CONFLICT", "规则已被其他人修改，请刷新后重试", 409) from exc
    except DuplicateRuleError as exc:
        _rejected(repo, actor, request_id, req.model_dump(), exc, rule_id=rule_id, action="compliance_rule.update")
        raise ApiError("RULE_DUPLICATE", "已存在同类型、同范围的规则", 409) from exc
    return {"rule": rule}



def _rejected(repo, actor, request_id, payload, exc, rule_id: str = "", action: str = "compliance_rule.create") -> None:
    """业务拒绝事件独立写入（无业务事务可回滚；失败仅记日志）。"""
    record_rejected_audit(repo, actor, action, "compliance_rule", rule_id, request_id,
                          str(payload.get("note") or payload.get("value") or "")[:300])