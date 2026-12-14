# SailCompass Admin Console 2.0 接口交接 · 码道

管理后台入口为 `/#/admin`。本次联调只涉及管理台数据。账号启停、权益写入、平台模型目录和权限规则继续使用 [原管理接口](admin-console-handoff.md)。

## 运行环境核对

本机 `127.0.0.1:8020` 实测健康与会话接口返回 JSON。未登录访问旧版 `overview`、`users`、`memberships`、`models`、`audit`、`usage` 返回 401。下表五个新增接口均返回 404，说明该实例尚未提供这组路由。

当前工作区已有实现，入口在 `backend/app/api/v1/admin_v1.py`，由同目录 `__init__.py` 注册。码道优先同步工作区实现到部署分支并在目标环境验收。若目标分支缺少实现，可按下述约定补齐。Vite 开发代理目前目标为 `127.0.0.1:8000`，由 FastAPI 托管的页面则用当前站点同源请求。联调时以浏览器 Network 中实际的请求来源和目标实例为准。

| HTTP | 路径 | 前端使用位置 |
| --- | --- | --- |
| GET | `/api/v1/admin/task-activity` | 运营概览的任务趋势 |
| GET | `/api/v1/admin/plans` | 专业版权益的已发布套餐 |
| GET | `/api/v1/admin/account-directory` | 账号管理列表和套餐筛选 |
| GET | `/api/v1/admin/audit-records` | 审计日志全量筛选和分页 |
| GET | `/api/v1/admin/usage-breakdown` | 模型用量、成本趋势和排行 |

## 任务趋势

`GET /api/v1/admin/task-activity?days=7`

`days` 默认 7，支持 7、30、90。按北京时间自然日升序，包含当天，返回恰好相应天数。未创建任务的日子返回 0。统计平台内非演示报告任务，已软删除的任务仍计入其创建日，口径与概览一致。返回聚合值。

```json
{"points":[{"date":"2026-12-06","count":2},{"date":"2026-12-07","count":0}]}
```

示例仅展示两个数据点。非法范围返回 `400 VALIDATION_ERROR`。

## 已发布套餐

`GET /api/v1/admin/plans`

读取现有公开套餐目录，以已发布配置为准。只返回 `id`、`name`、`description`、`price_label`、`features`。

```json
{"plans":[{"id":"basic","name":"基础版","description":"覆盖基础出海工具","price_label":"免费","features":["市场洞察"]}]}
```

使用已发布价格与权益，禁止返回 Stripe 标识、支付凭据、账号申请记录。无已发布套餐返回 `{"plans":[]}`。

## 账号目录

`GET /api/v1/admin/account-directory?q=&status=active&plan=pro&limit=20`

可选参数为 `q`、`status=active|disabled`、`plan=basic|pro`、`limit`、`cursor`，空筛选值表示全部。按注册时间、账号 ID 倒序，搜索与筛选在分页前执行。`q` 匹配用户名或账号编号。`plan` 按现有权益和到期时间派生，普通账号有有效专业版权益时为 `pro`，其余为 `basic`，管理员为 `null`。账号状态与权益时间独立。

```json
{"items":[{"id":"user-1","username":"example","role":"user","status":"active","plan":"pro","version":3,"created_at":"2026-12-03T02:00:00Z"}],"next_cursor":null}
```

启停继续提交给既有 `PATCH /api/v1/admin/users/{user_id}`，专业版开通、续期和撤销继续走既有 `POST /api/v1/admin/memberships/{user_id}/actions`。这两类操作保留 `expected_version`、`reason` 及审计验证。

## 审计日志

`GET /api/v1/admin/audit-records?q=&actor=operator&action=membership.grant&from=2026-12-01&to=2026-12-12&limit=20`

可选条件为 `q`、`actor`、`action`、`from`、`to`、`limit`、`cursor`。日期为 `YYYY-MM-DD`，按北京时间包含起止日。操作者按完整账号名不区分大小写匹配，`action` 按动作代码匹配。按时间、审计 ID 倒序，筛选先于分页。同秒记录按 ID 稳定翻页。输出字段沿用审计白名单。

```json
{"items":[{"id":"audit-1","occurred_at":"2026-12-03T02:00:00Z","actor":"operator","action":"membership.grant","target_id":"user-1","outcome":"success","request_id":"req-1"}],"next_cursor":null}
```

账号目录和审计记录的 `limit` 默认 20，范围 1–50。游标绑定查询与筛选条件，末页返回 `null`，游标无效或改筛选后复用旧游标返回 400。

## 用量与成本

`GET /api/v1/admin/usage-breakdown?days=7&model=example-text&tool=listing`

日期参数继承原 `/api/v1/admin/usage`。支持 7／30／90 天以及完整的 `from`、`to`，完整日期范围优先。可选 `model` 对应调用日志的 `model`，`tool` 对应 `section`，省略时不筛选，显式空字符串匹配无归类记录。筛选应用于各项聚合。`by_model`、`by_tool` 仅在新端点返回。

```json
{
  "demo": false,
  "range": {"from":"2026-12-06","to":"2026-12-12","days":7},
  "totals": {"calls":1,"input_tokens":100,"output_tokens":60,"unpriced_calls":0,"costs":[{"currency":"USD","amount_micros":32000}]},
  "by_day": [{"date":"2026-12-12","calls":1,"input_tokens":100,"output_tokens":60,"costs":[{"currency":"USD","amount_micros":32000}]}],
  "by_user": [{"user_id":"user-1","username":"example","calls":1,"input_tokens":100,"output_tokens":60,"costs":[{"currency":"USD","amount_micros":32000}]}],
  "by_capability": [{"capability":"text","calls":1,"input_tokens":100,"output_tokens":60}],
  "by_model": [{"key":"example-text","calls":1,"input_tokens":100,"output_tokens":60,"costs":[{"currency":"USD","amount_micros":32000}]}],
  "by_tool": [{"key":"listing","calls":1,"input_tokens":100,"output_tokens":60,"costs":[{"currency":"USD","amount_micros":32000}]}]
}
```

金额读入库计费快照并按原币种汇总，`amount_micros` 的单位为百万分之一。缺价计入 `unpriced_calls`，缺失 token 返回 `null`。无匹配或强制演示时返回 `demo:true`、合法范围、空分组和空金额。保留旧版 `/usage` 的响应结构。

## 部署验收

1. 在实际访问后台的同一站点，未登录请求五个新增接口均应返回 JSON `401 AUTH_REQUIRED`，普通账号应收 `403 FORBIDDEN`。使用启用中的管理员登录后，逐项确认 JSON `200`、响应结构和 `Cache-Control: private, no-store`。只有机器密钥同样不可访问。
2. 在隔离测试库准备跨北京时间零点的普通和演示任务、有效与已到期的权益，以及带两个币种和缺价记录的模型调用。验证任务分桶、套餐筛选、审计跨页和成本分组。
3. 通过前端执行账号启停、专业版开通／续期／撤销，核对原写入接口、版本冲突及审计记录。使用有效空数据验证界面空态，避免把接口失败显示成零。
4. 同步构建产物与后端路由。若目标仍返回 404，检查服务启动目录、部署版本和反向代理转发路径。确认生产日志及接口响应中没有密钥、Cookie、密码哈希和原始调用内容。

源码侧可运行 `backend/tests/api/test_v1_m25_admin_console.py`、`backend/tests/unit/test_m25_admin_repo.py`、`backend/tests/api/test_v1_m23_admin_usage.py` 复验。
