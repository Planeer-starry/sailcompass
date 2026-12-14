"""合规结果格式化：把风险清单转成 Markdown 表格（直出存档与历史查看共用）。"""
import hashlib
import time
from uuid import uuid4

from ..agents import compliance_check
from ..demo.builder import build_demo_result, demo_compliance_review
from ..storage.repository import audited_snapshot_checks, get_repository
from . import tools
from .release_review import build_agent_audit, registry_evidence
from .rules import active_ruleset

SECTION_NAMES: tuple[str, ...] = ("insight", "listing", "compliance", "quality")

# M28：质检结论小节的三检查状态中文标签（英文键、中文值既有惯例）
_CHECK_STATUS_LABELS: dict[str, str] = {
    "pass": "未发现风险",
    "risk": "发现风险",
    "manual_review": "需人工核验",
}

# M28：质检结论小节的段名中文映射（三检查只覆盖前三段）
_CHECK_SECTION_NAMES: dict[str, str] = {
    "product": "产品分析",
    "insight": "市场洞察",
    "listing": "上架文案",
}


def compliance_markdown(rows: list, checks: dict | None = None) -> str:
    """把合规风险清单转成 Markdown 表格：直出存档与历史查看共用（不依赖前端）。

    M28：checks 为三检查 dict 时在表格后追加「质检结论（合规末段核验）」小节——
    每段一行状态汇总（status 中文标签 + summary），status=risk 的段追加矛盾提示行；
    checks 为空（None/{}）时输出与不带 checks 参数逐字符一致（v1 全部调用点不变）。
    """
    header = "| 风险项 | 风险等级 | 依据 | 整改建议 | 需人工核实 | 处理状态 |\n|---|---|---|---|---|---|"
    lines = [header]
    for row in rows or []:
        cells = [
            row.get("item", ""), row.get("risk_level", ""), row.get("basis", ""),
            row.get("action", ""), row.get("need_verify", ""), row.get("action_status", "待处理"),
        ]
        lines.append("| " + " | ".join(str(cell).replace("|", "｜") for cell in cells) + " |")
    markdown = "\n".join(lines)
    if not checks:
        return markdown
    summary_lines = []
    for section, check in checks.items():
        if not isinstance(check, dict):
            continue
        status = str(check.get("status", ""))
        label = _CHECK_STATUS_LABELS.get(status, status)
        summary = str(check.get("summary", "") or "")
        name = _CHECK_SECTION_NAMES.get(str(section), str(section))
        summary_lines.append(f"- {name}：{label}——{summary}")
        if status == "risk":
            summary_lines.append("  - 矛盾提示：该段核验发现风险，见上表相关风险项")
    return markdown + "\n\n## 质检结论（合规末段核验）\n" + "\n".join(summary_lines)


def _row_key(item: str, basis: str) -> str:
    """合规行稳定标识：同 item|basis 重跑前后得到同一 key。"""
    return hashlib.sha1(f"{item}|{basis}".encode()).hexdigest()


def _carry_row_statuses(rows: list, previous_rows: list, *, check_obligations: bool = False) -> tuple[list, list]:
    """v1 沿用 row_key；v2 还需风险级别、整改要求和核实要求全部未变。"""
    previous = {row["row_key"]: row for row in previous_rows}
    preserved = []
    final_rows = []
    for row in rows or []:
        item = str(row.get("item", "") or "")
        basis = str(row.get("basis", "") or "")
        key = _row_key(item, basis)
        prior = previous.get(key) or {}
        old_status = prior.get("action_status") or "待处理"
        if check_obligations and any(
            str(prior.get(field) or "") != str(row.get(field) or "")
            for field in ("risk_level", "action", "need_verify")
        ):
            old_status = "待处理"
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


