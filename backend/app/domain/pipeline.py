"""后台报告流水线，按工作流版本串行执行并记录段落版本。"""
import time
from uuid import uuid4

from ..agents import compliance_check, localize_listing, market_insight, opportunity_score, quality_check
from ..agents.pipeline_agents import product_analysis, repair_agent_output
from ..demo.builder import build_demo_result
from ..storage import memory as task_manager
from ..storage.llm_trace import llm_scope
from ..storage.report_jobs import ExecutionLeaseLost, worker_id
from ..storage.repository import audited_snapshot_checks, get_repository
from . import tools
from .compliance import SECTION_NAMES, compliance_markdown
from .opportunity import demo_opportunity_score
from .report_stream import PREVIEW_KEY, ReportPreview
from .agent_audit import AGENTS, AGENT_NAMES, RUN_LEASE_SECONDS, SOURCES, repair_budget, repair_excerpt
from .release_review import build_agent_audit, registry_evidence
from .rules import active_ruleset

DEMO_STEP_SECONDS = 0.6      # 每段模拟耗时：四段 2.4 秒，配合前端 1.5 秒轮询可在 3 秒内出结果

PIPELINE_STAGES: tuple[str, ...] = ("insight", "listing", "compliance", "quality")

STAGE_PREREQUISITES: dict[str, tuple[str, ...]] = {
    "insight": (),
    "listing": ("insight",),
    "compliance": ("listing",),
    "quality": ("insight", "listing", "compliance"),
}

# M24a 工作流 v2：product 首段；M28 起 v2 收窄为四段，quality 段删除——
# 交叉质检职责由 M27 合规末段核验（质检结论小节）承接；前置表与阶段列表按版本配套
PIPELINE_STAGES_V2: tuple[str, ...] = ("product", "insight", "listing", "compliance")

STAGE_PREREQUISITES_V2: dict[str, tuple[str, ...]] = {
    "product": (),
    "insight": ("product",),
    "listing": ("product", "insight"),
    "compliance": ("product", "insight", "listing"),
}

def _save_stage_version(task_id: str, stage: str, content: str, serial: bool, reason: str = "") -> None:
    task_manager.set_section_time(task_id, stage)
    if serial:
        instruction = reason or ("流水线重试" if task_manager.get_revisions(task_id, stage) else "首次直出")
        version = task_manager.add_revision(task_id, stage, content, instruction)
        if version is None:
            raise ValueError("未能保存段落版本")
    else:
        version = 1
        task_manager.add_revision(task_id, stage, content, "首次直出", version=version)
    task_manager.set_current_version(task_id, stage, version)


def _valid_text(value, serial: bool) -> str:
    if serial and (not isinstance(value, str) or not value.strip() or len(value) > 100_000):
        raise ValueError("模型未返回可用正文")
    return value


