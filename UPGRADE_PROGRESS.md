# SailCompass 3.0 续跑检查点

2026-12-15 · Phase 0 已审计，Phase 1 第一批可靠性与安全改造已验证。基线 95dc437。详见 SailCompass_Architecture_Audit.md，含 API 契约、架构图和迁移回退说明。未发布线上。

## 本轮修改与验收
1. backend/app/api/v1/report_admission.py、tasks.py、tasks_v1.py、domain/plan_limits.py、storage/repository.py 统一新旧任务准入。内存及 SQLite 验证并发抢最后一个名额、同键重放、冲突拒绝和跨入口额度。
2. storage/report_jobs.py、domain/pipeline.py、api/v1/sections_v1.py、frontend/src/stores/task.ts、views/Report.vue 增加到期拒写、编辑隔离、依赖失效提示与再次确认。验证重启、迟到写入、取消、旧版兼容和上游版本变化。前端确认按钮已编译，未做本轮浏览器实测。
3. api/v1/stream.py、frontend/src/api/sse.ts、composables/useTaskStream.ts、views/Report.vue 实现连接内序号校验、快照补偿和有界重连，已用模拟断流测试。
4. storage/image_slots.py、storage/models.py、api/v1/images.py、images_v1.py 增加生图预留及部分成功保护。新增表 image_reservation。预留按请求，非供应商账单或跨请求付费幂等。
5. 测试改动在 backend/tests/api/test_report_jobs.py、test_sse.py、test_v1_m33_image_persist.py、test_v1_m51_plan_limits.py 和 frontend/src/api/__tests__ 下的 sse、taskReconnect。

## 实际命令和结果
- backend 目录，用 Python 3.13，PYTHON_DOTENV_DISABLED=1。基线 python -m pytest -p no:cacheprovider -q tests/api/test_v1_m51_plan_limits.py tests/api/test_report_jobs.py tests/api/test_release_review.py 通过 29 项。
- python -m pytest -p no:cacheprovider -q -o addopts= -ra --maxfail=4 通过 1511 项，315.91 秒。最后一次图片异常修订后另跑 python -m pytest -p no:cacheprovider -q -o addopts= -ra tests/api/test_v1_m33_image_persist.py tests/api/test_v1_m51_plan_limits.py tests/api/test_v1_m22_image_consistency.py tests/golden 通过 112 项。存在 pytest 插件和 fitz 弃用警告。用例有重叠，不能相加。
- frontend 目录 npm run lint、npm run build（含 vue-tsc）、npm run test -- --run 均退出 0，48 个文件 331 项通过。原始测试输出保存在 docs/verification/sc30/。
- 无真实付费调用、ECS 操作、CodeArts 远端验证、生产迁移、PostgreSQL 实例验证、真实用户试点或本轮多尺寸 E2E。不能据此声明模型表现或上线可用。

## 恢复顺序
先查看 Git 状态与本文件，保留其他未提交修改。先补 Phase 1 剩余问题，验收后进入 Phase 2。
- 待做：访客共享范围的兼容迁移、对上传关联和人工复核做幂等复查、跨月与删除后的计费策略、供应商超时不确定状态与重试确认、真实代理断线及浏览器回归。当前任务仍由进程内后台执行，过期后明确失败，手动恢复。未建立独立执行队列。
- 后续：受控 Planner + 工具注册和确认协议，项目证据检索、商品记忆和受控修复增强，合成评测与观测，最后做高级编排、全平台体验和独立验收。尚未开展三组真实模型对照。不能把本次工程测试计为智能体效果指标。

## Phase 2 · 受控计划与执行
- 基于 b965dfa 增加 domain/planner.py、api/v1/planner_v1.py、report_admission、tasks_v1 共享入口及小罗盘 ProjectPlanner。只提交 FloatingAssistant 本轮新增片段，未提交原先的工作区变更。
- 登录用户在项目或报告页输入“查看市场、风险和品牌”或“生成美国市场 Listing”，点击预览。POST /api/v1/planner 仅传 project_id 和 intent。POST /api/v1/planner/{plan_id}/execute 仅传 confirmation。GET 同计划地址同步状态。服务端重算依赖、项目版本与模型配置，预览有效 15 分钟，完整报告沿用四阶段、额度和导出门禁。同计划重复执行复用任务。
- 当前为确定性意图编译与结构化协议，不是模型原生 Function Calling。不能发布、审批、删除或跳过审查。没有可信成本时返回 null。后台任务取消、恢复沿用报告页。
- backend 执行 python -m pytest -p no:cacheprovider -q -o addopts= -ra tests/api/test_planner.py tests/api/test_v1_m51_plan_limits.py tests/api/test_report_jobs.py，42 通过；frontend ProjectPlanner 3 项单测、定向 ESLint 和 build 通过。内存和 SQLite、演示模型，未调用付费服务。下一步检索、证据与复评。

### Phase 2 独立审查修复
独立评审指出旧查询过期、确认凭据回读、任务存档异常干扰调度、混合意图误判。planner_v1 和 domain/planner 已改为只在预览发凭据、读取时重取项目结果、按计划编号恢复既有任务、拒绝混合生成。档案写入故障会提示手动核查关联。小罗盘说明完整报告只使用原项目资料。python -m pytest -p no:cacheprovider -q -o addopts= -ra tests/api/test_planner.py 15 项通过。
