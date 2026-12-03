# M23 全局用量统计接口（admin usage）交付日志

日期：2026-12-03
分支：`feat/m23-admin-usage`（基于 `feat/v6-baseline` = 343c799，含用户在其上提交的 M22 定稿 a25239c）
交付方式：worktree `E:/dev/SailCompass-6.0/m23-wt` 隔离验收（主工作区在验收期间被 M24 会话切走，按 M19 教训改用 worktree，M24 工作未受影响）

## 一、目标与交付

为管理员提供全局模型调用用量统计接口，供后台管理界面使用（本次只做接口，不做前端页面）：

- `GET /api/v1/admin/usage?days=7|30|90`，也支持 `from`/`to`（ISO 日期，业务时区，完整给出时优先于 days）
- 权限：未登录 401 `AUTH_REQUIRED` / 失效会话 401 `SESSION_EXPIRED` / 非管理员 403 `FORBIDDEN`（user、machine、legacy 一律 403） / admin 200
- 数据源：`llm_call` 表（M1b）；用户归属经 `task_id LEFT JOIN task.owner_id`（**未加 user_id 列**，遵守不改表约束）

## 二、实现清单

| 文件 | 类型 | 内容 |
|---|---|---|
| `backend/app/domain/admin_usage.py` | 新增 | 范围解析 `resolve_range`（含业务时区时间戳）、聚合组装 `summarize_admin_usage`、演示空结构 `demo_admin_usage`、入口 `build_admin_usage`（纯函数，无 IO） |
| `backend/app/api/v1/admin_v1.py` | 新增 | 路由 + admin 门控 + 参数解析（`from` 为 Python 保留字，用 `Query(alias="from")`） |
| `backend/app/storage/repository.py` | 修改 | Protocol 声明 + Memory 内存聚合 + Sql **SQL GROUP BY 聚合**（sqlite json1 / postgresql `->>` 双方言表达式） |
| `backend/app/storage/db.py` | 修改 | `init_db` 追加 `CREATE INDEX IF NOT EXISTS ix_llm_call_created_at`（范围聚合加速，新库/旧库幂等） |
| `backend/app/api/v1/__init__.py` | 修改 | 注册 admin_v1 路由 |
| `backend/tests/api/test_v1_m23_admin_usage.py` | 新增 | 19 用例 |
| `backend/tests/unit/test_m23_admin_usage_repo.py` | 新增 | 3 用例（双仓储聚合一致性 + 索引幂等） |
| `docs/api/openapi.json` | 导出 | paths 70 → **71**（+1：`/api/v1/admin/usage`） |

## 三、聚合规则实现（与需求逐条对照）

1. **token 缺值传播**：任一调用 `tokens_in=0` / `tokens_out=0`（未上报）→ 该侧合计为 **null**，绝不按 0 累计。SQL 端用 `SUM(tokens_in)` + `SUM(CASE WHEN tokens_in=0 THEN 1 ELSE 0 END)` 计缺值行数，domain 层 `zero > 0 → null`。
2. **成本**：直接读落库计费快照 `usage_details`（调用时已按 `LLM_TEXT_PRICING_JSON` 或 provider 计费定案，与 M15 `_totals` 同一来源），合法 `[A-Z]{3}` 币种 + 非负 `amount_micros` 才计入 `costs`（按币种字典序输出）；无快照/无合法定价 → `unpriced_calls++`；全部无定价 → `costs: []`。**不在聚合时重新估算**。
3. **by_day**：按业务时区 UTC+8 自然日聚合（sqlite `strftime(..., 'unixepoch', '+8 hours')`）；**缺测日直接跳过、不补 0**（选定的方案，见需求二选一项）。任务边界：范围上界为 to 次日 00:00（排他）。
4. **by_user**：`LEFT JOIN task` 取 owner_id；空 owner → `user_id:"unknown"` + `username:"未归属"`；owner 有值但 user 表无此账号（历史孤儿）→ `username: null`；按 calls 降序（并列按 owner_id 稳定序）截 20 条；**只输出 user_id/username，绝无密码哈希/邮箱等敏感字段**。
5. **by_capability**：text/vision/image 三分类，未知（含空串）归 `other`，按 text→vision→image→other 固定顺序输出。
6. **性能**：Sql 聚合为单条 SQL GROUP BY（按 group 4 条范围聚合 SQL：totals / by_day / by_user / by_capability），不拉全表到 Python；`llm_call.created_at` 新增索引供范围扫描，by_user JOIN 走 task 主键。
7. **演示模式**：范围内 0 条调用（无真实数据）或 `X-Force-Mode: demo` → `demo:true` 合法空结构（零值 totals、三个空数组）。

## 四、测试结果（真实执行）

- **全量 pytest：846 passed / 0 failed / 0 error**（192.02s，m23-wt 真实执行）
  - 基线 824（343c799 + M22 定稿 a25239c）+ M23 新增 22 = 846
  - 新增 22 ≥ 要求 12，覆盖：权限四态、机器身份不越权、totals 缺值传播、by_day 业务时区边界（北京 23:30/+1h 00:30 跨日）、缺测日跳过、by_user JOIN + unknown/孤儿用户 + 降序截 20、by_capability 四桶、成本多币种/混合/全无定价、days 校验、from/to 优先与缺省侧补齐、非法日期 400、演示模式空结构、敏感字段白名单扫描
- 仓储层双实现（Memory/Sql）聚合结果逐字段一致性测试通过（含 json 提取、缺值、币种、unknown 归类）

