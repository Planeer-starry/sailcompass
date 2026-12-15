"""商品级长期记忆（3.0）：按商品项目保存可追溯、可失效的事实与用户确认的偏好。

存储沿用账号级 JSON 存储（``storage.selection``），命名空间 ``project-memory/v1``：
**每条用户确认记忆一个独立记录**（identifier = memory_id），靠仓储的原子 upsert 写入，
避免并发读改写丢数据。其余条目由真实项目数据实时推导，不落库，不编造：

* ``user_input``     —— 任务当前资料（商品名称/市场/平台/类目/卖点/规格/语言），实时读取。
* ``audit_repair``   —— 「审查 → 定向修复 → 再审查」产生的修订事实（task.result.agent_repairs），
  实时推导；只有 ``state == "reviewed"`` 且复审 audit 存在、source_versions[section] 与
  ``task.current_versions[section]`` 都等于该修订的 to_version、且 compliance_review 仍为
  ``current`` 时才是 active，否则 ``stale``（不当作当前事实）。
* ``user_confirmed`` —— 用户经接口显式保存的偏好/约束/决策/事实（落库，同 (kind,key) 唯一）。

读取时重新校验来源是否仍然有效。所有函数都做 owner 校验（不依赖调用方记忆）。
"""
from __future__ import annotations

import re
import time

from .agent_audit import fingerprint

SPACE = "project-memory/v1"
KINDS = ("preference", "constraint", "decision", "fact")
MAX_TEXT = 500
MAX_KEY = 40
MAX_LABEL = 40
MAX_STORED = 60

FACTS = (
    ("product", "商品名称"),
    ("market", "目标市场"),
    ("platform", "销售平台"),
    ("category", "商品类目"),
    ("selling_points", "卖点"),
    ("params", "商品规格"),
    ("languages", "目标语言"),
)
SECTION_LABELS = {"product": "产品分析", "insight": "市场洞察", "listing": "Listing 优化", "compliance": "合规审查"}
KEY_RE = re.compile(rf"^[A-Za-z0-9_\-\u4e00-\u9fff]{{1,{MAX_KEY}}}$")


class MemoryError(ValueError):
    """记忆内容不合法，或项目归属不匹配。"""


def _memory_id(*parts) -> str:
    return "mem-" + fingerprint(list(parts))[:16]


def _guard(owner: str, task: dict) -> None:
    if not owner or not isinstance(task, dict) or task.get("owner_id") != owner:
        raise MemoryError("项目归属不匹配")


def _value_text(value) -> str:
    if isinstance(value, (list, tuple)):
        return "、".join(str(item).strip() for item in value if str(item).strip())
    return str(value or "").strip()


def input_entries(task: dict, project: str = "") -> list[dict]:
    """来自任务当前资料的事实（实时，不落库；空值不产生记忆）。"""
    info = task.get("info") or {}
    project = str(project or task.get("id") or "")
    entries = []
    for field, label in FACTS:
        text = _value_text(info.get(field))
        if not text:
            continue
        entries.append({
            "memory_id": _memory_id("user_input", project, field),
            "kind": "fact", "key": field, "label": label, "text": text[:MAX_TEXT],
            "source": "user_input", "source_ref": {"task_id": project, "field": field},
            "value_hash": fingerprint(text)[:16], "recorded_at": task.get("created"),
            "status": "active", "stale": False, "editable": False,
        })
    return entries


def audit_entries(task: dict, project: str = "") -> list[dict]:
    """审查修复事实：来自 task.result.agent_repairs；只有被复审确认且仍对应当前正文版本才算 active。"""
    project = str(project or task.get("id") or "")
    result = task.get("result") or {}
    audits = [a for a in (result.get("agent_audits") or []) if isinstance(a, dict)]
    by_id = {a.get("audit_id"): a for a in audits if a.get("audit_id")}
    current = task.get("current_versions") or {}
    review = task.get("compliance_review") or {}
    review_current = isinstance(review, dict) and review.get("state") == "current"
    entries = []
    for repair in result.get("agent_repairs") or []:
        if not isinstance(repair, dict) or repair.get("state") not in ("reviewed", "unchanged", "failed"):
            continue
        followed = by_id.get(repair.get("followup_audit_id")) if repair.get("state") == "reviewed" else None
        for change in repair.get("changes") or []:
            if not isinstance(change, dict):
                continue
            section = str(change.get("section") or "")
            to_version = change.get("to_version")
            followup_versions = (followed or {}).get("source_versions") or {}
            alive = bool(
                followed is not None and review_current
                and followup_versions.get(section) == to_version
                and current.get(section) == to_version
            )
            entries.append({
                "memory_id": _memory_id("audit_repair", project, repair.get("audit_id"),
                                        repair.get("attempt"), section),
                "kind": "decision", "key": "repair:" + section,
                "label": "审查修复记录",
                "text": (f"第 {repair.get('attempt')} 轮定向修订：{SECTION_LABELS.get(section, section)} "
                         f"从 v{change.get('from_version')} 修订到 v{to_version}"
                         + ("" if alive else "（已不是当前版本，需复核）")),
                "source": "audit_repair",
                "source_ref": {
                    "task_id": project, "section": section,
                    "from_version": change.get("from_version"), "to_version": to_version,
                    "attempt": repair.get("attempt"), "audit_id": repair.get("audit_id"),
                    "followup_audit_id": repair.get("followup_audit_id"),
                    "state": repair.get("state"),
                },
                "value_hash": fingerprint([repair.get("audit_id"), section,
                                           change.get("from_version"), to_version])[:16],
                "recorded_at": repair.get("finished_at"),
                "status": "active" if alive else "stale",
                "stale": not alive, "editable": False,
            })
    return entries