class _Execution:
    def __init__(self, task_id: str, task: dict, run_id: str, demo: bool):
        self.task_id, self.run_id, self.demo = task_id, run_id, demo
        result = task.get("result") or {}
        self.rows = list(result.get("agent_runs") or [])
        self.repair_history = list(result.get("agent_repairs") or [])
        self.serial = task.get("workflow_version") == 2
        self.stage = None

    def begin(self) -> None:
        if self.serial:
            for row in self.rows:
                if row["state"] == "running":
                    row.update(state="interrupted", error_code="INTERRUPTED")
            for repair in self.repair_history:
                if repair["state"] == "running":
                    repair.update(state="interrupted", error_code="INTERRUPTED")
            self._write(agent_repairs=self.repair_history)

    def assert_active(self) -> None:
        if not self.serial:
            return
        task = task_manager.get_task(self.task_id)
        lease = ((task or {}).get("result") or {}).get("_agent_lease") or {}
        from ..storage.report_jobs import valid_lease
        if not valid_lease(lease, self.run_id):
            raise ExecutionLeaseLost("当前工作流已由另一执行接管")

    def start(self, section: str, phase: str = "generate", attempt: int = 0) -> None:
        self.assert_active()
        versions = {name: task_manager.get_current_version(self.task_id, name)
                    for name in STAGE_PREREQUISITES_V2.get(section, ())}
        if phase == "repair":
            versions[section] = task_manager.get_current_version(self.task_id, section)
        self.stage = {"run_id": self.run_id, "execution_id": uuid4().hex, "section": section,
                      "task_id": self.task_id, "agent_id": AGENTS.get(section), "agent_name": AGENT_NAMES.get(section),
                      "state": "running", "input_versions": versions,
                      "phase": phase, "retry_count": attempt,
                      "started_at": time.time(), "finished_at": None, "demo": self.demo}
        self.rows.append(self.stage)
        self._write()

    def finish(self, state: str, error_code: str = "") -> None:
        if self.stage is not None:
            self.assert_active()
            finished = time.time()
            self.stage.update(state=state, finished_at=finished, error_code=error_code,
                              duration=finished - self.stage["started_at"])
            if state == "completed":
                self.stage["output_version"] = task_manager.get_current_version(self.task_id, self.stage["section"])
            self._write()
            self.stage = None

    def _write(self, **metadata) -> None:
        if self.serial:
            metadata["_agent_lease"] = {"id": self.run_id, "kind": "pipeline",
                                        "expires_at": time.time() + RUN_LEASE_SECONDS}
        task_manager.append_result(self.task_id, agent_runs=[dict(row) for row in self.rows], **metadata)


def stages_for(workflow_version: int) -> tuple[str, ...]:
    """按任务版本选择阶段列表：v2 为四段（product 首段、无 quality），其余版本沿用旧四段。"""
    return PIPELINE_STAGES_V2 if workflow_version == 2 else PIPELINE_STAGES


def snapshot_sections_for(workflow_version: int) -> tuple[str, ...]:
    """按任务版本选择快照段集：v2 四段（不含 quality），其余沿用 SECTION_NAMES（v1 四段）。"""
    return PIPELINE_STAGES_V2 if workflow_version == 2 else SECTION_NAMES


class MissingPrerequisiteError(RuntimeError):
    """起始段所需的前置结果缺失，供 HTTP 层同步返回 409。"""

    def __init__(self, stage: str, missing: tuple[str, ...]):
        self.stage = stage
        self.missing = tuple(missing)
        super().__init__(
            f"缺少「{stage}」的前置段落：{'、'.join(self.missing)}；请先生成前置段落后再重试"
        )


def has_result(task: dict, section: str) -> bool:
    """判断任务中某段落是否已有可复用的结果。"""
    value = (task.get("result") or {}).get(section)
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return len(value) > 0
    return value is not None


def write_compliance_snapshot(task_id: str, rules_version: int = 0, checks: dict | None = None) -> None:
    """合规结果落库后追加一条不可变快照，记录当时的段落版本集（按任务版本选段集）、合规行与该次体检使用的规则集版本；
    v2 初次核验时附带三检查（checks），v1/重试路径不传保持现状。"""
    repo = get_repository()
    version = int((task_manager.get_task(task_id) or {}).get("workflow_version", 1))
    section_versions = {section: repo.get_current_version(task_id, section) for section in snapshot_sections_for(version)}
    repo.add_compliance_snapshot(
        task_id, section_versions, repo.get_compliance_rows(task_id), rules_version=rules_version, checks=checks
    )


def stale_dependency(task: dict, start: str) -> str | None:
    """Return the first generated prerequisite whose recorded inputs have changed."""
    versions = task.get("current_versions") or {}
    rows = (task.get("result") or {}).get("agent_runs") or []
    for section in STAGE_PREREQUISITES_V2.get(start, ()):
        row = next((entry for entry in reversed(rows)
                    if entry.get("section") == section and entry.get("state") == "completed"
                    and entry.get("output_version") == versions.get(section)), None)
        if not row:
            continue  # Historical/manual revisions have no generation lineage.
        inputs = row.get("input_versions") or {}
        if any(name in inputs and inputs[name] != versions.get(name)
               for name in STAGE_PREREQUISITES_V2[section]):
            return section
    return None


