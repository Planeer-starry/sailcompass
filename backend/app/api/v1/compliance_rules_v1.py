"""M10 规则库 v1 路由：读取 / 新建 / 修改三个端点，只读开关与统一错误码映射。"""
from fastapi import APIRouter

from ...domain.rules import (
    DuplicateRuleError,
    RevisionConflictError,
    RuleNotFoundError,
    RuleValidationError,
    create_rule,
    list_rules,
    update_rule,
)
from ...settings import get_settings
from .errors import ApiError
from .schemas import RuleWriteRequest

router = APIRouter()

READ_ONLY_MESSAGE = "当前为只读模式，无法修改合规规则"


def _can_edit() -> bool:
    return not get_settings().compliance_rules_read_only


def _ensure_writable() -> None:
    """只读判定放在调用 domain 之前，避免只读部署仍执行校验与写库。"""
    if not _can_edit():
        raise ApiError("FORBIDDEN", READ_ONLY_MESSAGE, 403)


@router.get("/api/v1/compliance/rules")
def list_compliance_rules_v1():
    """返回含停用记录在内的完整规则列表与当前是否可写。"""
    return {"rules": list_rules(), "can_edit": _can_edit()}


@router.post("/api/v1/compliance/rules", status_code=201)
def create_compliance_rule_v1(req: RuleWriteRequest):
    _ensure_writable()
    try:
        rule = create_rule(req.model_dump())
    except RuleValidationError as exc:
        raise ApiError("VALIDATION_ERROR", "规则字段不合法", 400, dict(exc.details)) from exc
    except DuplicateRuleError as exc:
        raise ApiError("RULE_DUPLICATE", "已存在同类型、同范围的规则", 409) from exc
    return {"rule": rule}


@router.patch("/api/v1/compliance/rules/{rule_id}")
def update_compliance_rule_v1(rule_id: str, req: RuleWriteRequest):
    _ensure_writable()
    try:
        rule = update_rule(rule_id, req.model_dump())
    except RuleValidationError as exc:
        raise ApiError("VALIDATION_ERROR", "规则字段不合法", 400, dict(exc.details)) from exc
    except RuleNotFoundError as exc:
        raise ApiError("NOT_FOUND", "规则不存在", 404) from exc
    except DuplicateRuleError as exc:
        raise ApiError("RULE_DUPLICATE", "已存在同类型、同范围的规则", 409) from exc
    except RevisionConflictError as exc:
        raise ApiError("RULE_REVISION_CONFLICT", "规则已被其他人修改，请刷新后重试", 409) from exc
    return {"rule": rule}