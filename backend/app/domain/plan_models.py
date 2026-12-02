"""专业版 AI 模型选择（M18）。

- options 从平台供应商配置（.env）生成：管理员配置了哪个模型就列哪个，没有则空数组；
- selections 读取后按当前 options 校验：会员到期或模型下架的能力返回 null（视为无效）；
- 运行时：有效选择优先于个人 API 配置。
"""
from __future__ import annotations

from ..agents import llm_config

CAPABILITIES: tuple[str, ...] = ("text", "vision", "image")


def platform_model_options() -> dict[str, list[dict]]:
    """按能力生成可选平台模型列表；仅当该能力三件套齐全时给出一个选项。"""
    env = llm_config.env_config()
    options: dict[str, list[dict]] = {}
    if llm_config.text_ready(env):
        model = (env.get("text_model") or "").strip()
        options["text"] = [{"id": model, "label": model}] if model else []
    else:
        options["text"] = []
    if llm_config.vision_ready(env):
        model = (env.get("vision_model") or "").strip()
        options["vision"] = [{"id": model, "label": model}] if model else []
    else:
        options["vision"] = []
    if llm_config.image_ready(env):
        model = (env.get("image_model") or "").strip()
        options["image"] = [{"id": model, "label": model}] if model else []
    else:
        options["image"] = []
    return options


def _stored_map(user_id: str, repo) -> dict[str, str]:
    """{capability: model_id} 原始存储值。"""
    rows = repo.list_plan_model_selections(user_id)
    return {row["capability"]: row["model_id"] for row in rows if row.get("model_id")}


def resolved_selections(user_id: str, repo, options: dict | None = None) -> dict[str, str | None]:
    """三项能力的选择；不存在的键与已下架 / 非法模型统一返回 null。"""
    options = options if options is not None else platform_model_options()
    stored = _stored_map(user_id, repo)
    result: dict[str, str | None] = {}
    for capability in CAPABILITIES:
        model_id = stored.get(capability)
        valid = bool(model_id) and any(
            option["id"] == model_id for option in options.get(capability, [])
        )
        result[capability] = model_id if valid else None
    return result


def active_selection_models(user_id: str, repo) -> dict[str, str]:
    """运行时可用的有效专业版选择 {capability: model_id}；无权益返回空 dict。"""
    from . import entitlements

    if not user_id or not entitlements.has_pro_entitlement(user_id, repo=repo):
        return {}
    options = platform_model_options()
    stored = _stored_map(user_id, repo)
    result: dict[str, str] = {}
    for capability in CAPABILITIES:
        model_id = stored.get(capability)
        if model_id and any(option["id"] == model_id for option in options.get(capability, [])):
            result[capability] = model_id
    return result


def validate_submission(selections, options: dict[str, list[dict]]) -> dict[str, str | None]:
    """校验 PATCH 提交的三键选择；返回归一化结果，失败抛 PlanModelSelectionError。

    - selections 非 dict 或缺少 text/vision/image 任一键 → 422；
    - 值非 null 且非字符串 → 422；
    - 模型不在本能力选项、但出现在其它能力 → 422（能力不匹配）；
    - 模型完全不在任何能力选项目前 → 409（提交期间下架）。
    """
    if not isinstance(selections, dict):
        raise PlanModelSelectionError("selections 必须是对象", 422, "selections")
    for key in CAPABILITIES:
        if key not in selections:
            raise PlanModelSelectionError(f"缺少 {key} 选择", 422, f"selections.{key}")

    normalized: dict[str, str | None] = {}
    all_ids: dict[str, set[str]] = {
        capability: {option["id"] for option in options.get(capability, [])}
        for capability in CAPABILITIES
    }
    for capability in CAPABILITIES:
        value = selections[capability]
        if value is None:
            normalized[capability] = None
            continue
        if not isinstance(value, str) or not value.strip():
            raise PlanModelSelectionError(
                f"{capability} 的选择必须是非空字符串或 null", 422, f"selections.{capability}"
            )
        value = value.strip()
        if value in all_ids[capability]:
            normalized[capability] = value
            continue
        if any(value in all_ids[other] for other in CAPABILITIES if other != capability):
            raise PlanModelSelectionError(
                f"{capability} 选择的模型能力不匹配", 422, f"selections.{capability}"
            )
        raise PlanModelSelectionError(
            f"{capability} 选择的模型已下架", 409, f"selections.{capability}"
        )
    return normalized


class PlanModelSelectionError(ValueError):
    """选择校验失败：携带建议 HTTP 状态码与字段路径。"""

    def __init__(self, message: str, status: int = 422, field: str | None = None):
        super().__init__(message)
        self.status = status
        self.field = field


def save_selections(user_id: str, normalized: dict[str, str | None], repo) -> dict[str, str | None]:
    """持久化三键选择（null 表示清除该能力的偏好吗）。返回保存后的最终选择。"""
    for capability in CAPABILITIES:
        model_id = normalized.get(capability)
        repo.save_plan_model_selection(user_id, capability, model_id or "")
    return dict(normalized)