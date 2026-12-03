"""合规结果格式化：把风险清单转成 Markdown 表格（直出存档与历史查看共用）。"""
import hashlib

from ..agents import compliance_check
from ..demo.builder import build_demo_result, demo_compliance_review
from ..storage.repository import get_repository
from . import tools
from .rules import active_ruleset

SECTION_NAMES: tuple[str, ...] = ("insight", "listing", "compliance", "quality")


def compliance_markdown(rows: list) -> str:
    """把合规风险清单转成 Markdown 表格：直出存档与历史查看共用（不依赖前端）"""
    header = "| 风险项 | 风险等级 | 依据 | 整改建议 | 需人工核实 | 处理状态 |\n|---|---|---|---|---|---|"
    lines = [header]
    for row in rows or []:
        cells = [
            row.get("item", ""), row.get("risk_level", ""), row.get("basis", ""),
            row.get("action", ""), row.get("need_verify", ""), row.get("action_status", "待处理"),
        ]
        lines.append("| " + " | ".join(str(cell).replace("|", "｜") for cell in cells) + " |")
    return "\n".join(lines)


def _row_key(item: str, basis: str) -> str:
    """合规行稳定标识：同 item|basis 重跑前后得到同一 key。"""
    return hashlib.sha1(f"{item}|{basis}".encode()).hexdigest()


def _carry_row_statuses(rows: list, old_status_map: dict) -> tuple[list, list]:
    """按 row_key 携带旧处理状态：命中旧行保留原状态并记入 preserved，其余回「待处理」。"""
    preserved = []
    final_rows = []
    for row in rows or []:
        item = str(row.get("item", "") or "")
        basis = str(row.get("basis", "") or "")
        key = _row_key(item, basis)
        old_status = old_status_map.get(key, "待处理")
        final_rows.append({
            "item": item,
            "risk_level": str(row.get("risk_level", "") or ""),
            "basis": basis,
            "action": str(row.get("action", "") or ""),
            "need_verify": str(row.get("need_verify", "") or ""),
            "action_status": old_status,
        })
        if old_status != "待处理":
            preserved.append(key)
    return final_rows, preserved


def recheck_compliance_business(task_id: str, demo: bool, cfg=None) -> dict:
    """重跑合规体检：按 row_key 保留旧处理状态，新增/变化的行回「待处理」并清 needs_review。"""
    repo = get_repository()
    task = repo.get_task(task_id)
    if task is None:
        return {"status": 404, "ok": False, "error": "任务不存在"}
    result = task.get("result") or {}
    if task.get("workflow_version") == 2:
        # M27 v2：重读前三段当前正文生成三检查，与风险行/快照/review 同事务保存
        if not result.get("product") or not result.get("insight") or not result.get("listing"):
            return {"status": 400, "ok": False, "error": "前三段还没有生成，无法核验"}
        info = task.get("info") or {}
        sections = ("product", "insight", "listing")
        v_before = {section: repo.get_current_version(task_id, section) for section in sections}
        old_status_map = {
            row["row_key"]: row.get("action_status") or "待处理"
            for row in repo.get_compliance_rows(task_id)
        }
        try:
            # 先取出本次重算使用的规则集，词库查询与快照版本都取自这次读取
            ruleset = active_ruleset()
            if demo:
                # 演示模式：规则生成三检查，不调用模型、不编造 pass
                checks = demo_compliance_review(info)["checks"]
                data = build_demo_result(info, ruleset)
                rows = data.get("compliance") or []
                raw = data.get("compliance_raw", "")
            else:
                word_result = tools.check_text(result.get("listing", ""), info.get("platform", ""), ruleset)
                rows, raw, checks = compliance_check(
                    info,
                    result.get("listing", ""),
                    cfg=cfg,
                    word_result=word_result,
                    review_context={"product": result.get("product", ""), "insight": result.get("insight", "")},
                )
        except Exception as e:
            return {"status": 500, "ok": False, "error": f"重算合规失败：{e}"}
        # 核验期间前三段任一版本变化：零写入返回 409，review 保持原 state
        v_after = {section: repo.get_current_version(task_id, section) for section in sections}
        if v_after != v_before:
            return {
                "status": 409,
                "ok": False,
                "error": "核验期间前三段内容已变化，请重试",
                "code": "COMPLIANCE_RECHECK_CONFLICT",
                "details": {"versions": v_before},
            }
        final_rows, preserved = _carry_row_statuses(rows, old_status_map)
        # 三检查填充对应段当前版本，state 置 current 后经组合方法同事务提交（含清 compliance 待复核标记）
        for section in sections:
            if isinstance(checks.get(section), dict):
                checks[section]["version"] = v_after[section]
        review = {"state": "current", "checks": checks}
        repo.commit_compliance_recheck(task_id, final_rows, raw, checks, ruleset["version"], review)
        return {"rows": repo.get_compliance_rows(task_id), "preserved": preserved}
    if not result.get("insight") or not result.get("listing"):
        return {"status": 400, "ok": False, "error": "前两段还没有生成，无法重算合规"}
    info = task.get("info") or {}
    old_status_map = {
        row["row_key"]: row.get("action_status") or "待处理"
        for row in repo.get_compliance_rows(task_id)
    }
    try:
        # 先取出本次重算使用的规则集，词库查询与快照版本都取自这次读取
        ruleset = active_ruleset()
        if demo:
            data = build_demo_result(info, ruleset)
            rows = data.get("compliance") or []
            raw = data.get("compliance_raw", "")
        else:
            word_result = tools.check_text(result.get("listing", ""), info.get("platform", ""), ruleset)
            rows, raw = compliance_check(info, result.get("listing", ""), cfg=cfg, word_result=word_result)
    except Exception as e:
        return {"status": 500, "ok": False, "error": f"重算合规失败：{e}"}
    final_rows, preserved = _carry_row_statuses(rows, old_status_map)
    repo.append_result(task_id, compliance=final_rows, compliance_raw=raw)
    repo.set_section_time(task_id, "compliance")
    section_versions = {section: repo.get_current_version(task_id, section) for section in SECTION_NAMES}
    repo.add_compliance_snapshot(
        task_id, section_versions, repo.get_compliance_rows(task_id), rules_version=ruleset["version"]
    )
    needs = [name for name in (task.get("needs_review") or []) if name != "compliance"]
    if needs != list(task.get("needs_review") or []):
        repo.update_task(task_id, needs_review=needs)
    return {"rows": repo.get_compliance_rows(task_id), "preserved": preserved}