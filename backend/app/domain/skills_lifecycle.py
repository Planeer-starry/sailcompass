"""Skill 生命周期域层（M24c）：lifecycle 惰性读取、乐观锁变更与运行时发现聚合。

- `current_lifecycle`：只读投影，无 lifecycle 行时返回默认值（enabled=True/revision=1），
  读不写库（惰性初始化只发生在写路径）；
- `set_enabled`：归属校验（scope=import）→ 乐观锁（expected_revision）→ upsert（revision+1）；
  幂等策略 = 乐观锁：expected_revision 匹配才写，重复提交同一 revision 必 409；
- `runtime_skill_view`：聚合 manifest 条目（scope=project）与导入行（scope=import）并过滤停用，
  是「运行时发现排除停用 Skill」的唯一权威入口（当前系统运行时无 Skill 内容注入执行路径，
  排除语义以本发现层 + 测试锁定实现）。
"""
from __future__ import annotations

import time
from typing import Any

DEFAULT_ENABLED: bool = True
DEFAULT_REVISION: int = 1

_SCOPES = ("project", "import")


class SkillLifecycleError(Exception):
    """生命周期域错误基类；API 层按具体类型映射状态码。"""


class LifecycleNotFoundError(SkillLifecycleError):
    """skill 不存在（API 404）。"""


class LifecycleOwnershipError(SkillLifecycleError):
    """lifecycle 行归属与操作者不一致（API 404，跨账号隔离）。"""


class LifecycleRevisionConflictError(SkillLifecycleError):
    """expected_revision 与当前 revision 不一致（API 409，乐观锁冲突）。"""


class LifecycleValidationError(SkillLifecycleError):
    """参数类型/取值非法（API 400）。"""


def current_lifecycle(repo: Any, skill_id: str, scope: str) -> dict:
    """读取 lifecycle 投影；无行返回默认值，读不写库、永不抛错。"""
    row = repo.get_skill_lifecycle(skill_id, scope)
    if row is None:
        return {
            "id": skill_id,
            "enabled": DEFAULT_ENABLED,
            "revision": DEFAULT_REVISION,
            "owner_id": "",
        }
    return {
        "id": skill_id,
        "enabled": bool(row["enabled"]),
        "revision": int(row["revision"]),
        "owner_id": str(row.get("owner_id", "") or ""),
    }


def _ensure_import_ownership(
    repo: Any, skill_id: str, owner_id: str, row: dict | None
) -> None:
    """scope=import 的归属校验：lifecycle 行 owner 或导入记录 owner 不匹配即拒绝。

    导入记录按 owner 视角查询（list_skill_imports(user_id)）：查不到该 id 时，
    「不存在」与「属于他人」统一收敛为 LifecycleNotFoundError（API 层均映射 404，
    跨账号隔离语义不泄露他人资源存在性）。
    """
    if row is not None:
        row_owner = str(row.get("owner_id", "") or "")
        if row_owner and row_owner != owner_id:
            raise LifecycleOwnershipError("lifecycle 归属与操作者不一致")
        if row_owner:
            return
    imports = repo.list_skill_imports(owner_id)
    if not any(str(item.get("id", "")) == skill_id for item in imports):
        raise LifecycleNotFoundError("skill 导入不存在或无权管理")


def set_enabled(
    repo: Any,
    skill_id: str,
    scope: str,
    enabled: bool,
    expected_revision: int,
    operator_id: str,
    owner_id: str | None,
) -> dict:
    """变更启用状态：归属校验 → 乐观锁 → upsert（revision+1）；返回变更后投影。

    - 校验顺序 = 存在/归属 → 乐观锁（对齐 C-API-LIFECYCLE：存在性先于 body 合法性）；
    - operator_id 用于审计链路上下文，lifecycle 变更为单行自包含 upsert、不另写审计表，
      参数按合同签名保留；
    - owner_id=None 时跳过归属校验（scope=project 的管理员路径），落库 owner_id 为空串。
    """
    if scope not in _SCOPES:
        raise LifecycleValidationError("scope 必须是 project 或 import")
    if not isinstance(enabled, bool):
        raise LifecycleValidationError("enabled 必须是布尔值")
    if isinstance(expected_revision, bool) or not isinstance(expected_revision, int):
        raise LifecycleValidationError("expected_revision 必须是整数")

    row = repo.get_skill_lifecycle(skill_id, scope)

    if scope == "import" and owner_id is not None:
        _ensure_import_ownership(repo, skill_id, owner_id, row)

    current_revision = DEFAULT_REVISION if row is None else int(row["revision"])
    if current_revision != expected_revision:
        raise LifecycleRevisionConflictError("expected_revision 与当前 revision 不一致")

    stored_owner = owner_id if (scope == "import" and owner_id is not None) else ""
    updated = repo.upsert_skill_lifecycle(
        skill_id, scope, stored_owner, enabled, current_revision + 1, time.time()
    )
    return {
        "id": skill_id,
        "enabled": bool(updated["enabled"]),
        "revision": int(updated["revision"]),
        "owner_id": str(updated.get("owner_id", stored_owner) or ""),
    }


def runtime_skill_view(
    repo: Any, manifest_skills: list[dict], import_rows: list[dict]
) -> dict:
    """运行时发现聚合：manifest 条目 scope=project、导入行 scope=import，过滤停用条目。

    每条目经 current_lifecycle 判定启用状态（无 lifecycle 行按默认启用处理）；
    输出按 (scope, id) 排序保证确定性（M23 确定性组序教训）。
    """
    entries: list[dict] = []

    for item in manifest_skills:
        skill_id = str(item.get("id", "") or "")
        if not skill_id:
            continue
        life = current_lifecycle(repo, skill_id, "project")
        if not life["enabled"]:
            continue
        entries.append(
            {
                "id": skill_id,
                "name": str(item.get("name", "") or ""),
                "scope": "project",
                "enabled": life["enabled"],
                "revision": life["revision"],
            }
        )

    for row in import_rows:
        import_id = str(row.get("id", "") or "")
        if not import_id:
            continue
        life = current_lifecycle(repo, import_id, "import")
        if not life["enabled"]:
            continue
        entries.append(
            {
                "id": import_id,
                "name": str(row.get("name", "") or ""),
                "scope": "import",
                "enabled": life["enabled"],
                "revision": life["revision"],
            }
        )

    entries.sort(key=lambda entry: (entry["scope"], entry["id"]))
    return {"skills": entries}