"""协商改写业务：只改当前段，版本号与质检联动规则与重构前保持一致。"""
from ..agents import quality_check, revise_section
from ..storage.llm_trace import llm_scope
from ..storage import memory as task_manager

# 演示模式质检占位结论：不调模型，只给结构占位（旧 /api 路由与 v1 共用）
DEMO_QUALITY = (
    "# 交叉质检（演示）\n\n"
    "> 🔧 演示模式：未调用模型，以下为结构占位结论；接入模型后会逐条核对前三段。\n\n"
    "## 一、一致性\n- 市场洞察与上架文案的核心卖点方向一致（演示占位）\n\n"
    "## 二、可执行性\n- 合规表中标「需人工核实」的项需要逐条补依据（演示占位）\n\n"
    "## 三、建议\n- 导出前先处理红色风险项，再核对标题与五点的参数是否一致（演示占位）\n"
)

SECTION_ORDER = ("product", "insight", "listing", "compliance", "quality")

# M27 前三段：内容被改写/回退/重算后 compliance_review 置 stale
STALE_SECTIONS = ("product", "insight", "listing")



def _is_generated(result: dict, section: str) -> bool:
    """判断某段是否已有内容：合规是结构化表，正文与原文任一存在即算已生成。"""
    if section == "compliance":
        return bool(result.get("compliance") or result.get("compliance_raw"))
    return bool(result.get(section))


def _stale_review(task: dict, section: str) -> dict | None:
    """v2 前三段内容变化时返回待写入的 stale review（checks 保留原值）。

    仅 current→stale；v1 / pending / 已 stale 时返回 None，幂等不写。
    """
    if task.get("workflow_version") != 2 or section not in STALE_SECTIONS:
        return None
    review = task.get("compliance_review")
    if not review or review.get("state") != "current":
        return None
    return {"state": "stale", "checks": review.get("checks") or {}}


def _mark_downstream(task_id: str, section: str, stale_review: dict | None = None) -> None:
    """改写成功后把下游已生成段并入 needs_review（去重，保留既有标记）。

    stale_review 非 None 时与 needs_review 在同一次 update_task 原子写入。
    """
    task = task_manager.get_task(task_id) or {}
    result = task.get("result") or {}
    existing = list(task.get("needs_review") or [])
    index = SECTION_ORDER.index(section)
    marked = [name for name in SECTION_ORDER[index + 1:] if _is_generated(result, name)]
    merged = existing + [name for name in marked if name not in existing]
    kwargs = {}
    if merged != existing:
        kwargs["needs_review"] = merged
    if stale_review is not None:
        kwargs["compliance_review"] = stale_review
    if kwargs:
        task_manager.update_task(task_id, **kwargs)


def _clear_needs_review(task_id: str, section: str) -> None:
    """重算成功后清除该段的待复核标记。"""
    task = task_manager.get_task(task_id) or {}
    existing = list(task.get("needs_review") or [])
    kept = [name for name in existing if name != section]
    if kept != existing:
        task_manager.update_task(task_id, needs_review=kept)


def _bump_quality(task_id: str, task: dict, old_quality: str, new_quality: str, reason: str) -> bool:
    """把重算后的质检写入质量版本历史；返回历史是否已满（满则不追加，仍推进当前版本）。"""
    if not old_quality:
        return False
    quality_version = task_manager.get_current_version(task_id, "quality")
    if not any(item.get("version") == quality_version for item in task_manager.get_revisions(task_id, "quality")):
        task_manager.add_revision(
            task_id, "quality", old_quality, "当前版本补存",
            time_value=task_manager.get_section_time(task_id, "quality") or task.get("created"),
            version=quality_version,
        )
    new_version = quality_version + 1
    history_full = False
    if len(task_manager.get_revisions(task_id, "quality")) < task_manager.MAX_REVISIONS:
        task_manager.add_revision(task_id, "quality", new_quality, reason, version=new_version)
    else:
        history_full = True
    task_manager.set_current_version(task_id, "quality", new_version)
    return history_full


