# M36 仓库补货规划交付日志（2026-12-05）

分支：`feat/m36-warehouse-planning`（基于 `origin/feat/v6-baseline` = 9c4cb30，worktree `m36-wt` 隔离交付，未 commit 停等确认）。
契约：`docs/design/warehouse-planning-handoff.md`（126 行，任务书与 handoff 一致；handoff 在主工作区为未跟踪文件，已随交付复制入分支）。

## 一、交付范围（P0 三项 + P1 三项 + 演示入口）

| 项 | 实现 |
| --- | --- |
| P0-1 在途库存 | `warehouse_shipment_line` 表 + `GET/PUT /api/v1/warehouse/shipments`（业务标识 upsert、幂等重放、旧 revision 409）；逐日推演按 `available_on` 进入，已收不重复计入（批次量 = 发出 − 已收 − 取消） |
| P0-2 多仓聚合 | `warehouse_inventory_pool` 表 + `GET /api/v1/warehouse/inventory-pools`；同一 pool_id 代表同一份实物库存，行按渠道（market/platform）引用，汇总按池去重、单渠道按 `allocated_qty` 配额、未分配标记待核对；`transferable_within_days` 筛可发货（调拨时效） |
| P0-3 多 SKU 优先级 | `POST /api/v1/warehouse/planning/preview`；排序 = 已缺货/常规补货来不及优先 → 最晚下单日升序 → 缺口降序 → sku_id 兜底；action.kind = reorder / review_transfer / expedite / watch |
| P1-1 销售趋势 | 最近两个完整 7 日段（锚定样本最新日）比较，阈值 ±10% 后端配置（`TREND_FLAT_THRESHOLD=0.10`，响应 threshold 回显）；上一窗口均量 0 → `change_pct=null` + 零基数文字标记；零销量日（漏报/历史断货）与促销日相交窗口在 notes 说明 |
| P1-2 断货损失 | `loss = Σ缺口件数 × 单位净贡献`，十进制字符串 + ISO 币种；缺净贡献 `amount=null`（缺口保留）；仅有售价 → `potential_revenue`（潜在销售额口径，limitations 明确口径不同）；不同 SKU 币种分别展示 |
| P1-3 促销日历 | `warehouse_promotion_event` 表 + `GET/PUT /api/v1/warehouse/promotion-events`；活动日需求倍率进逐日推演（仅 promotion 情景、仅适用 SKU），promotion 情景响应带 `baseline_reference` 常规方案对照；显式 `promotion_event_ids` 服务端核对适用范围（不存在/市场不匹配 400，SKU 不适用跳过并说明） |
| 演示入口 | `GET /api/v1/warehouse/demo/planning?scenario=eta-early|eta-late|promotion`（公开、固定样例、`demo:true`、与真实接口同一 `_plan_response` 组装与 domain 计算） |

未做（按任务书红线）：ERP/SP-API 接入（P2 未授权）、不改现有仓库风险接口（warehouse_v1 零修改）、演示数据全部固定样例并标 `demo:true`。

## 二、数据与算法要点

- **逐日推演**（`domain/warehouse_planning.simulate_days`）：盘点日次日起算第 1 天；每天顺序 = 加当日可售到货 → 需求（活动日 ×倍率，件数向上取整）→ 消耗 → 日末可售最低 0；缺口未成交口径、不跨日积压。早于缺货日的到货能救（`available_on` 进推演）。
- **最晚下单日** = 首次缺货日 − lead_days（仓库记录 `lead_days`）；已过则 review_transfer（有在途/可调池）或 expedite（无替代供给）。建议补货量覆盖「补货周期 + 14 天」目标周期并扣除当前可售与全部待收。
- **需求来源**：真实接口按账号仓库记录匹配 `stock.sku + market + platform`（一对一原则，取盘点最新快照），日需求取销量预测 `daily_high`（保守基线）；无预测 → 无法推演 + limitations，排最后。
- **storage 双实现**：`MemoryWarehousePlanning` / `SqlWarehousePlanning` 过滤与排序共用模块级函数，口径一致；SQL 用 `session.merge` 按复合主键 upsert。

## 三、验证结果（全部真实执行）

