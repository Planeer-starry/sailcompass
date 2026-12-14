# 四 Agent 执行与独立审查

v2 报告继续使用产品分析、市场洞察、Listing 优化和独立审查四段。前三段输出按原有版本机制保存，末段以提交资料、实际正文版本、当前规则库快照和模型审查结果生成审查记录。现有任务详情、导出与复审路径继续使用原有接口。

## 审查与修订

- 审查模型返回 `rows`、`checks`、`findings`。发现必须引用所属段的真实原文。服务端核对字段、枚举和引文，独立检查可比较的容量、重量、目标市场、无来源市场数值以及未经验证的认证或安全宣传。同币种售价和单位成本齐备时，可按差额除以售价核算毛利率。
- 确认的资料冲突、无依据的市场数值和可直接删除的未经验证宣传进入定向修订。改变上游后，受其影响的下游 Agent 重新生成或核对。确有修改才写新版本，然后由第四 Agent 重新审查。未改变的正文仍引用原版本。
- 每任务默认最多两轮自动修订，`SAILCOMPASS_MAX_REPAIR_ATTEMPTS` 可设为 0、1、2。无进展、修订失败和中断均留下记录。法律、证书、来源真实性或缺失的专业判断保留人工复核。
- 结论使用 `PASS`、`WARNING`、`BLOCKED`、`NEEDS_REVIEW`。通过仅表示本次数据和规则快照下可进入报告导出流程。红黄风险待处理、证据不足、规则版本过期或正文版本变化仍触发现有门槛。风险确认与补交材料不会改变发布结论。
- 原始提交资料标为 `USER_INPUT`，公式推算标为 `CALCULATED_DATA`，模型判断标为 `AI_INFERENCE`，规则库中符合本次范围且已经核实的来源标为 `VERIFIED_DATA`。补交的证据在系统内记录为待核实，不会自动访问其链接或视为官方凭证。

## 接口

### GET /api/v1/tasks/{task_id}/execution

| 字段 | 说明 |
| --- | --- |
| `runs` | 保留原字段，新增执行 ID、任务与 Agent 标识、输入和输出版本、阶段、耗时和修订轮次。中断的记录标为 `interrupted`。 |
| `audits` | 按审查时间排列。每条包含审查 ID、序号、三段版本、规则版本、每段结论、结构化发现和最终状态。 |
| `repairs` | 每轮的触发审查、关联发现、影响段落、版本、执行结果和复审 ID。 |
| `repair_limit` | 当前服务的自动修订上限。 |
| `human_actions` | 人工操作、说明、操作者、时间与证据核实状态。 |
| `recoverable` | 运行占位已经到期，可通过原重试接口恢复。 |
| `review` | 当前版本的发布判断。匹配到独立审查记录时回传 `audit_id`。 |

结构化发现保留发布判断使用的 `status`，另用 `confidence` 区分 `CONFIRMED`、`SUSPECTED`、`UNVERIFIED`。每条可追溯到 `finding_id`、Agent、具体字段、类别、严重程度、原文、理由、证据、修订建议和处理标志。

### POST /api/v1/tasks/{task_id}/audits/{audit_id}/actions

请求体含 `submission_id`（UUID）、`finding_id`、`action` 以及 1–1800 字符的 `note`。`action` 支持 `acknowledge`、`provide_evidence`、`escalate`。响应为 `{ "action": ... }`。同一提交 ID 加同一内容返回同一条记录。审查版本变化、同一提交 ID 携带不同内容或任务执行中返回 409。访客不能追加人工记录，账号沿用任务归属校验。

修改正文仍用段落编辑接口，提交新审查仍用现有合规重算接口。界面可从发现直接定位对应段落。

### POST /api/v1/tasks 与 POST /api/v1/tasks/{task_id}/retry

创建报告支持可选的 `Idempotency-Key`（UUID）。同账号加同请求体复用同一任务，重放冲突返回 409。重跑和人工重算共用任务占位。持久仓储用现有任务记录保存租约和段落检查点，进程退出后可在占位到期时主动恢复；内存仓储随进程退出清空。

当前租约为 15 分钟，阶段推进时刷新。恢复不会跳过尚未完成的修订依赖。旧进程若重新响应，在进入写入阶段前会检查占位。系统采用显式恢复，外部模型请求在中断窗口内可能需要重新发起。

## 存储与边界

任务现有 JSON 元数据保存审查、执行、修订和人工记录，正文与规则快照继续复用现有表。自动修订引用的版本保留用于追溯。此次核验覆盖报告内容、已有词库和可读取的提交资料；没有接入的数据源会保留待核实状态。平台审批、证书真伪、专利检索、外部竞品数据和各司法辖区的法定结论仍依赖相应证据与专业复核。

## 实现文件

| 范围 | 文件 |
| --- | --- |
| 调度、审查、修订 | `backend/app/domain/pipeline.py`、`agent_audit.py`、`release_review.py`、`compliance.py`、`revision.py` |
| Agent 与协议 | `backend/app/agents/pipeline_agents.py`、`backend/app/agents/prompts/compliance.md` |
| API 与仓储 | `backend/app/api/v1/tasks_v1.py`、`sections_v1.py`、`compliance_v1.py`、`backend/app/storage/repository.py` |
| 执行中心与编辑 | `frontend/src/components/report/AgentAuditCenter.vue`、`ExecutionDetails.vue`、`frontend/src/views/Report.vue`、`Workbench.vue` |
| 前端协议 | `frontend/src/api/endpoints/reportExecution.ts`、`tasks.ts` |
| 回归测试 | `backend/tests/api/test_agent_audit_workspace.py`、`backend/tests/unit/test_m4a_domain.py`、`frontend/src/views/__tests__/ask.spec.ts`、`frontend/tests/e2e/execution-review.spec.ts` |

## 验证结果

- 后端全量 1324 项通过。覆盖定向修订、依赖补跑、无进展上限、断点恢复、重复请求、审查协议异常、版本回退、人工证据和发布拦截。
- 前端 222 项单测通过，Lint、类型检查和生产构建通过。
- 5 项报告页 Playwright 回归通过，覆盖拦截、三种格式下载和移动端操作。另在本地构造模型响应验证补证、原段定位及直接编辑。
- 测试以受控模型响应验证应用逻辑。生产模型和第三方证据来源需要各自的联调环境。