def revise(
    task_id: str,
    section: str,
    instruction: str,
    demo: bool,
    cfg=None,
    content: str | None = None,
) -> dict:
    """协商改写：失败返回 {"status": ..., "ok": False, "error": ...}，成功直接返回响应体。

    `instruction` 优先走模型改写（演示模式回落占位）；仅传 `content` 时直接替换段内容。
    insight/listing 改写后只重跑第 4 段质检，不重跑前两段；演示模式不调模型。
    """
    if section not in ("product", "insight", "listing", "quality"):
        if section == "compliance":
            return {"status": 400, "ok": False, "error": "合规表是结构化结果，不支持整段改写；可修改上架文案后重新生成"}
        return {"status": 400, "ok": False, "error": "未知段落：" + section}
    instruction = (instruction or "").strip()
    has_content = content is not None and str(content).strip() != ""
    if not instruction and not has_content:
        return {"status": 400, "ok": False, "error": "请先写一句要怎么改"}
    task = task_manager.get_task(task_id)
    if task is None:
        return {"status": 404, "ok": False, "error": "任务不存在"}
    result = task.get("result", {})
    serial = task.get("workflow_version") == 2
    current = result.get(section, "")
    if not current:
        return {"status": 400, "ok": False, "error": "这一段还没有生成内容"}
    current_version = task_manager.get_current_version(task_id, section)
    section_time = task_manager.get_section_time(task_id, section) or task.get("created")
    # 当前版本被从历史删除时先补存：保证“所有版本都在历史里”
    if not any(item.get("version") == current_version for item in task_manager.get_revisions(task_id, section)):
        task_manager.add_revision(
            task_id, section, current, "当前版本补存",
            time_value=section_time, version=current_version,
        )
    if len(task_manager.get_revisions(task_id, section)) >= task_manager.MAX_REVISIONS:
        return {
            "status": 400,
            "ok": False,
            "error": f"这一段已达到 {task_manager.MAX_REVISIONS} 个版本，请先删除历史存档再改写",
        }
    try:
        old_quality = result.get("quality", "")
        quality = new_content = ""
        quality_history_full = False
        if instruction:
            if demo:
                new_content = current + "\n\n> \U0001F527 演示改写（未调用模型）：已收到你的要求「" + instruction + "」。配置文本模型后会真实重写；这里保留原文便于对比。"
            else:
                with llm_scope(task_id, section):
                    new_content = revise_section(section, current, instruction, task.get("info", {}), cfg=cfg)
            quality = new_content if section == "quality" else old_quality
            if not serial and section in ("insight", "listing") and not demo:
                insight = new_content if section == "insight" else result.get("insight", "")
                listing = new_content if section == "listing" else result.get("listing", "")
                with llm_scope(task_id, "quality"):
                    quality = quality_check(task.get("info", {}), insight, listing, result.get("compliance", []), cfg=cfg)
                quality_history_full = _bump_quality(
                    task_id, task, old_quality, quality, f"随「{section}」改写自动重算",
                )
        else:
            new_content = content
            # 直接替换不重算质检的段（如 product）保持原质检内容，避免被清空
            quality = old_quality
            if section == "quality":
                quality = new_content
            elif not serial and section in ("insight", "listing"):
                if demo:
                    quality = DEMO_QUALITY
                else:
                    insight = new_content if section == "insight" else result.get("insight", "")
                    listing = new_content if section == "listing" else result.get("listing", "")
                    with llm_scope(task_id, "quality"):
                        quality = quality_check(task.get("info", {}), insight, listing, result.get("compliance", []), cfg=cfg)
                quality_history_full = _bump_quality(
                    task_id, task, old_quality, quality, f"随「{section}」改写自动重算",
                )
        new_version = current_version + 1
        task_manager.add_revision(
            task_id, section, new_content, instruction or "直接替换内容",
            version=new_version,
        )
        task_manager.set_current_version(task_id, section, new_version)
        patch = {section: new_content}
        if not serial:
            patch["quality"] = quality
        task_manager.append_result(task_id, **patch)
        task_manager.set_section_time(task_id, section)
        if not serial and section in ("insight", "listing") and (not demo or not instruction):
            task_manager.set_section_time(task_id, "quality")
        _mark_downstream(task_id, section, _stale_review(task, section))
        return {
            "ok": True,
            "section": section,
            "content": new_content,
            "quality": quality,
            "previous": current_version,
            "revision": new_version,
            "quality_revision": task_manager.get_current_version(task_id, "quality"),
            "quality_history_full": quality_history_full,
        }
    except Exception as e:
        return {"status": 500, "ok": False, "error": f"改写失败：{e}"}


