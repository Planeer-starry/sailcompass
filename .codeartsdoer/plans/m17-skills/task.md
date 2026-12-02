# M17 项目 Skill 展示后端 — 任务清单

## T1: 生成静态 Skill 清单

- **Objective**: 实现仓库根生成脚本，扫描项目级 Skill 的 frontmatter 并输出可随镜像发布的静态清单。
- **Requirements**: R1, R3, R4
- **Write set**: `scripts/gen_skills_manifest.py`, `backend/app/skills_manifest.json`
- **Provides**: C-MANIFEST-SCHEMA@1, C-GEN-CLI@1 (design.md §2.2)
- **Consumes**: 无
- **Blocked by**: none
- **Deliverable**: `scripts/gen_skills_manifest.py` 提供 `build_manifest(skills_dir, generated_at)`、`main(argv)`、`--check` 与固定白名单/来源/功能映射；`backend/app/skills_manifest.json` 为按 C-MANIFEST-SCHEMA@1 生成的六 Skill 清单，路径全部仓库相对。

## T2: 新增 GET /api/v1/skills 公开接口

- **Objective**: 提供无鉴权的 Skill 展示接口，运行时只读静态清单并对缺失/损坏清单降级为空结果。
- **Requirements**: R2, R3
- **Write set**: `backend/app/api/v1/skills.py`, `backend/app/api/v1/__init__.py`
- **Provides**: C-SKILLS-API@1 (design.md §2.2)
- **Consumes**: C-MANIFEST-SCHEMA@1 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `backend/app/api/v1/skills.py` 暴露 `router` 与 `GET /api/v1/skills`，按字段白名单投影清单、丢弃绝对路径、设置 `Cache-Control: no-cache`，异常降级为 `{"skills": [], "total": 0}`；`__init__.py` include 该 router。

## T3: 新增 M17 清单与接口测试

- **Objective**: 为清单结构、生成器幂等/校验、接口结构与公开性、降级行为提供 ≥6 条 pytest 用例。
- **Requirements**: R1, R2, R4
- **Write set**: `backend/tests/api/test_v1_m17_skills.py`
- **Provides**: 无
- **Consumes**: C-MANIFEST-SCHEMA@1, C-SKILLS-API@1, C-GEN-CLI@1 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `backend/tests/api/test_v1_m17_skills.py` 中不少于 6 个 `test_*` 函数，覆盖六 Skill 清单字段合法、接口 200/total=6、访客可访问、`Cache-Control`、清单缺失与损坏降级、生成器 `--check` 通过及重复生成稳定。

## T4: 导出 OpenAPI 并记录验收日志

- **Objective**: 刷新 OpenAPI 产物并以真实执行输出撰写 M17 验收日志。
- **Requirements**: R4
- **Write set**: `docs/api/openapi.json`, `docs/codearts-log/M17-skills-2026-12-02.md`
- **Provides**: 无
- **Consumes**: C-MANIFEST-SCHEMA@1, C-SKILLS-API@1, C-GEN-CLI@1 (design.md §2.2)
- **Blocked by**: T1, T2, T3（evidence: openapi 导出需 `/api/v1/skills` 已注册；日志需清单与测试真实产出与结果）
- **Deliverable**: `docs/api/openapi.json` 含 `/api/v1/skills` 路径；`docs/codearts-log/M17-skills-2026-12-02.md` 以中文记录生成命令、清单六 Skill、接口响应结构、空清单降级结果、pytest 汇总与 openapi paths 数量。