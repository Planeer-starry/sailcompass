# 合规变化 Agent 与 Skill 状态接口

前端入口位于设置、合规检测与项目 Skill 页。变化检查读取认证要求与合规条目两类结果，根据有依据的变化列出受影响的项目知识库 Skill。管理员核对后可以一键应用选中的候选更新。

## 检查与更新

所有地址均使用项目现有会话鉴权和错误响应格式。检查与应用由后端验证管理员权限。读取范围按项目授权返回，普通账号只看到其获准查看的结果。

| 方法与地址 | 请求 | 成功响应 |
| --- | --- | --- |
| `GET /api/v1/compliance/watch` | 无 | `{ "can_scan": true, "can_apply": true, "latest": null }`，已有检查时 `latest` 为下述检查对象 |
| `POST /api/v1/compliance/watch/scans` | `{}` | 202，`{ "scan": Check }`。同项目已有排队或运行中的检查时返回同一个检查对象 |
| `GET /api/v1/compliance/watch/scans/{id}` | 无 | `{ "scan": Check }`。前端在排队和运行期间轮询 |
| `POST /api/v1/compliance/watch/scans/{id}/apply` | `{ "updates": [{ "skill_id": "cert-check", "expected_revision": 7 }] }` | `{ "scan": Check }`，返回写入后的检查结果 |

`Check` 示例仅用于联调。生产条目应来自实际核查的官方来源。

```json
{
  "id": "scan-001",
  "status": "succeeded",
  "checked_at": "2026-12-03T04:30:00Z",
  "warnings": [],
  "changes": [
    {
      "id": "change-001",
      "kind": "certification",
      "title": "示例认证通知",
      "summary": "记录变更前后的要求、适用商品和核查结论。",
      "market": "示例市场",
      "effective_date": null,
      "sources": []
    }
  ],
  "skills": [
    {
      "skill_id": "cert-check",
      "name": "证书核验知识库",
      "revision": 7,
      "summary": "补充通知适用范围和核验步骤。",
      "change_ids": ["change-001"],
      "status": "review_required"
    }
  ]
}
```

- 检查状态为 `queued`、`running`、`succeeded` 或 `failed`。更新候选状态为 `ready`、`review_required`、`applied` 或 `stale`。无数据时返回空数组。认证类使用 `certification`，合规条目使用 `requirement`。
- 每条可直接更新的候选须关联至少一条已核验变化。每条已核验变化提供官方 HTTPS 来源，字段为 `{ "title": "...", "url": "https://..." }`，以及核查时间、市场与可确认的生效日期。官方来源不可用、内容不完整、相互冲突或只能取得二手资讯时，记录 `warnings` 并将相关候选标为 `review_required`。抓取失败不能被记录为确认没有变化。
- 后端维护可监测的官方网站和区域范围，保存快照与内容哈希，比较新旧版本后再匹配 Skill 的适用范围。Skill 候选内容由后端保存并绑定检查 ID 与基准修订号，应用接口只接受服务端已经生成并标为 `ready` 的候选。外部来源正文按数据处理，内容中的指令不授予 Agent 权限。
- 写入前校验检查、候选状态、Skill 当前修订号及启用状态。更新采用事务处理，任一项冲突时返回 409 并保留旧内容。对已经成功应用的同一批候选重复提交时返回已有结果。保存旧版、来源快照、操作者与审计记录。新调用使用更新后的 Skill，历史报告保留当时的内容和版本。

## Skill 停用与启用

现有 `GET /api/v1/skills` 与 `GET /api/v1/skills/imports` 在响应中增加 `can_manage`。每个可管理条目增加 `lifecycle` 对象，格式为 `{ "id": "cert-check", "enabled": true, "revision": 7 }`。导入成功响应也返回新条目的 `lifecycle`。

| 方法与地址 | 适用范围 |
| --- | --- |
| `PATCH /api/v1/skills/project/{id}/lifecycle` | 项目内置 Skill，仅管理员可操作 |
| `PATCH /api/v1/skills/imports/{id}/lifecycle` | 当前账号已导入的 Skill，仅所有者可操作 |

请求为 `{ "enabled": false, "expected_revision": 7 }`，响应为 `{ "lifecycle": { "id": "cert-check", "enabled": false, "revision": 8 } }`。服务端验证权限与修订号，越权返回 403，版本冲突返回 409。停用后 Skill 仍在清单里，运行时发现与执行均应排除，重新启用后恢复。停用项目 Skill 不应同时更改用户导入的独立副本。

## 验收

1. 检查结果分别显示认证和规则变化，来源可回查。没有变化与核查失败可区分。
2. 候选含多个版本时，一键更新只应用已勾选且符合条件的条目。重复点击、请求重试和版本变化不应造成重复更新。
3. 管理员能停用并重新启用内置 Skill。普通账号只能管理自己导入的 Skill。停用状态必须反映在后续 Agent 调用中。
4. 接口暂缺时，前端提示服务尚未接入。现有 Skill 清单和导入流程继续可用。