def _normalize_confirmed(item: dict) -> dict:
    text = str(item.get("text") or "").strip()
    return {
        "memory_id": str(item.get("memory_id") or ""),
        "kind": item.get("kind") if item.get("kind") in KINDS else "preference",
        "key": str(item.get("key") or ""), "label": str(item.get("label") or "用户确认"),
        "text": text[:MAX_TEXT], "source": "user_confirmed",
        "source_ref": {"task_id": item.get("project_id"), "confirmed_at": item.get("recorded_at")},
        "value_hash": item.get("value_hash") or fingerprint(text)[:16],
        "recorded_at": item.get("recorded_at"), "status": "active", "stale": False, "editable": True,
    }


def confirmed_entries(repo, owner: str, project: str) -> list[dict]:
    rows = []
    for item in repo.selection.list(owner, SPACE):
        if not isinstance(item, dict) or item.get("project_id") != project:
            continue
        if not str(item.get("text") or "").strip():
            continue
        rows.append(_normalize_confirmed(item))
    rows.sort(key=lambda row: row.get("recorded_at") or 0)
    return rows


def snapshot(repo, owner: str, task: dict, project: str = "") -> dict:
    """完整记忆快照：实时推导条目 + 用户确认条目。"""
    _guard(owner, task)
    project = str(project or task.get("id") or "")
    confirmed = confirmed_entries(repo, owner, project)
    entries = [*input_entries(task, project), *audit_entries(task, project), *confirmed]
    times = [e["recorded_at"] for e in confirmed if isinstance(e.get("recorded_at"), (int, float))]
    return {
        "project_id": project,
        "updated_at": max(times) if times else None,
        "confirmed_count": len(confirmed),
        "entries": entries,
        "counts": {
            "total": len(entries), "active": sum(1 for e in entries if not e.get("stale")),
            "stale": sum(1 for e in entries if e.get("stale")),
            "user_confirmed": len(confirmed),
        },
        "limits": {"max_text": MAX_TEXT, "max_stored": MAX_STORED},
    }


def recall(repo, owner: str, task: dict, project: str = "", query: str | None = None,
           *, limit: int = 12) -> list[dict]:
    """给工具/规划器读取的活跃记忆（可按关键词过滤；不返回 stale 条目）。"""
    rows = [e for e in snapshot(repo, owner, task, project)["entries"] if not e.get("stale")]
    if query and query.strip():
        needles = [part for part in re.split(r"\s+", query.strip().lower()) if part]
        rows = [e for e in rows if any(n in (e["text"] + " " + e["label"] + " " + e["key"]).lower() for n in needles)]
    return rows[: max(0, int(limit))]


def add_confirmed(repo, owner: str, task: dict, project: str, *, kind: str, key: str, text: str,
                  label: str = "") -> tuple[dict, bool]:
    """保存一条用户确认的长期记忆。同 (kind,key) 唯一：同文本幂等；新文本覆盖旧值（返回 created=True）。"""
    _guard(owner, task)
    project = str(project or task.get("id") or "")
    kind = (kind or "").strip()
    if kind not in KINDS:
        raise MemoryError("kind 只允许 " + "、".join(KINDS))
    key = (key or "").strip()
    if not KEY_RE.match(key):
        raise MemoryError("key 只能是 1-40 位的字母、数字、下划线、连字符或中文")
    text = (text or "").strip()
    if not text:
        raise MemoryError("记忆内容不能为空")
    if len(text) > MAX_TEXT:
        raise MemoryError(f"记忆内容不超过 {MAX_TEXT} 字")
    label = (label or "").strip()[:MAX_LABEL] or "用户确认"
    memory_id = _memory_id("user_confirmed", project, kind, key)
    existing = repo.selection.get(owner, SPACE, memory_id)
    if isinstance(existing, dict) and existing.get("project_id") == project:
        if str(existing.get("text") or "").strip() == text and existing.get("label") == label:
            return _normalize_confirmed(existing), False
    else:
        if len(confirmed_entries(repo, owner, project)) >= MAX_STORED:
            raise MemoryError(f"每个项目最多保存 {MAX_STORED} 条用户确认记忆，请先删除不需要的条目")
    record = {
        "project_id": project, "memory_id": memory_id, "kind": kind, "key": key, "label": label,
        "text": text, "value_hash": fingerprint(text)[:16], "recorded_at": time.time(),
    }
    repo.selection.put(owner, SPACE, memory_id, record)
    return _normalize_confirmed(record), True


def forget(repo, owner: str, task: dict, project: str, memory_id: str) -> bool:
    """删除一条用户确认的记忆（实时推导的 user_input / audit_repair 不可删）。"""
    _guard(owner, task)
    project = str(project or task.get("id") or "")
    record = repo.selection.get(owner, SPACE, memory_id)
    if not isinstance(record, dict) or record.get("project_id") != project:
        return False
    return repo.selection.delete(owner, SPACE, memory_id)