def recheck_quality_business(task_id: str, demo: bool, cfg=None) -> dict:
    """只重算第 4 段质检，不改前两段；成功后清除 quality 的 needs_review。"""
    task = task_manager.get_task(task_id)
    if task is None:
        return {"status": 404, "ok": False, "error": "任务不存在"}
    # M28：v2 没有 quality 段，重算质检一律 400 零写入（路由层映射 VALIDATION_ERROR）
    if int(task.get("workflow_version", 1)) == 2:
        return {"status": 400, "ok": False, "error": "v2 流程没有 quality 段"}
    result = task.get("result", {})
    if not result.get("insight") or not result.get("listing"):
        return {"status": 400, "ok": False, "error": "前两段还没有生成，无法重算质检"}
    current_quality = result.get("quality", "")
    current_version = task_manager.get_current_version(task_id, "quality")
    if current_quality and not any(item.get("version") == current_version for item in task_manager.get_revisions(task_id, "quality")):
        task_manager.add_revision(
            task_id, "quality", current_quality, "当前版本补存",
            time_value=task_manager.get_section_time(task_id, "quality") or task.get("created"),
            version=current_version,
        )
    if demo:
        quality = DEMO_QUALITY
    else:
        try:
            with llm_scope(task_id, "quality"):
                quality = quality_check(
                    task.get("info", {}), result.get("insight", ""), result.get("listing", ""),
                    result.get("compliance", []), cfg=cfg,
                )
        except Exception as e:
            return {"status": 500, "ok": False, "error": f"重算质检失败：{e}"}
    history_full = False
    if current_quality:
        current_version += 1
        if len(task_manager.get_revisions(task_id, "quality")) < task_manager.MAX_REVISIONS:
            task_manager.add_revision(task_id, "quality", quality, "重算质检", version=current_version)
        else:
            history_full = True
        task_manager.set_current_version(task_id, "quality", current_version)
    task_manager.append_result(task_id, quality=quality)
    task_manager.set_section_time(task_id, "quality")
    _clear_needs_review(task_id, "quality")
    return {"ok": True, "quality": quality, "revision": current_version, "demo": demo, "history_full": history_full}


def restore_business(task_id: str, section: str, version: int) -> dict:
    """回退到历史版本：先把当前版补存历史（未存且未满），再恢复目标内容。"""
    task = task_manager.get_task(task_id)
    if task is None:
        return {"status": 404, "ok": False, "error": "任务不存在"}
    history = task_manager.get_revisions(task_id, section)
    target = next((item for item in history if item.get("version") == version), None)
    if target is None:
        return {"status": 404, "ok": False, "error": "版本不存在"}
    current = (task.get("result") or {}).get(section, "")
    current_version = task_manager.get_current_version(task_id, section)
    if current and not any(item.get("version") == current_version for item in history) and len(history) < task_manager.MAX_REVISIONS:
        task_manager.add_revision(
            task_id, section, current, "当前版本补存",
            time_value=task_manager.get_section_time(task_id, section) or task.get("created"),
            version=current_version,
        )
    content = target.get("content", "")
    if task.get("workflow_version") == 2:
        task_manager.add_revision(task_id, section, content, f"回退至第 {version} 版", version=current_version + 1)
    task_manager.append_result(task_id, **{section: content})
    task_manager.set_current_version(task_id, section, current_version + 1)
    task_manager.set_section_time(task_id, section)
    stale = _stale_review(task, section)
    if stale is not None:
        task_manager.update_task(task_id, compliance_review=stale)
    return {"section": section, "content": content}


def delete_revisions_business(task_id: str, section: str, versions: list) -> dict:
    """删除指定历史版本（可多选）；当前版本不在历史里，不受影响。"""
    task = task_manager.get_task(task_id)
    if task is None:
        return {"status": 404, "ok": False, "error": "任务不存在"}
    if not versions:
        return {"status": 400, "ok": False, "error": "请先勾选要删除的历史版本"}
    protected = {change.get(key, {}).get(section)
                 for change in (task.get("result") or {}).get("agent_repairs", [])
                 for key in ("input_versions", "output_versions")}
    if any(version in protected for version in versions):
        return {"status": 409, "ok": False, "error": "定向修订引用的版本需要保留以便追溯"}
    removed = task_manager.delete_revisions(task_id, section, versions)
    return {"removed": removed, "history": task_manager.get_revisions(task_id, section)}