def check_prerequisites(task: dict, start_stage: str, workflow_version: int = 1) -> None:
    """校验起始段的前置结果均在，否则抛出 MissingPrerequisiteError。未知段视为无前置。"""
    prerequisites = STAGE_PREREQUISITES_V2 if workflow_version == 2 else STAGE_PREREQUISITES
    missing = tuple(
        prereq
        for prereq in prerequisites.get(start_stage, ())
        if not has_result(task, prereq)
    )
    if missing:
        raise MissingPrerequisiteError(start_stage, missing)


def run_demo_pipeline(task_id: str, from_stage: str | None = None) -> None:
    """演示流水线：从 from_stage 起写入内置示例结果，前置段只读复用，全程不调用 LLM。"""
    task = task_manager.get_task(task_id) or {}
    version = int(task.get("workflow_version", 1))
    stages = stages_for(version)
    start = from_stage if from_stage in stages else stages[0]
    start_idx = stages.index(start)
    try:
        check_prerequisites(task, start, workflow_version=version)
    except MissingPrerequisiteError as exc:
        task_manager.update_task(task_id, status="failed", error=str(exc), failed_stage=start)
        return

    current_stage = start
    run_id = worker_id(task_id) or uuid4().hex
    execution = _Execution(task_id, task, run_id, demo=True)
    execution.begin()
    try:
        info = task.get("info", {}) or {}
        # 一次体检只读一次规则集，演示结果的词库查询与快照版本都来自这次读取
        ruleset = active_ruleset()
        # 合规段单独续跑时，按之前保存的正文核验，不用新模板覆盖用户改稿。
        saved = {name: task["result"][name] for name in stages[:start_idx]} if version == 2 else {}
        data = build_demo_result(info, ruleset, saved_sections=saved)
        if start_idx == 0:
            task_manager.append_result(
                task_id, demo=True, demo_notice=data.get("demo_notice", ""), tool_trace=data.get("tool_trace", {})
            )
        else:
            task_manager.append_result(task_id, demo=True, demo_notice=data.get("demo_notice", ""))
        rows = [dict(row, action_status="待处理") for row in data.get("compliance", [])]
        compliance_patch = {"compliance": rows, "compliance_raw": data.get("compliance_raw", "")}
        if version == 2:
            if start_idx:
                trace = dict((task.get("result") or {}).get("tool_trace") or {})
                trace.update({name: data["tool_trace"][name] for name in ("word_check", "trademark_check")})
                compliance_patch["tool_trace"] = trace
            # M27：v2 初次生成 compliance 段时写入规则生成的核验结论；三 checks 填充当前段版本（demo 初次均为 1）
            demo_review = data.get("compliance_review")
            if isinstance(demo_review, dict):
                compliance_patch["compliance_review"] = {
                    "state": demo_review.get("state", "current"),
                    "checks": {
                        sec: {**check, "version": 1}
                        for sec, check in (demo_review.get("checks") or {}).items()
                        if isinstance(check, dict)
                    },
                }
        if version == 2:
            # M28：v2 四段（product/insight/listing/compliance），不含 quality patch——交叉质检并入合规末段核验
            steps = [
                ("product", {"product": data.get("product", "")}),
                ("insight", {"insight": data.get("insight", "")}),
                ("listing", {"listing": data.get("listing", "")}),
                ("compliance", compliance_patch),
            ]
        else:
            steps = [
                ("insight", {"insight": data.get("insight", "")}),
                ("listing", {"listing": data.get("listing", "")}),
                ("compliance", compliance_patch),
                ("quality", {"quality": data.get("quality", "")}),
            ]
        for index, (stage, patch) in enumerate(steps):
            if index < start_idx:
                continue
            current_stage = stage
            task_manager.update_task(task_id, stage=stage, progress=index + 1, **{PREVIEW_KEY: None})
            execution.start(stage)
            first_content = patch.get(stage, "")
            if stage == "compliance":
                # M28：v2 初次核验时 compliance 版本记录带质检结论小节；v1 checks=None 输出逐字符不变
                review_checks = compliance_patch.get("compliance_review", {}).get("checks") \
                    if isinstance(compliance_patch.get("compliance_review"), dict) else None
                if review_checks is not None:
                    review_checks = {
                        sec: {**check, "version": task_manager.get_current_version(task_id, sec)}
                        for sec, check in review_checks.items()
                    }
                    patch["compliance_review"] = {"state": "current", "checks": review_checks}
                first_content = compliance_markdown(first_content, checks=review_checks or None)
            if DEMO_STEP_SECONDS and first_content:
                for part in (first_content[:len(first_content) // 2], first_content):
                    task_manager.append_result(task_id, **{PREVIEW_KEY: {
                        "run_id": run_id, "section": stage, "text": part,
                    }})
                    time.sleep(DEMO_STEP_SECONDS / 2)
            execution.assert_active()
            task_manager.append_result(task_id, **patch)
            _save_stage_version(task_id, stage, first_content, version == 2)
            if stage == "compliance":
                # M27：v2 初次核验时快照透传三检查（与真实路径一致，R1 三个检查对应快照 section_versions）
                write_compliance_snapshot(task_id, rules_version=ruleset["version"], checks=review_checks)
            execution.finish("completed")
        if task.get("opportunity_score") is None:
            scored = demo_opportunity_score(data.get("insight", ""))
            task_manager.update_task(
                task_id,
                opportunity_score=scored["score"],
                opportunity_reason=scored["reason"],
                opportunity_recommendation=scored.get("recommendation") or "",
            )
        completed = {PREVIEW_KEY: None}
        if version == 2 and start_idx:
            # 仅清除本次已重跑成功的段；沿用的上游段仍保留各自待复核标记。
            completed["needs_review"] = [s for s in task.get("needs_review") or [] if s not in stages[start_idx:]]
        task_manager.update_task(task_id, status="done", stage="", progress=len(steps), **completed)
    except ExecutionLeaseLost:
        return
    except Exception as e:
        # 演示数据缺失/损坏：明确记为失败并保留中文原因与失败段，不抛 500
        execution.finish("failed", "DEMO_ERROR")
        task_manager.update_task(
            task_id, status="failed", error=f"演示数据不可用：{e}", failed_stage=current_stage
        )


def _run_audit(task_id, info, bodies, cfg, execution, preview, ruleset, word_result, phase):
    repo = get_repository()
    versions = {section: repo.get_current_version(task_id, section) for section in SOURCES}
    if any(repo.get_section_content_by_version(task_id, section, current) != bodies[section]
           for section, current in versions.items()):
        raise ValueError("正文版本与待核验内容不一致")
    with preview.capture():
        rows, raw, checks = compliance_check(
            info, bodies["listing"], cfg=cfg, word_result=word_result,
            review_context={name: bodies[name] for name in ("product", "insight")},
        )
    execution.assert_active()
    if any(repo.get_current_version(task_id, section) != current for section, current in versions.items()):
        raise ValueError("核验时正文版本发生变化")
    checks = {section: {**check, "version": versions[section]} for section, check in checks.items()}
    # Write the decision first. Publishing still requires the matching compliance snapshot and current state.
    history, audit = build_agent_audit(repo, task_id, info, checks, rows, bodies, versions, raw, ruleset["version"], phase)
    task_manager.append_result(task_id, compliance=rows, compliance_raw=raw, agent_audits=history)
    _save_stage_version(task_id, "compliance", compliance_markdown(rows, checks=checks), True)
    write_compliance_snapshot(task_id, rules_version=ruleset["version"],
                              checks=audited_snapshot_checks(checks, audit["audit_id"]))
    task_manager.update_task(task_id, compliance_review={"state": "current", "checks": checks},
                             needs_review=[], _audit_resume_stage="")
    task_manager.append_result(task_id, review_sources={
        "rules_version": ruleset["version"], "versions": versions, "audit_id": audit["audit_id"],
        "items": registry_evidence(ruleset.get("rules", []), info, word_result),
    })
    execution.finish("completed")
    return audit


def run_standalone_audit(task_id: str, info: dict, cfg=None, *, phase: str = "re-audit") -> dict:
    """Function Calling `compliance_review`：复用与 _run_audit 相同的核验 + 快照写入路径。

    不伪造 execution / lease / preview；只用当前已保存的正文版本做独立审查。
    审查期间正文版本被改动（并发）→ 抛 ValueError，不把旧版本结果标成 current。
    """
    repo = get_repository()
    versions = {section: repo.get_current_version(task_id, section) for section in SOURCES}
    bodies = {}
    for section in SOURCES:
        content = repo.get_section_content_by_version(task_id, section, versions[section])
        if not str(content or "").strip():
            raise ValueError(f"缺少正文：{section} v{versions[section]}，请先生成对应段落")
        bodies[section] = content
    ruleset = active_ruleset()
    word_result = tools.check_text(bodies["listing"], info.get("platform", ""), ruleset)
    # P0-2：把真实检索证据（项目资料/文档摘录/已核验规则）注入 Agent 4 的审查上下文（owner-scoped）。
    citations = []
    try:
        from . import project_evidence
        owner = (repo.get_task(task_id) or {}).get("owner_id") or ""
        query = " ".join(str(info.get(k) or "") for k in ("product", "params", "selling_points"))[:200]
        if owner and query.strip():
            citations = list(project_evidence.retrieve(repo, owner, task_id, repo.get_task(task_id), query) or [])[:6]
    except Exception:
        citations = []
    review_context = {name: bodies[name] for name in ("product", "insight")}
    review_context["evidence"] = citations
    with llm_scope(task_id, "compliance_review"):
        rows, raw, checks = compliance_check(
            info, bodies["listing"], cfg=cfg, word_result=word_result, review_context=review_context,
        )
    if any(repo.get_current_version(task_id, section) != current for section, current in versions.items()):
        raise ValueError("核验时正文版本发生变化")
    checks = {section: {**check, "version": versions[section]} for section, check in checks.items()}
    history, audit = build_agent_audit(repo, task_id, info, checks, rows, bodies, versions, raw,
                                       ruleset["version"], phase)
    task_manager.append_result(task_id, compliance=rows, compliance_raw=raw, agent_audits=history)
    _save_stage_version(task_id, "compliance", compliance_markdown(rows, checks=checks), True)
    write_compliance_snapshot(task_id, rules_version=ruleset["version"],
                              checks=audited_snapshot_checks(checks, audit["audit_id"]))
    task_manager.update_task(task_id, compliance_review={"state": "current", "checks": checks},
                             needs_review=[], _audit_resume_stage="")
    task_manager.append_result(task_id, review_sources={
        "rules_version": ruleset["version"], "versions": versions, "audit_id": audit["audit_id"],
        "items": registry_evidence(ruleset.get("rules", []), info, word_result),
        "citations": citations, "evidence_status": "ok" if citations else "no_evidence",
    })
    return audit


def run_standalone_auto_repair(task_id: str, info: dict, cfg=None, audit: dict | None = None, *,
                               time_budget: float = 120.0) -> dict:
    """Function Calling 路径的有界自动纠错：复用 repair_agent_output + 版本保存 + run_standalone_audit 复审。

    不伪造 execution / lease / preview。默认最多 repair_budget() 轮（≤2，环境变量可调）；
    受总耗时预算限制；无进展（unchanged）立即停止；失败记录 failed 不抛（已保存的新版本仍有效）。
    """
    repo = get_repository()
    task = repo.get_task(task_id) or {}
    result = task.get("result") or {}
    if audit is None:
        audits = result.get("agent_audits") or []
        audit = audits[-1] if audits else None
    summary = {"attempts": 0, "events": [], "stopped": None}
    if not audit:
        summary["stopped"] = "NO_AUDIT"
        return summary
    repairs = list(result.get("agent_repairs") or [])
    started = time.time()
    for attempt in range(len(repairs) + 1, repair_budget() + 1):
        actionable = [item for item in audit["findings"] if item.get("auto_fixable")]
        if not actionable or audit["overall_status"] in ("PASS", "WARNING"):
            summary["stopped"] = "NOTHING_TO_FIX"
            break
        if time.time() - started > time_budget:
            summary["stopped"] = "TIME_BUDGET"
            break
        versions = dict(audit["source_versions"])
        bodies = {sec: repo.get_section_content_by_version(task_id, sec, versions[sec]) for sec in SOURCES}
        first = min(SOURCES.index(item["source"]) for item in actionable)
        affected = SOURCES[first:]
        repair = {"attempt": attempt, "audit_id": audit["audit_id"], "state": "running",
                  "finding_ids": [item["finding_id"] for item in actionable], "sections": list(affected),
                  "input_versions": versions, "started_at": time.time(), "changes": [],
                  "origin": "function_calling"}
        repairs.append(repair)
        repo.append_result(task_id, agent_repairs=repairs)
        changed = []
        previous_review = repo.get_task(task_id).get("compliance_review") or {}
        try:
            for section in affected:
                targets = [item for item in actionable if item["source"] == section]
                if not targets and not changed:
                    continue
                context = {name: bodies[name] for name in SOURCES[:SOURCES.index(section)]}
                content = _valid_text(
                    repair_agent_output(section, info, bodies[section], targets, context, cfg=cfg), True)
                if content.strip() != bodies[section].strip():
                    repo.update_task(task_id, compliance_review={"state": "stale",
                                                                 "checks": previous_review.get("checks") or {}})
                    changed.append(section)
                    _save_stage_version(task_id, section, content, True, f"审查定向修订 · 第 {attempt} 轮")
                    repair["changes"].append(repair_excerpt(
                        section, bodies[section], content, versions[section],
                        repo.get_current_version(task_id, section)))
                    repo.append_result(task_id, agent_repairs=repairs, **{section: content})
                    bodies[section] = content
            if changed:
                audit = run_standalone_audit(task_id, info, cfg, phase="re-audit")
                repair.update(state="reviewed", followup_audit_id=audit["audit_id"],
                              output_versions=audit["source_versions"])
            else:
                repair["state"] = "unchanged"
                summary["events"].append({"attempt": attempt, "state": "unchanged", "changed": []})
                summary["attempts"] = attempt
                break
        except Exception:
            repair.update(state="failed", error_code="REPAIR_FAILED")
            summary["events"].append({"attempt": attempt, "state": "failed"})
            summary["attempts"] = attempt
            break
        finally:
            repair["finished_at"] = time.time()
            repo.append_result(task_id, agent_repairs=repairs)
        summary["attempts"] = attempt
        summary["events"].append({"attempt": attempt, "state": repair["state"], "changed": changed,
                                  "sections": list(affected), "followup_audit_id": repair.get("followup_audit_id")})
    if summary["stopped"] is None:
        summary["stopped"] = "REPAIR_LIMIT"
    return summary


def _repair_after_audit(task_id, info, bodies, cfg, execution, ruleset, audit):
    repo = get_repository()
    repairs = list((repo.get_task(task_id)["result"] or {}).get("agent_repairs") or [])
    for attempt in range(len(repairs) + 1, repair_budget() + 1):
        actionable = [item for item in audit["findings"] if item["auto_fixable"]]
        if not actionable or audit["overall_status"] in ("PASS", "WARNING"):
            break
        first = min(SOURCES.index(item["source"]) for item in actionable)
        affected = SOURCES[first:]
        repair = {"attempt": attempt, "audit_id": audit["audit_id"], "state": "running",
                  "finding_ids": [item["finding_id"] for item in actionable], "sections": list(affected),
                  "input_versions": audit["source_versions"], "started_at": time.time(), "changes": []}
        repairs.append(repair)
        repo.append_result(task_id, agent_repairs=repairs)
        changed = []
        previous_review = repo.get_task(task_id)["compliance_review"]
        try:
            for section in affected:
                targets = [item for item in actionable if item["source"] == section]
                if not targets and not changed:
                    continue
                repo.update_task(task_id, stage=section, progress=SOURCES.index(section) + 1,
                                 _audit_resume_stage=section, **{PREVIEW_KEY: None})
                execution.start(section, "repair" if targets else "revalidate", attempt)
                context = {name: bodies[name] for name in SOURCES[:SOURCES.index(section)]}
                with ReportPreview(task_manager, task_id, execution.run_id, section).capture():
                    content = _valid_text(repair_agent_output(section, info, bodies[section], targets, context, cfg=cfg), True)
                execution.assert_active()
                if content.strip() != bodies[section].strip():
                    repo.update_task(task_id, compliance_review={"state": "stale", "checks": previous_review["checks"]})
                    changed.append(section)
                    _save_stage_version(task_id, section, content, True, f"审查定向修订 · 第 {attempt} 轮")
                    repair["changes"].append(repair_excerpt(
                        section, bodies[section], content, audit["source_versions"][section],
                        repo.get_current_version(task_id, section),
                    ))
                    repo.append_result(task_id, agent_repairs=repairs, **{section: content})
                    bodies[section] = content
                execution.finish("completed")
            if changed:
                repo.update_task(task_id, stage="compliance", progress=4, _audit_resume_stage="compliance",
                                 **{PREVIEW_KEY: None})
                execution.start("compliance", "re-audit", attempt)
                preview = ReportPreview(task_manager, task_id, execution.run_id, "compliance")
                word_result = tools.check_text(bodies["listing"], info.get("platform", ""), ruleset)
                repo.append_result(task_id, tool_trace={"word_check": word_result})
                audit = _run_audit(task_id, info, bodies, cfg, execution, preview, ruleset, word_result, "re-audit")
                repair.update(state="reviewed", followup_audit_id=audit["audit_id"],
                              output_versions=audit["source_versions"])
            else:
                repair["state"] = "unchanged"
                # Identical input and audit cannot justify another billed attempt.
                break
        except ExecutionLeaseLost:
            raise
        except Exception:
            repair.update(state="failed", error_code="REPAIR_FAILED")
            execution.finish("failed", "REPAIR_FAILED")
            if changed:
                raise
            # The original audit remains authoritative if no repaired body was committed.
            break
        finally:
            execution.assert_active()
            repair["finished_at"] = time.time()
            repo.append_result(task_id, agent_repairs=repairs)
    return bodies


def run_pipeline(task_id: str, info: dict, cfg=None, from_stage: str | None = None, *, auto_repair: bool = True) -> None:
    """后台流水线：从 from_stage 起执行，前置段只读复用；任一段失败即停并记失败段。"""
    task = task_manager.get_task(task_id) or {}
    version = int(task.get("workflow_version", 1))
    stages = stages_for(version)
    start = from_stage if from_stage in stages else stages[0]
    start_idx = stages.index(start)
    try:
        check_prerequisites(task, start, workflow_version=version)
    except MissingPrerequisiteError as exc:
        task_manager.update_task(task_id, status="failed", error=str(exc), failed_stage=start)
        return

    result = task.get("result") or {}
    # v2：product 正文初始取自已有结果（断点重试时复用），本 run 内执行 product 段后更新
    product = result.get("product") or ""
    insight = result.get("insight")
    listing = result.get("listing")
    rows = result.get("compliance")
    word_result = None
    ruleset = None
    current_stage = start
    run_id = worker_id(task_id) or uuid4().hex
    execution = _Execution(task_id, task, run_id, demo=False)
    execution.begin()
    try:
        task_manager.append_result(task_id, demo=False, demo_notice="")
        for index, stage in enumerate(stages):
            if index < start_idx:
                continue
            current_stage = stage
            task_manager.update_task(task_id, stage=stage, progress=index + 1, **{PREVIEW_KEY: None})
            execution.start(stage)
            preview = ReportPreview(task_manager, task_id, run_id, stage)

            if stage == "product":
                # 产品分析（v2 首段；llm 上下文仅包住模型调用，finally 必清）
                with preview.capture():
                    product = _valid_text(product_analysis(info, cfg=cfg), version == 2)
                execution.assert_active()
                task_manager.append_result(task_id, product=product)
                _save_stage_version(task_id, stage, product, version == 2)

            elif stage == "insight":
                # 市场洞察（llm 上下文仅包住模型调用，finally 必清）；v2 附带 product 段正文，v1 不传
                with preview.capture():
                    if version == 2:
                        insight = _valid_text(market_insight(info, cfg=cfg, product=product), True)
                    else:
                        insight = market_insight(info, cfg=cfg)
                execution.assert_active()
                task_manager.append_result(task_id, insight=insight)
                _save_stage_version(task_id, stage, insight, version == 2)

            elif stage == "listing":
                # 上架文案（中文）
                with preview.capture():
                    listing = _valid_text(localize_listing(info, insight, cfg=cfg), version == 2)
                execution.assert_active()
                # 本次体检的规则集在此固定，合规段复用同一版本
                ruleset = active_ruleset()
                word_result = tools.check_text(listing, info.get("platform", ""), ruleset)
                task_manager.append_result(task_id, listing=listing, tool_trace={
                    "word_check": word_result, "vision": False, "image": False, "export": False,
                })
                _save_stage_version(task_id, stage, listing, version == 2)

            elif stage == "compliance":
                # 合规体检（rows 结构化 + raw 原文留证）；复用 listing 时现算 word_result
                if ruleset is None:
                    ruleset = active_ruleset()
                if word_result is None:
                    word_result = tools.check_text(listing, info.get("platform", ""), ruleset)
                if version == 2:
                    bodies = {"product": product, "insight": insight, "listing": listing}
                    audit = _run_audit(task_id, info, bodies, cfg, execution, preview, ruleset, word_result, "initial")
                    if auto_repair:
                        bodies = _repair_after_audit(task_id, info, bodies, cfg, execution, ruleset, audit)
                        insight = bodies["insight"]
                else:
                    with preview.capture():
                        rows, raw = compliance_check(info, listing, cfg=cfg, word_result=word_result)
                    task_manager.append_result(task_id, compliance=rows, compliance_raw=raw)
                    _save_stage_version(task_id, stage, compliance_markdown(rows), False)
                    write_compliance_snapshot(task_id, rules_version=ruleset["version"])

            elif stage == "quality":
                # 交叉质检（rows 复用合规段结果）
                with preview.capture():
                    quality = quality_check(info, insight, listing, rows, cfg=cfg)
                task_manager.append_result(task_id, quality=quality)
                task_manager.set_section_time(task_id, "quality")
                task_manager.set_current_version(task_id, "quality", 1)
                task_manager.add_revision(task_id, "quality", quality, "首次直出", version=1)
            execution.finish("completed")

        if task.get("opportunity_score") is None:
            try:
                # 评分是独立的辅助请求，不计作第五个正文阶段，也不能漏出本任务的用量。
                with llm_scope(task_id, "opportunity_score"):
                    scored = opportunity_score(insight, info, cfg=cfg)
            except Exception:
                scored = None
            execution.assert_active()
            if scored and isinstance(scored.get("score"), int):
                task_manager.update_task(
                    task_id,
                    opportunity_score=scored["score"],
                    opportunity_reason=scored.get("reason", ""),
                    opportunity_recommendation=scored.get("recommendation") or "",
                )
            else:
                task_manager.update_task(
                    task_id,
                    opportunity_score=None,
                    opportunity_reason="",
                    opportunity_recommendation="",
                )
        execution.assert_active()
        task_manager.update_task(task_id, status="done", stage="", progress=len(stages),
                                 _audit_resume_stage="", **{PREVIEW_KEY: None})
    except ExecutionLeaseLost:
        return
    except Exception as e:
        try:
            execution.assert_active()
        except ExecutionLeaseLost:
            return
        from openai import APITimeoutError

        timeout = isinstance(e, (TimeoutError, APITimeoutError))
        current_stage = ((task_manager.get_task(task_id) or {}).get("result") or {}).get("_audit_resume_stage") or current_stage
        execution.finish("failed", "TIMEOUT" if timeout else "STAGE_FAILED")
        task_manager.update_task(task_id, status="failed",
                                 error="模型响应超时，请从失败阶段重试。" if timeout else
                                 "该阶段生成失败，请重试或检查模型配置。",
                                 failed_stage=current_stage, **{PREVIEW_KEY: None})
