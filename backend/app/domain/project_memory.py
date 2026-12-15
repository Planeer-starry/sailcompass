"""商品级长期记忆（3.0）：按商品项目保存可追溯、可失效的事实与用户确认的偏好。

存储沿用账号级 JSON 存储（``storage.selection``），命名空间 ``project-memory/v1``，
identifier = 项目（task）id。只保存**用户显式确认**的长期偏好/约束/决策；其余条目由真实
项目数据实时推导，不落库，不编造：

* ``user_input``     —— 任务当前资料（商品名称/市场/平台/类目/卖点/规格/语言），实时读取。
* ``audit_repair``   —— 「审查 → 定向修复 → 再审查」产生的修订事实（task.result.agent_repairs），
                         实时推导，绑定 audit_id；对应审查已不在当前审查历史时标为 ``stale``。
* ``user_confirmed`` —— 用户通过接口显式保存的偏好/约束/决策（落库，带 recorded_at / revision）。

读取时**重新校验来源是否仍然有效**：过期/stale 的条目不当作当前事实使用。
调用方必须已校验 owner（本模块的函数也做 owner 存在性检查，不依赖调用方记忆）。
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
    """记忆内容不合法（API 层转为 VALIDATION_ERROR）。"""


def _memory_id(*parts) -> str:
    return "mem-" + fingerprint(list(parts))[:16]


def _stored(repo, owner: str, project: str) -> dict:
    raw = repo.selection.get(owner, SPACE, project)
    if not isinstance(raw, dict) or not isinstance(raw.get("entries"), list):
        return {"revision": 0, "updated_at": None, "entries": []}
    if raw.get("project_id") not in (None, project):
        return {"revision": 0, "updated_at": None, "entries": []}
    return raw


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
    """审查修复事实：来自 task.result.agent_repairs；对应审查不在当前历史 → stale。"""
    project = str(project or task.get("id") or "")
    result = task.get("result") or {}
    audit_ids = {a.get("audit_id") for a in (result.get("agent_audits") or [])
                 if isinstance(a, dict) and a.get("audit_id")}
    entries = []
    for repair in result.get("agent_repairs") or []:
        if not isinstance(repair, dict) or repair.get("state") not in ("reviewed", "unchanged", "failed"):
            continue
        followup = repair.get("followup_audit_id") or repair.get("audit_id")
        alive = bool(followup) and followup in audit_ids
        for change in repair.get("changes") or []:
            if not isinstance(change, dict):
                continue
            section = str(change.get("section") or "")
            entries.append({
                "memory_id": _memory_id("audit_repair", project, repair.get("audit_id"),
                                        repair.get("attempt"), section),
                "kind": "decision", "key": "repair:" + section,
                "label": "审查修复记录",
                "text": (f"第 {repair.get('attempt')} 轮定向修订：{SECTION_LABELS.get(section, section)} "
                         f"从 v{change.get('from_version')} 修订到 v{change.get('to_version')}"),
                "source": "audit_repair",
                "source_ref": {
                    "task_id": project, "section": section,
                    "from_version": change.get("from_version"), "to_version": change.get("to_version"),
                    "attempt": repair.get("attempt"), "audit_id": repair.get("audit_id"),
                    "followup_audit_id": repair.get("followup_audit_id"),
                },
                "value_hash": fingerprint([repair.get("audit_id"), section,
                                           change.get("from_version"), change.get("to_version")])[:16],
                "recorded_at": repair.get("finished_at"),
                "status": "active" if alive else "stale",
                "stale": not alive, "editable": False,
            })
    return entries


def _confirmed_entries(raw: dict) -> list[dict]:
    out = []
    for item in raw.get("entries") or []:
        if not isinstance(item, dict) or item.get("forgotten"):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        out.append({
            "memory_id": str(item.get("memory_id") or ""),
            "kind": item.get("kind") if item.get("kind") in KINDS else "preference",
            "key": str(item.get("key") or ""), "label": str(item.get("label") or "用户确认"),
            "text": text[:MAX_TEXT], "source": "user_confirmed",
            "source_ref": {"task_id": item.get("task_id"), "confirmed_at": item.get("recorded_at")},
            "value_hash": item.get("value_hash") or fingerprint(text)[:16],
            "recorded_at": item.get("recorded_at"), "status": "active", "stale": False, "editable": True,
        })
    return out


def snapshot(repo, owner: str, task: dict, project: str = "") -> dict:
    """完整记忆快照：实时推导条目 + 用户确认条目。project 由调用方传入（task dict 不含 id）。"""
    project = str(project or task.get("id") or "")
    raw = _stored(repo, owner, project)
    facts, repairs, confirmed = input_entries(task, project), audit_entries(task, project), _confirmed_entries(raw)
    entries = [*facts, *repairs, *confirmed]
    return {
        "project_id": project,
        "revision": int(raw.get("revision") or 0),
        "updated_at": raw.get("updated_at"),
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
    """保存一条用户确认的长期记忆。返回 (entry, created)；同内容重复提交幂等。"""
    project = str(project or task.get("id") or "")
    if not owner or task.get("owner_id") != owner:
        raise MemoryError("项目归属不匹配")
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
    raw = _stored(repo, owner, project)
    entries = [e for e in raw.get("entries") or [] if isinstance(e, dict) and not e.get("forgotten")]
    memory_id = _memory_id("user_confirmed", project, kind, key, fingerprint(text))
    for existing in entries:
        if existing.get("memory_id") == memory_id:
            return existing, False
    if len(entries) >= MAX_STORED:
        raise MemoryError(f"每个项目最多保存 {MAX_STORED} 条用户确认记忆，请先删除不需要的条目")
    entry = {
        "memory_id": memory_id, "task_id": project, "kind": kind, "key": key, "label": label,
        "text": text, "value_hash": fingerprint(text)[:16], "recorded_at": time.time(),
    }
    entries.append(entry)
    repo.selection.put(owner, SPACE, project, {
        "project_id": project, "revision": int(raw.get("revision") or 0) + 1,
        "updated_at": time.time(), "entries": entries,
    })
    return entry, True


def forget(repo, owner: str, task: dict, project: str, memory_id: str) -> bool:
    """删除一条用户确认的记忆（实时推导的 user_input / audit_repair 不可删）。"""
    project = str(project or task.get("id") or "")
    raw = _stored(repo, owner, project)
    entries = [e for e in raw.get("entries") or [] if isinstance(e, dict)]
    kept = [e for e in entries if e.get("memory_id") != memory_id]
    if len(kept) == len(entries):
        return False
    repo.selection.put(owner, SPACE, project, {
        "project_id": project, "revision": int(raw.get("revision") or 0) + 1,
        "updated_at": time.time(), "entries": kept,
    })
    return True
