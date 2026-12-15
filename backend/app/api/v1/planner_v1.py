"""Owner-only plan preview and execution. Intent text is never a tool argument."""
import logging
import secrets
import time
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ...agents import llm_config
from ...domain.project_evidence import retrieve
from ...domain.agent_audit import fingerprint
from ...domain.planner import REPORT, compile_tools, validated_steps
from ...storage.repository import get_repository
from ._access import require_task
from ._deps import force_demo
from .errors import ApiError
from .projects_v1 import _owner, _save, _scope
from .schemas import TaskCreateRequest
from .tasks_v1 import schedule_report, task_execution_v1

router = APIRouter(prefix="/api/v1/planner", tags=["planner"])
SPACE = "assistant-plan/v1"


class Preview(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    project_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")
    intent: str = Field(min_length=1, max_length=200)


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation: str = Field(pattern=r"^[a-f0-9]{64}$")


def context(request, response, project):
    response.headers["Cache-Control"] = "private, no-store"
    owner = _owner(request)
    task = require_task(request, project)
    if task["owner_id"] != owner:
        raise ApiError("NOT_FOUND", "项目不存在", 404)
    return owner, task


def compile_plan(body, task, request):
    try:
        names = compile_tools(body.intent)
        steps = validated_steps(names)
    except ValueError as exc:
        raise ApiError("UNSUPPORTED_PLAN", str(exc), 422) from exc
    report = names == REPORT
    info = task["info"]
    cfg = llm_config.resolve_llm_config(request) if report else {}
    demo = (force_demo(request) or not llm_config.text_ready(cfg)) if report else task["result"].get("demo")
    missing = []
    if report:
        for key, label in (("product", "商品名称"), ("market", "目标市场"), ("platform", "平台")):
            if not info.get(key, "").strip():
                missing.append(label)
        if any(m in body.intent and m != info.get("market") for m in ("美国", "英国", "德国", "日本", "加拿大", "法国")):
            missing.append("目标市场与项目不一致，请先核对项目")
        if task["status"] == "running":
            missing.append("等待当前分析结束")
    summary = " · ".join(info.get(k) or "未填写" for k in ("product", "market", "platform"))
    version = fingerprint([info, task.get("current_versions"), task["status"], steps, demo,
                           cfg.get("text_model"), cfg.get("base_url")])
    return {**body.model_dump(), "steps": steps, "plan_version": 1,
            "mode": "report" if report else "inspect", "missing": missing,
            "approval_required": report, "audit_required": report, "estimated_cost": None,
            "status": "missing" if missing else "ready", "task_id": None, "demo": demo,
            "results": [{"tool": "project.read", "text": summary}], "binding": version}, cfg


def display(plan, request, response, *, preview_only=False):
    out = {k: v for k, v in plan.items() if k != "binding"}
    if not preview_only:
        out["confirmation"] = ""
    if plan["mode"] == "inspect" and plan["status"] == "done":
        owner, current = context(request, response, plan["project_id"])
        out["results"] = [{"tool": "project.read", "text": " · ".join(
            current["info"].get(k) or "未填写" for k in ("product", "market", "platform"))}]
        out["demo"] = current["result"].get("demo")
        inspect(out, current, owner, request, response)
    if plan["task_id"]:
        task = require_task(request, plan["task_id"])
        out.update(status=task["status"], progress=task["progress"], demo=task["result"].get("demo"))
        if task["status"] == "failed":
            out["error"] = "生成中断，请在报告页核对失败阶段后重试。"
        if task["status"] == "done":
            out["results"] = [*plan["results"], risk_result(plan["task_id"], request, response)]
    return out


def risk_result(project, request, response):
    review = task_execution_v1(project, request, response)["review"]
    text = "尚无当前版本的审查结论"
    if review:
        text = f"审查状态 {review['overall_status']} · 待处理 {review['pending_count']} 项。导出时仍需服务端校验。"
    return {"tool": "risk.read", "text": text}


@router.post("")
def preview(body: Preview, request: Request, response: Response):
    owner, task = context(request, response, body.project_id)
    plan, _ = compile_plan(body, task, request)
    plan.update(plan_id=str(uuid4()), confirmation=secrets.token_hex(32), created=time.time())
    get_repository().selection.put(owner, SPACE, plan["plan_id"], plan)
    return display(plan, request, response, preview_only=True)


def load(plan_id, request, response):
    owner = _owner(request)
    plan = get_repository().selection.get(owner, SPACE, plan_id)
    if not plan:
        raise ApiError("NOT_FOUND", "计划不存在", 404)
    _, task = context(request, response, plan["project_id"])
    if plan["mode"] == "report" and not plan["task_id"]:
        key = fingerprint(["planner-report", owner, plan_id])[:32]
        recovered = get_repository().get_task(key)
        if recovered and recovered["owner_id"] == owner and recovered["result"].get("_plan_id") == plan_id:
            plan.update(task_id=key, status=recovered["status"])
    return owner, task, plan


@router.get("/{plan_id}")
def status(plan_id: str, request: Request, response: Response):
    return display(load(plan_id, request, response)[2], request, response)


def inspect(plan, task, owner, request, response):
    repo = get_repository()
    project = plan["project_id"]
    result = task["result"]
    for step in plan["steps"][1:]:
        name = step["tool"]
        if name == "evidence.read":
            citations = retrieve(repo, owner, project, task, plan["intent"])
            plan["results"].append({"tool": name, "citations": citations, "text":
                "用户资料未独立核实，规则仅供参考，请核对适用范围和时效。" if citations
                else "证据不足，请在商品资料中补充原始文件或核对检索词。"})
            continue
        if name == "risk.read":
            plan["results"].append(risk_result(project, request, response))
            continue
        if name == "gallery.read":
            rows = repo.selection.list(owner, _scope(project))
            count = sum(1 for r in rows if r["kind"] == "image"
                        and (image := repo.get_image(r["data"]["id"])) and image["owner_id"] == owner)
            text = f"项目已关联 {count} 张可用图片"
        elif name == "brand.read":
            row = repo.selection.get(owner, _scope(project), "brand/current")
            saved = row["data"]["plan"] if row else {}
            text = ("演示方案：" if saved.get("demo") else "已保存方案：") + saved.get("plan_markdown", "未保存")
        else:
            section = {"market.read": "insight", "listing.read": "listing"}[name]
            text = "报告摘录（非原始证据）：" + (result.get(section) or "暂无内容")
        plan["results"].append({"tool": name, "text": text[:800]})
    plan["status"] = "done"


@router.post("/{plan_id}/execute")
def execute(plan_id: str, body: Approval, request: Request, response: Response, background: BackgroundTasks):
    owner, task, plan = load(plan_id, request, response)
    if not secrets.compare_digest(body.confirmation, plan["confirmation"]):
        raise ApiError("INVALID_APPROVAL", "确认凭据不匹配", 403)
    if plan["task_id"] or plan["status"] == "done":
        return display(plan, request, response)
    proposal = Preview(project_id=plan["project_id"], intent=plan["intent"])
    expected, cfg = compile_plan(proposal, task, request)
    if time.time() - plan["created"] > 900 or any(plan.get(k) != v for k, v in expected.items()):
        raise ApiError("STALE_PLAN", "计划已过期或项目已变更，请重新预览", 409)
    if plan["missing"]:
        raise ApiError("MISSING_INPUT", "请补齐项目资料后重新预览", 409)
    repo = get_repository()
    if plan["mode"] == "report":
        created = schedule_report(TaskCreateRequest(**task["info"]), request, background,
                                  force_demo(request), cfg, plan_id=plan_id)
        plan.update(task_id=created["task"]["id"], status="running")
        try:
            _save(repo, owner, plan["project_id"], "report", "小罗盘生成任务", {"id": plan["task_id"]}, plan["task_id"])
            repo.selection.put(owner, SPACE, plan_id, plan)
        except Exception:
            logging.getLogger(__name__).warning("Report admitted; archive link incomplete plan=%s", plan_id)
            plan["error"] = "任务已创建，项目关联未确认，请从报告列表查看。"
        # Do not risk losing a scheduled BackgroundTask to an extra read.
        return {**{k: v for k, v in plan.items() if k != "binding"}, "confirmation": ""}
    plan["status"] = "done"
    result = display(plan, request, response)
    repo.selection.put(owner, SPACE, plan_id, plan)
    return result