开发中修掉的问题（均有测试锁定）：
- `json_type(json_extract(...))` 会把提取出的 SQL 值（如 `"USD"`）再当 JSON 文本解析 → **malformed JSON**；改用核心函数 `typeof(json_extract(...))` 判断提取值类型。
- SQL `SUM` 对组内全 NULL 返回 NULL，与内存版 0 起点累加不一致 → `COALESCE(SUM(...), 0)` 统一契约。
- 双仓储聚合输出加 `(bucket, currency)` 确定性排序（SQL GROUP BY 无 ORDER BY 时顺序不保证）。
- `days=None`（未传参）被误判非法 → 只有显式传非法值才 400。

## 五、真实验收（当前数据库，真实执行）

环境：m23-wt 挂载主仓库 `data/sailcompass.db` 的一致性快照（sqlite backup API），uvicorn 真实起服 + curl。

**快照库概况**：llm_call 共 28 条（全部在今天 2026-12-03，capability 全部 text）；task 归属：8 任务无 owner（历史数据）、4 任务归属 admin（user-b3e1845a7cf342a4）；`LLM_TEXT_PRICING_JSON` 未配置。

**`curl -H "Cookie: <admin>" /api/v1/admin/usage?days=7` → 200**（真实响应全文）：

```json
{
  "demo": false,
  "range": {"from": "2026-11-27", "to": "2026-12-03", "days": 7},
  "totals": {"calls": 28, "input_tokens": null, "output_tokens": null, "unpriced_calls": 28, "costs": []},
  "by_day": [{"date": "2026-12-03", "calls": 28, "input_tokens": null, "output_tokens": null, "costs": []}],
  "by_user": [
    {"user_id": "unknown", "username": "未归属", "calls": 15, "input_tokens": null, "output_tokens": null, "costs": []},
    {"user_id": "user-b3e1845a7cf342a4", "username": "admin", "calls": 13, "input_tokens": null, "output_tokens": null, "costs": []}
  ],
  "by_capability": [{"capability": "text", "calls": 28, "input_tokens": null, "output_tokens": null}]
}
```

**手工核对（sqlite3 直查 vs API 响应）**：

| 核对项 | sqlite3 直查 | API 响应 | 结果 |
|---|---|---|---|
| llm_call 总数（7 天） | 28 | totals.calls = 28 | ✅ 一致 |
| by_user 归属分布 | [('', 15), ('user-b3e1845a7cf342a4', 13)] | [('unknown', 15), ('user-b3e1845a7cf342a4', 13)] | ✅ 逐条一致 |
| tokens 缺值 | tokens_in=0 共 8 条 | input_tokens = null（缺值传播） | ✅ 符合「缺值不当 0」原则 |
| 定价 | 无 LLM_TEXT_PRICING_JSON 配置 | unpriced_calls = 28、costs = [] | ✅ 如实反映无定价 |

其余真实验收：
- `?days=30` → 200，range 2026-11-04 ~ 2026-12-03（30 天窗口）✅
- `?from=2026-12-01&to=2026-12-02` → 200 demo:true（范围内无调用），range.days=2 ✅
- 未登录 → 401 `AUTH_REQUIRED` ✅；失效 Cookie → 401 `SESSION_EXPIRED` ✅
- 普通账号（快照库内临时创建 tester）登录 → 403 `FORBIDDEN` ✅
- `X-Force-Mode: demo` → 200 demo:true 空结构（有数据也强制演示）✅
- 响应敏感字段扫描：无 password_hash/api_key/secret/argon2 等泄露；by_user 仅白名单 6 键 ✅

## 六、局限（诚实标注）

1. **成本全部 unpriced**：当前 `.env` 未配置 `LLM_TEXT_PRICING_JSON`，真实 28 条调用无一定价，`costs: []` 是真实状态而非缺陷；配置费率后新调用会落库计费快照并可聚合出 costs。
2. **token 缺值为真实数据现状**：28 条中 8 条 tokens=0（部分调用上游未返回 usage），故真实响应的 input_tokens/output_tokens 为 null——这是「不把缺值当 0」原则的正确体现，合计恢复非 null 需上游完整上报。
3. **postgresql 表达式未实测**：`->>` / `to_char(... AT TIME ZONE '+08:00')` 分支为理论实现，生产若切换 postgresql 需实测；本仓库生产默认 sqlite（已实测）。
4. **历史孤儿 owner 的 username 为 null**：owner_id 有值但 user 表无账号（如 M12a 之前产生的记录）无法归属用户名，展示为 null 而非编造。
5. **by_day 缺测日跳过**（二选一方案的选定项）：无调用的日期不出现条目也不补 0；前端如需连续轴需自行补位。
6. **响应未定义 Pydantic response_model**：与 M15 dashboard 管理面板接口同风格（dict 返回），契约由测试白名单断言锁定；openapi 中该路径无 component schema。

## 七、过程中的重要事实（供后续里程碑参考）

- 验收期间主工作区（SailCompass-code）被 M24 会话切到 `feat/m24-image-prompt`（be29992，已合并远端 PR #26），M23 分支 `feat/m23-admin-usage` 被用户推进了 M22 定稿提交 a25239c（824 基线来源）。M23 全部代码改动 **未 touch M24 的任何文件**，最终在 m23-wt（a25239c）隔离完成全部验收。
- 主工作区当时环境跑出的 810 = 767（be29992 无 M22 测试）+ 21（M24 新增）+ 22（M23），非 M23 回归口径；M23 的回归口径以 m23-wt 的 **846** 为准。
- 未 commit（遵守停等纪律）：m23-wt 的改动待人工确认后再并入 `feat/m23-admin-usage`。