def recheck_compliance_business(task_id: str, demo: bool, cfg=None, lease_id: str | None = None) -> dict:
    """重跑合规体检：按 row_key 保留旧处理状态，新增/变化的行回「待处理」并清 needs_review。"""
    # M28：函数内导入避免模块级循环依赖（pipeline 顶部 import 本模块）
    from .pipeline import snapshot_sections_for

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
        stored = {section: repo.get_section_content_by_version(task_id, section, version)
                  for section, version in v_before.items()}
        if any(stored[section] is not None and stored[section] != result.get(section) for section in sections):
            return {"status": 409, "ok": False, "error": "正文版本已变化，请刷新后重新核验"}
        previous_rows = repo.get_compliance_rows(task_id)
        manual_run = None
        try:
            # 先取出本次重算使用的规则集，词库查询与快照版本都取自这次读取
            ruleset = active_ruleset()
            if demo:
                # 演示模式：规则生成三检查，不调用模型、不编造 pass
                data = build_demo_result(
                    info, ruleset, saved_sections={name: result[name] for name in sections},
                    review=demo_compliance_review(info),
                )
                checks = data["compliance_review"]["checks"]
                rows = data.get("compliance") or []
                raw = data.get("compliance_raw", "")
            else:
                identity = uuid4().hex
                manual_run = {"run_id": identity, "execution_id": identity, "task_id": task_id,
                              "agent_id": "agent_4", "agent_name": "独立审查", "section": "compliance",
                              "input_versions": v_before, "started_at": time.time(), "state": "running",
                              "finished_at": None, "phase": "human-recheck", "demo": False}
                repo.append_result(task_id, agent_runs=[*(result.get("agent_runs") or []), manual_run])
                word_result = tools.check_text(result.get("listing", ""), info.get("platform", ""), ruleset)
                latest_audit = next(iter(reversed(result.get("agent_audits") or [])), None)
                evidence = [{"finding_id": entry["finding_id"], "note": entry["note"]}
                            for entry in (result.get("audit_actions") or [])
                            if latest_audit and entry["audit_id"] == latest_audit["audit_id"]
                            and entry["action"] == "provide_evidence"][-8:]
                context = {"product": result.get("product", ""), "insight": result.get("insight", "")}
                if evidence:
                    context["human_evidence"] = evidence
                rows, raw, checks = compliance_check(
                    info,
                    result.get("listing", ""),
                    cfg=cfg,
                    word_result=word_result,
                    review_context=context,
                )
        except Exception:
            if manual_run:
                saved = (repo.get_task(task_id) or {}).get("result") or {}
                if not lease_id or (saved.get("_agent_lease") or {}).get("id") == lease_id:
                    manual_run.update(state="failed", error_code="AUDIT_FAILED", finished_at=time.time())
                    repo.append_result(task_id, agent_runs=[*(result.get("agent_runs") or []), manual_run])
            return {"status": 500, "ok": False, "error": "重算合规失败，请检查模型状态后重试。"}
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
        final_rows, preserved = _carry_row_statuses(rows, previous_rows, check_obligations=True)
        # 三检查填充对应段当前版本，state 置 current 后经组合方法同事务提交（含清 compliance 待复核标记）
        for section in sections:
            if isinstance(checks.get(section), dict):
                checks[section]["version"] = v_after[section]
        review = {"state": "current", "checks": checks}
        # M28：recheck 快照段集按任务版本选择（v2 四段不含 quality）；调用方组装，storage 不 import domain
        section_versions = {
            section: repo.get_current_version(task_id, section)
            for section in snapshot_sections_for(int(task.get("workflow_version", 1)))
        }
        # 同一事务更新执行详情中的词检记录，避免展示上次 Listing 的命中词。
        trace = dict(result.get("tool_trace") or {})
        if demo:
            trace.update({name: data["tool_trace"][name] for name in ("word_check", "trademark_check")})
        else:
            trace["word_check"] = word_result
        metadata = {"tool_trace": trace}
        snapshot_checks = checks
        if not demo:
            history, audit = build_agent_audit(
                repo, task_id, info, checks, final_rows, {name: result[name] for name in sections},
                v_after, raw, ruleset["version"], "human-recheck",
            )
            snapshot_checks = audited_snapshot_checks(checks, audit["audit_id"])
            finished = time.time()
            manual_run.update(state="completed", finished_at=finished, duration=finished - manual_run["started_at"],
                              output_version=section_versions.get("compliance"))
            metadata.update({"agent_runs": [*(result.get("agent_runs") or []), manual_run],
                        "agent_audits": history, "review_sources": {
                "rules_version": ruleset["version"], "versions": v_after, "audit_id": audit["audit_id"],
                "items": registry_evidence(ruleset.get("rules", []), info, word_result),
            }})
        if not repo.commit_compliance_recheck(
            task_id, final_rows, raw, snapshot_checks, ruleset["version"], review, section_versions,
            metadata=metadata, lease_id=lease_id, expected_rows=previous_rows,
        ):
            return {"status": 409, "ok": False, "error": "正文版本、风险处理记录或执行状态已变化，请刷新后重新核验"}
        return {"rows": repo.get_compliance_rows(task_id), "preserved": preserved}
    if not result.get("insight") or not result.get("listing"):
        return {"status": 400, "ok": False, "error": "前两段还没有生成，无法重算合规"}
    info = task.get("info") or {}
    previous_rows = repo.get_compliance_rows(task_id)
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
    final_rows, preserved = _carry_row_statuses(rows, previous_rows)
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