1. **pytest 全绿**：`1233 passed / 0 failed`（281s）。基线实测 collected **1191**（任务书写 1193，口径偏差 −2，与 M29/M34 先例同类：任务书统计混算，已在本文如实纠正）；新增 **42 用例**（1191 + 42 = 1233）。
2. **真实验收脚本** `backend/acceptance/m36_planning_acceptance.py`：**43/43 PASS**——demo 三 scenario 全通；真实流程链（创建 SKU×2 + 销量预测 + 在途货件 available_on=12/14 → preview）：A 款缺货 12/12-13、缺口 10 件、损失 80 CAD、A/B 排序正确（A review_transfer / B reorder）；促销情景首缺提前至 12/10 且常规对照 12/12、倍率不泄漏 B 款；同步重放幂等（revision 不变）、内容变更递增、旧 revision 409；池两渠道去重总量=100；跨账号隔离。业务「今天」冻结为 handoff 快照日 2026-12-05（仅 patch `_today`，其余全走真实应用/路由/会话），保证数字可复核。
3. **openapi**：paths 96 → 103（**+7 路径**：inventory-pools / shipments / shipments/{id} / promotion-events / promotion-events/{id} / planning/preview / demo/planning），零删除。
4. **冒烟复核**：demo 固定样例 36/36 断言与 handoff 基准数字一致（首缺日、缺口件数、损失金额、latest_order_by、trend flat 0、B 款第 21 天、promotion 12/10）。

## 四、新增/修改文件

- 新增 `backend/app/domain/warehouse_planning.py`（纯计算域：推演/趋势/损失/排序/池聚合，无 IO 无打印）
- 新增 `backend/app/storage/warehouse_planning.py`（Memory + Sql 双仓储）
- 修改 `backend/app/storage/models.py`（+3 表：shipment_line / inventory_pool / promotion_event，均带 owner 隔离唯一约束）
- 修改 `backend/app/storage/repository.py`（Protocol + Memory/Sql 挂 `planning` 属性）
- 新增 `backend/app/api/v1/warehouse_planning_v1.py`（7 路由；401 用 `Depends(_owner)` 注入——依赖先于 body 校验解析，保证「会话缺失 401」优先于 422）
- 修改 `backend/app/api/v1/__init__.py`（注册路由）
- 新增 `backend/app/demo/warehouse_planning.py`（固定样例，锚定 12/05 快照）
- 新增 `backend/tests/api/test_v1_warehouse_planning.py`（42 用例）
- 新增 `backend/acceptance/m36_planning_acceptance.py`（43 项验收）
- 修改 `docs/api/openapi.json`（重导出）
- 新增 `docs/design/warehouse-planning-handoff.md`（契约文档随分支交付）

## 五、过程中发现并修复的缺陷

1. **促销倍率跨 SKU 泄漏**（冒烟抓到）：`_plan_response` 最初把全部活动倍率 map 应用给所有 SKU——A 款 12/9-11 的 ×1.6 使 B 款首缺从 12/26 错误提前到 12/23。修复 = 倍率按活动 `sku_ids` 过滤；回归用例 `test_planning_multiplier_does_not_leak_across_skus` 锁定。
2. **401/422 顺序**：鉴权写在函数体内时，未登录 + 非法 body 会先返回 422。改为 `Depends(_owner)`（FastAPI 依赖先于 body 解析），401 优先。
3. **显式活动 ID 不适用 SKU 的跳过路径 500**（验收脚本抓到，单测未覆盖）：`event["event_id"]` 把字符串当 dict 取下标；适用时列表推导短路才侥幸通过。修复 + 新增 `test_planning_promotion_event_not_applicable_to_sku_is_flagged`。

## 六、局限与诚实声明

- **基线口径**：任务书写「baseline 9c4cb30，1193 passed」，实测基线 collected 1191（差异 −2，非新增测试被删——本分支未改动任何既有测试）；当前全量 1233。
- **趋势「数据不足」的触发较常见**：锚定样本最新日保证窗口完整，但 forecast 输入不足 14 天或历史有缺天即 insufficient_data（契约要求缺天不外推，故从严）。
- **调拨/加急只是建议动作**：可调拨池不进入逐日推演（未确认为已确认供给，契约「目标站点销量预测只计可按时进入该站点的供给」），国内仓来不及调拨时缺口不被抵消（有测试锁定）。
- **unit_contribution/unit_price 为请求级输入**：账号数据目前无净贡献字段，故按 handoff「经确认的」口径由请求提供；缺省时 `loss.amount=null` 仅保留缺口。
- **ruff 未执行**（项目无 lint 配置文件，沿用既往里程碑惯例声明）。
- **worktree 隔离**：主工作区（SailCompass-code）有其他会话的未提交改动，全程未触碰；本分支改动全部在 m36-wt。
- 未 commit，staged 与否听凭验收；全部改动已列出（第二节文件清单）。