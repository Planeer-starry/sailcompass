"""API v1 路由汇总：各子路由路径字面以 /api/ 开头，这里不再加前缀。"""
from fastapi import APIRouter

from . import (
    account_models,
    admin_v1,
    agent_plan_steps_v1,
    agent_trace_v1,
    agent_v1,
    ask,
    ask_v1,
    auth,
    brand_operations_v1,
    catalog,
    certificates_v1,
    chat,
    chat_v1,
    compat,
    competitors,
    compliance_extras_v1,
    compliance_report_v1,
    compliance_rules_v1,
    compliance_v1,
    compliance_watch_v1,
    compliance_workflow_v1,
    dashboard,
    exports,
    file_intake,
    function_calling_v1,
    health,
    images,
    images_v1,
    intent,
    intent_v1,
    listing_claims_v1,
    manual_processing_v1,
    market_research_v1,
    photo_intake_v1,
    plan_models,
    planner_v1,
    product_selection_v1,
    project_memory_v1,
    projects_v1,
    revisions,
    sales_forecast_v1,
    sections_v1,
    settings,
    settings_v1,
    skill_imports,
    skill_lifecycle,
    skills,
    stream,
    suggestions,
    tasks,
    tasks_v1,
    translate,
    translate_v1,
    warehouse_planning_v1,
    warehouse_v1,
)

router = APIRouter()

router.include_router(health.router)
router.include_router(catalog.router)
router.include_router(auth.router)
router.include_router(compat.router)
router.include_router(tasks.router)
router.include_router(planner_v1.router)
router.include_router(agent_v1.router)
router.include_router(agent_trace_v1.router)
router.include_router(agent_plan_steps_v1.router)
router.include_router(function_calling_v1.router)
router.include_router(stream.router)
router.include_router(chat.router)
router.include_router(ask.router)
router.include_router(translate.router)
router.include_router(intent.router)
router.include_router(revisions.router)
router.include_router(images.router)
router.include_router(exports.router)
router.include_router(settings.router)
# M3a：旧 service 的 /api/v1 新形状（tasks / intent / images）
router.include_router(tasks_v1.router)
router.include_router(listing_claims_v1.router)
router.include_router(intent_v1.router)
router.include_router(images_v1.router)
# M4a：改写 / 版本 / 质检重算 / 追问 / 合规重算
router.include_router(sections_v1.router)
router.include_router(suggestions.router)
router.include_router(chat_v1.router)
router.include_router(compliance_v1.router)
router.include_router(manual_processing_v1.router)
# M5a：翻译 / 设置（images generate+list 已并入 images_v1）
router.include_router(translate_v1.router)
router.include_router(settings_v1.router)
# M8a：竞品导入/对比、问答 v1
router.include_router(competitors.router)
router.include_router(ask_v1.router)
# M10：合规规则库读取 / 新建 / 修改
router.include_router(compliance_rules_v1.router)
# M11：拍照录入（文档 OCR / 商品资料表识别）
router.include_router(photo_intake_v1.router)
router.include_router(file_intake.router)
# M15：个人 API 配置 + 首页运营面板与全局搜索
router.include_router(account_models.router)
router.include_router(dashboard.router)
# M15 第2轮：品牌运营 Agent + 证书核验
router.include_router(brand_operations_v1.router)
router.include_router(certificates_v1.router)
# M15 第3轮：销量预测（演示版）
router.include_router(sales_forecast_v1.router)
router.include_router(product_selection_v1.router)
router.include_router(projects_v1.router)
router.include_router(project_memory_v1.router)
router.include_router(market_research_v1.router)
router.include_router(warehouse_v1.router)
# M36：仓库补货规划（在途 / 库存池 / 促销活动 / 多 SKU 优先级 / 演示入口）
router.include_router(warehouse_planning_v1.router)
# M17：公开只读 Skill 展示接口
router.include_router(skills.router)
# M18：专业版 Skill 导入 + 专业版 AI 模型选择
router.include_router(skill_imports.router)
router.include_router(plan_models.router)
# M23：管理端全局用量统计（仅管理员）
router.include_router(admin_v1.router)
# M24c：合规变化检查（仅管理员）+ Skill 生命周期（管理员/导入所有者）
router.include_router(compliance_watch_v1.router)
router.include_router(compliance_extras_v1.router)
router.include_router(compliance_workflow_v1.router)
router.include_router(compliance_report_v1.router)
router.include_router(skill_lifecycle.router)

__all__ = ["router"]
