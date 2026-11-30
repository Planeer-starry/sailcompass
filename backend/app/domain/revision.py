"""协商改写业务：只改当前段，版本号与质检联动规则与重构前保持一致。"""
from ..agents import quality_check, revise_section
from ..storage import memory as task_manager


def revise(task_id: str, section: str, instruction: str, demo: bool, cfg=None) -> dict:
    """协商改写：失败返回 {"status": ..., "ok": False, "error": ...}，成功直接返回响应体。

    insight/listing 改写后只重跑第 4 段质检，不重跑前两段；演示模式不调模型。
    """
    if section not in ("insight", "listing", "quality"):
        if section == "compliance":
            return {"status": 400, "ok": False, "error": "合规表是结构化结果，不支持整段改写；可修改上架文案后重新生成"}
        return {"status": 400, "ok": False, "error": "未知段落：" + section}
    if not instruction.strip():
        return {"status": 400, "ok": False, "error": "请先写一句要怎么改"}
    task = task_manager.get_task(task_id)
    if task is None:
        return {"status": 404, "ok": False, "error": "任务不存在"}
    result = task.get("result", {})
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
        quality = result.get("quality", "") if section != "quality" else ""
        quality_history_full = False
        if demo:
            new_content = current + "\n\n> \U0001F527 演示改写（未调用模型）：已收到你的要求「" + instruction.strip() + "」。配置文本模型后会真实重写；这里保留原文便于对比。"
            quality = new_content if section == "quality" else result.get("quality", "")
        else:
            new_content = revise_section(section, current, instruction.strip(), task.get("info", {}), cfg=cfg)
            quality = new_content if section == "quality" else result.get("quality", "")
            if section in ("insight", "listing"):
                insight = new_content if section == "insight" else result.get("insight", "")
                listing = new_content if section == "listing" else result.get("listing", "")
                quality = quality_check(task.get("info", {}), insight, listing, result.get("compliance", []), cfg=cfg)
                old_quality = result.get("quality", "")
                if old_quality:
                    quality_version = task_manager.get_current_version(task_id, "quality")
                    if not any(item.get("version") == quality_version for item in task_manager.get_revisions(task_id, "quality")):
                        task_manager.add_revision(
                            task_id, "quality", old_quality, "当前版本补存",
                            time_value=task_manager.get_section_time(task_id, "quality") or task.get("created"),
                            version=quality_version,
                        )
                    quality_new_version = quality_version + 1
                    if len(task_manager.get_revisions(task_id, "quality")) < task_manager.MAX_REVISIONS:
                        task_manager.add_revision(
                            task_id, "quality", quality,
                            f"随「{section}」改写自动重算",
                            version=quality_new_version,
                        )
                    else:
                        quality_history_full = True
                    task_manager.set_current_version(task_id, "quality", quality_new_version)
        new_version = current_version + 1
        task_manager.add_revision(
            task_id, section, new_content, instruction.strip(),
            version=new_version,
        )
        task_manager.set_current_version(task_id, section, new_version)
        task_manager.append_result(task_id, **{section: new_content, "quality": quality})
        task_manager.set_section_time(task_id, section)
        if section in ("insight", "listing") and not demo:
            task_manager.set_section_time(task_id, "quality")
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