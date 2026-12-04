"""M10 单元用例：规则领域层、规则驱动词库（含回退）、快照 rules_version 与迁移幂等。

契约：C-RULE-DOMAIN@1、C-RULESET-CONSUMER@1、C-SNAPSHOT-RULES-VERSION@1、C-MIGRATION@1。
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from app.domain import pipeline, rules, tools
from app.domain.compliance import recheck_compliance_business
from app.storage.db import build_engine, init_db
from app.storage.repository import MemoryRepository, SqlRepository, get_repository

REPO_ROOT = Path(__file__).resolve().parents[3]
MIGRATION_PATH = REPO_ROOT / "scripts" / "migrate_compliance_rules.py"

INFO = {
    "product": "316 不锈钢保温杯",
    "selling_points": "保温 12 小时",
    "params": "500ml",
    "category": "家居",
    "platform": "Amazon",
    "market": "美国",
    "languages": ["en"],
}

FULL_V1 = {"insight": 1, "listing": 1, "compliance": 1, "quality": 1}

FCC_URL = "https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15"

# C-MIGRATION@1 依据真实性白名单：仅这 7 个 URL 允许 verified=true
VERIFIED_CERT_URL = {
    "CE": "https://single-market-economy.ec.europa.eu/single-market/ce-marking_en",
    "REACH": "https://environment.ec.europa.eu/topics/chemicals/reach-regulation_en",
    "RoHS": "https://environment.ec.europa.eu/topics/waste-and-recycling/rohs-directive_en",
    "UKCA": "https://www.gov.uk/guidance/using-the-ukca-marking",
    "PSE": "https://www.meti.go.jp/english/policy/economy/consumer/pse/index.html",
    "LFGB": "https://www.gesetze-im-internet.de/lfgb/",
    "FCC": FCC_URL,
}
VERIFIED_URLS = set(VERIFIED_CERT_URL.values()) | {FCC_URL}

_MIGRATION_MODULE = None


def _migration():
    """按文件路径加载迁移脚本（它不是 app 包内模块）。"""
    global _MIGRATION_MODULE
    if _MIGRATION_MODULE is None:
        spec = importlib.util.spec_from_file_location("m10_migrate_compliance_rules", MIGRATION_PATH)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        _MIGRATION_MODULE = module
    return _MIGRATION_MODULE


def _run_migration(monkeypatch, capsys) -> str:
    """在不触碰真实 sqlite 的前提下执行迁移入口，返回 stdout。"""
    mig = _migration()
    monkeypatch.setattr(mig, "init_db", lambda *args, **kwargs: None)
    monkeypatch.setattr(mig, "get_repository", get_repository)
    assert mig.main() == 0
    return capsys.readouterr().out


def _create(kind: str, value: str, **scope) -> dict:
    return rules.create_rule({"kind": kind, "value": value, **scope})


def _rule(kind: str, value: str, platform=None, market=None, category=None, enabled=True) -> dict:
    return {
        "kind": kind,
        "value": value,
        "platform": platform,
        "market": market,
        "category": category,
        "enabled": enabled,
    }


def _repositories(tmp_path) -> list:
    memory = MemoryRepository()
    engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/m10_rules.db")
    init_db(engine)
    return [memory, SqlRepository(engine=engine)]


# ---------- 场景 1：字段校验与归一 ----------

def test_platform_kinds_reject_market_and_category() -> None:
    with pytest.raises(rules.RuleValidationError) as excinfo:
        rules.normalize_rule_fields(
            {"kind": "banned_word", "value": "cure", "platform": "Amazon", "market": "美国", "category": "3C电子"}
        )

    assert excinfo.value.details == {
        "market": "该 kind 不适用 market 字段",
        "category": "该 kind 不适用 category 字段",
    }
    assert str(excinfo.value) == "规则字段不合法"


def test_platform_kinds_require_platform() -> None:
    with pytest.raises(rules.RuleValidationError) as excinfo:
        rules.normalize_rule_fields({"kind": "risky_word", "value": "best"})

    assert excinfo.value.details == {"platform": "该 kind 需要 platform 字段"}


def test_certification_requires_market_and_nulls_platform() -> None:
    with pytest.raises(rules.RuleValidationError) as excinfo:
        rules.normalize_rule_fields({"kind": "certification", "value": "CE", "platform": "Amazon"})

    assert excinfo.value.details == {
        "market": "该 kind 需要 market 字段",
        "platform": "该 kind 不适用 platform 字段",
    }

    normalized = rules.normalize_rule_fields(
        {"kind": "certification", "value": "CE", "market": " 德国 ", "category": "3C电子"}
    )
    assert normalized == {
        "kind": "certification",
        "value": "CE",
        "platform": None,
        "market": "德国",
        "category": "3C电子",
        "enabled": True,
    }


def test_category_risk_requires_category_and_nulls_other_scopes() -> None:
    with pytest.raises(rules.RuleValidationError) as excinfo:
        rules.normalize_rule_fields({"kind": "category_risk", "value": "电池运输", "market": "美国"})

    assert excinfo.value.details == {
        "category": "该 kind 需要 category 字段",
        "market": "该 kind 不适用 market 字段",
    }

    normalized = rules.normalize_rule_fields(
        {"kind": "category_risk", "value": " 电池运输 ", "category": " 3C电子 "}
    )
    assert normalized["platform"] is None and normalized["market"] is None
    assert normalized["category"] == "3C电子"
    assert normalized["value"] == "电池运输"


def test_value_and_scope_length_bounds_are_reported_together() -> None:
    payload = {
        "kind": "banned_word",
        "value": "a" * 121,
        "platform": "p" * 101,
        "market": "m" * 101,
        "category": "c" * 101,
    }

    with pytest.raises(rules.RuleValidationError) as excinfo:
        rules.normalize_rule_fields(payload)

    assert excinfo.value.details == {
        "value": "value 去空白后需为 1-120 字符",
        # platform 超限后归为缺失，最终以“需要 platform”为准
        "platform": "该 kind 需要 platform 字段",
        "market": "market 去空白后需为 1-100 字符",
        "category": "category 去空白后需为 1-100 字符",
    }

    with pytest.raises(rules.RuleValidationError) as range_excinfo:
        rules.normalize_rule_fields(
            {"kind": "certification", "value": "CE", "market": "德国", "platform": "p" * 101}
        )
    assert range_excinfo.value.details == {"platform": "platform 去空白后需为 1-100 字符"}

    # 边界值 120 / 100 必须通过（不是 off-by-one）
    normalized = rules.normalize_rule_fields(
        {"kind": "banned_word", "value": "v" * 120, "platform": "p" * 100}
    )
    assert len(normalized["value"]) == 120 and len(normalized["platform"]) == 100


def test_empty_value_and_blank_scope_normalization() -> None:
    with pytest.raises(rules.RuleValidationError) as excinfo:
        rules.normalize_rule_fields({"kind": "banned_word", "value": "   ", "platform": "  "})

    assert excinfo.value.details == {
        "value": "value 去空白后需为 1-120 字符",
        "platform": "该 kind 需要 platform 字段",
    }

    normalized = rules.normalize_rule_fields(
        {"kind": "certification", "value": " CE ", "market": " 德国 ", "category": "   "}
    )
    assert normalized["value"] == "CE" and normalized["market"] == "德国"
    assert normalized["category"] is None


def test_enabled_defaults_to_true_and_is_coerced_to_bool() -> None:
    assert rules.normalize_rule_fields({"kind": "banned_word", "value": "cure", "platform": "Amazon"})["enabled"] is True
    assert rules.normalize_rule_fields(
        {"kind": "banned_word", "value": "cure", "platform": "Amazon", "enabled": None}
    )["enabled"] is True
    assert rules.normalize_rule_fields(
        {"kind": "banned_word", "value": "cure", "platform": "Amazon", "enabled": False}
    )["enabled"] is False
    assert rules.normalize_rule_fields(
        {"kind": "banned_word", "value": "cure", "platform": "Amazon", "enabled": 0}
    )["enabled"] is False


# ---------- 场景 2：稳定 ID 与重复键 ----------

def test_rule_id_is_stable_and_scope_sensitive() -> None:
    first = rules.rule_id_for("banned_word", "cure", "Amazon", None, None)

    assert first == rules.rule_id_for("banned_word", "cure", "Amazon", None, None)
    assert first.startswith("rule-") and len(first) == len("rule-") + 16
    assert first != rules.rule_id_for("banned_word", "cure", "eBay", None, None)
    assert first != rules.rule_id_for("risky_word", "cure", "Amazon", None, None)
    assert first != rules.rule_id_for("banned_word", "treat", "Amazon", None, None)


def test_duplicate_key_uses_empty_string_for_missing_scope() -> None:
    assert rules.duplicate_key("banned_word", "cure", "Amazon", None, None) == "banned_word|Amazon|||cure"
    assert rules.duplicate_key("certification", "CE", None, "德国", None) == "certification||德国||CE"
    assert rules.duplicate_key("certification", "CE", None, "德国", None) != rules.duplicate_key(
        "certification", "CE", None, "德国", "3C电子"
    )


# ---------- 场景 3：CRUD 编排 ----------

def test_create_rule_persists_traceable_evidence_and_bumps_version() -> None:
    repo = get_repository()

    rule = rules.create_rule(
        {
            "kind": "certification",
            "value": "CE",
            "market": "德国",
            "source": "欧盟 CE 标志",
            "source_url": VERIFIED_CERT_URL["CE"],
            "verified": True,
            "verified_at": 1700000000.0,
            "note": "",
        }
    )

    assert rule["id"] == rules.rule_id_for("certification", "CE", None, "德国", None)
    assert rule["revision"] == 1
    assert rule["created_at"] == rule["updated_at"]
    assert rule["verified"] is True and rule["verified_at"] == 1700000000.0
    assert rule["source"] == "欧盟 CE 标志" and rule["source_url"] == VERIFIED_CERT_URL["CE"]
    assert repo.get_rules_version() == 1
    assert repo.get_compliance_rule(rule["id"])["value"] == "CE"
    assert rules.list_rules() == [rule]


def test_create_rule_duplicate_is_rejected_without_second_row() -> None:
    _create("banned_word", "cure", platform="Amazon")

    with pytest.raises(rules.DuplicateRuleError):
        # 值首尾空白已归一，仍应命中同一条重复规则
        _create("banned_word", " cure ", platform="Amazon")

    assert len(rules.list_rules()) == 1
    assert get_repository().get_rules_version() == 1


def test_create_rule_propagates_validation_error() -> None:
    with pytest.raises(rules.RuleValidationError) as excinfo:
        _create("banned_word", "cure")

    assert excinfo.value.details == {"platform": "该 kind 需要 platform 字段"}
    assert rules.list_rules() == []


def test_update_rule_not_found_raises() -> None:
    with pytest.raises(rules.RuleNotFoundError):
        rules.update_rule(
            "rule-missing",
            {"kind": "banned_word", "value": "cure", "platform": "Amazon", "expected_revision": 1},
        )


@pytest.mark.parametrize("expected", [None, "1", 2, True])
def test_update_rule_revision_conflict_variants(expected) -> None:
    rule = _create("banned_word", "cure", platform="Amazon")
    payload = {"kind": "banned_word", "value": "cure", "platform": "Amazon", "enabled": False}
    if expected is not None:
        payload["expected_revision"] = expected

    with pytest.raises(rules.RevisionConflictError):
        rules.update_rule(rule["id"], payload)

    stored = get_repository().get_compliance_rule(rule["id"])
    assert stored["revision"] == 1 and stored["enabled"] is True


def test_update_rule_keeps_evidence_and_bumps_revision() -> None:
    rule = rules.create_rule(
        {
            "kind": "banned_word",
            "value": "cure",
            "platform": "Amazon",
            "source": "Amazon 限制商品政策",
            "verified": True,
            "note": "人工核对",
        }
    )

    updated = rules.update_rule(
        rule["id"],
        {
            "kind": "banned_word",
            "value": "cure",
            "platform": "Amazon",
            "enabled": False,
            "expected_revision": 1,
        },
    )

    assert updated["revision"] == 2 and updated["enabled"] is False
    # PATCH 不修改依据字段
    assert updated["source"] == "Amazon 限制商品政策" and updated["verified"] is True
    assert updated["note"] == "人工核对"
    assert get_repository().get_rules_version() == 2


def test_update_rule_duplicate_check_excludes_self() -> None:
    cure = _create("banned_word", "cure", platform="Amazon")
    _create("banned_word", "treat", platform="Amazon")

    # 值不变的重提交不应被误判为重复
    same = rules.update_rule(
        cure["id"],
        {"kind": "banned_word", "value": "cure", "platform": "Amazon", "enabled": True, "expected_revision": 1},
    )
    assert same["revision"] == 2

    with pytest.raises(rules.DuplicateRuleError):
        rules.update_rule(
            cure["id"],
            {
                "kind": "banned_word",
                "value": "treat",
                "platform": "Amazon",
                "enabled": True,
                "expected_revision": 2,
            },
        )

    stored = get_repository().get_compliance_rule(cure["id"])
    assert stored["value"] == "cure" and stored["revision"] == 2


def test_update_rule_maps_storage_none_to_revision_conflict() -> None:
    rule = _create("banned_word", "cure", platform="Amazon")
    repo = get_repository()
    repo.update_compliance_rule = lambda *args, **kwargs: None

    with pytest.raises(rules.RevisionConflictError):
        rules.update_rule(
            rule["id"],
            {"kind": "banned_word", "value": "treat", "platform": "Amazon", "expected_revision": 1},
        )


def test_active_ruleset_excludes_disabled_and_carries_version() -> None:
    _create("banned_word", "cure", platform="Amazon")
    _create("risky_word", "best", platform="Amazon")
    _create("banned_word", "treat", platform="Amazon", enabled=False)

    ruleset = rules.active_ruleset()

    assert ruleset["version"] == 3
    assert [rule["value"] for rule in ruleset["rules"]] == ["cure", "best"]
    assert all(rule["enabled"] for rule in ruleset["rules"])


# ---------- 场景 4：规则驱动词库与回退 ----------

def test_check_text_ruleset_orders_banned_before_risky() -> None:
    ruleset = {
        "version": 7,
        "rules": [
            _rule("risky_word", "best", platform="Amazon"),
            _rule("banned_word", "cure", platform="Amazon"),
            _rule("banned_word", "guaranteed", platform="Amazon"),
        ],
    }

    result = tools.check_text("Cure guaranteed, best seller!", "Amazon", ruleset)

    assert [hit["word"] for hit in result["hits"]] == ["cure", "guaranteed", "best"]
    assert [hit["level"] for hit in result["hits"]] == ["banned", "banned", "risky"]
    assert result["banned_hits"] == ["cure", "guaranteed"]
    assert result["risky_hits"] == ["best"]
    assert result["version"] == "7"
    assert result["checked"] == 3
    assert result["platform"] == "Amazon"


def test_check_text_rule_set_ignores_disabled_and_other_platforms() -> None:
    ruleset = {
        "version": 2,
        "rules": [
            _rule("banned_word", "cure", platform="Amazon", enabled=False),
            _rule("banned_word", "treat", platform="eBay"),
        ],
    }

    result = tools.check_text("cure only", "Amazon", ruleset)

    # 无适用规则 -> 回退 JSON（version 取自词库文件）
    assert result["version"] == "1.0"
    assert result["banned_hits"] == ["cure"]
    assert result["risky_hits"] == []


def test_check_text_empty_platform_uses_other_bucket() -> None:
    ruleset = {"version": 4, "rules": [_rule("banned_word", "miracle", platform="其他")]}

    result = tools.check_text("miracle result", "", ruleset)

    assert result["platform"] == "其他"
    assert result["version"] == "4"
    assert result["banned_hits"] == ["miracle"]


def test_check_text_reads_active_ruleset_when_not_passed() -> None:
    _create("banned_word", "cure", platform="Amazon")

    result = tools.check_text("cure", "Amazon")

    assert result["version"] == str(get_repository().get_rules_version())
    assert result["checked"] == 1
    assert result["banned_hits"] == ["cure"]


def test_certifications_ruleset_category_priority_and_dedupe() -> None:
    ruleset = {
        "version": 1,
        "rules": [
            _rule("certification", "FCC", market="美国", category="3C电子"),
            _rule("certification", "UL", market="美国", category="3C电子"),
            _rule("certification", "FCC", market="美国", category="3C电子"),
            _rule("certification", "FDA", market="美国"),
            _rule("certification", "CE", market="美国", enabled=False),
        ],
    }

    assert tools.certifications_for("美国", "3C电子", ruleset) == ["FCC", "UL"]
    # 类目无精确匹配 -> 取市场默认（category 为空）规则
    assert tools.certifications_for("美国", "家具家居", ruleset) == ["FDA"]
    assert tools.certifications_for("美国", None, ruleset) == ["FDA"]


def test_certifications_ruleset_market_containment_and_global_fallback() -> None:
    ruleset = {
        "version": 1,
        "rules": [
            _rule("certification", "FDA", market="美国"),
            _rule("certification", "CE", market="全球市场"),
            _rule("certification", "REACH", market="全球市场"),
        ],
    }

    # 包含匹配：市场 "美国市场" 命中规则市场 "美国"
    assert tools.certifications_for("美国市场", None, ruleset) == ["FDA"]
    # 无精确/包含匹配 -> 全球市场默认
    assert tools.certifications_for("巴西", None, ruleset) == ["CE", "REACH"]


def test_certifications_fall_back_to_json_and_default_chain() -> None:
    empty_ruleset = {"version": 0, "rules": [_rule("banned_word", "cure", platform="Amazon")]}

    assert tools.certifications_for("美国", "3C电子", empty_ruleset) == ["FCC", "UL", "电池运输"]
    # 未知市场回落全球市场 default（词库中该 default 为空 -> 兜底“按目标国确认”）
    assert tools.certifications_for("火星", None, empty_ruleset) == ["按目标国确认"]


def test_category_risks_ruleset_dedupe_and_json_fallback() -> None:
    ruleset = {
        "version": 1,
        "rules": [
            _rule("category_risk", "电池运输", category="3C电子"),
            _rule("category_risk", "电池运输", category="3C电子"),
            _rule("category_risk", "无线认证", category="3C电子", enabled=False),
        ],
    }

    assert tools.category_risks("3C电子", ruleset) == ["电池运输"]
    assert tools.category_risks("家具家居", ruleset) == ["甲醛释放", "承重标注", "木材检疫"]


# ---------- 场景 5：快照 rules_version 与旧结果不变 ----------

def test_snapshot_rules_version_roundtrip_on_both_repositories(tmp_path) -> None:
    results = []
    for repo in _repositories(tmp_path):
        task_id = repo.create_task()
        repo.add_compliance_snapshot(task_id, FULL_V1, [{"item": "旧快照"}])
        repo.add_compliance_snapshot(task_id, FULL_V1, [{"item": "新快照"}], rules_version=7)

        snapshots = repo.list_compliance_snapshots(task_id)

        assert [snapshot["rules_version"] for snapshot in snapshots] == [0, 7]
        assert snapshots[0]["rows"][0]["item"] == "旧快照"
        assert isinstance(snapshots[1]["rules_version"], int)
        results.append([snapshot["rules_version"] for snapshot in snapshots])

    assert results[0] == results[1] == [0, 7]


def test_write_compliance_snapshot_persists_rules_version() -> None:
    repo = get_repository()
    task_id = repo.create_task()

    pipeline.write_compliance_snapshot(task_id, rules_version=5)

    snapshot = repo.list_compliance_snapshots(task_id)[-1]
    assert snapshot["rules_version"] == 5
    # M28（C-TEST-ADAPT@1）：新任务默认 v2，write_compliance_snapshot 按任务版本选段集（四新段）
    assert set(snapshot["section_versions"]) == set(pipeline.snapshot_sections_for(2))
    assert all(isinstance(value, int) for value in snapshot["section_versions"].values())


def test_demo_pipeline_freezes_rules_version_in_snapshot(monkeypatch) -> None:
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    _create("banned_word", "cure", platform="Amazon")
    repo = get_repository()
    task_id = repo.create_task()
    repo.update_task(task_id, info=INFO)

    pipeline.run_demo_pipeline(task_id)

    snapshots = repo.list_compliance_snapshots(task_id)
    assert len(snapshots) == 1
    assert snapshots[0]["rules_version"] == 1
    frozen_rows = snapshots[0]["rows"]
    assert frozen_rows, "演示流水线应写入非空合规行快照"
    word_check = repo.get_task(task_id)["result"]["tool_trace"]["word_check"]
    assert word_check["version"] == "1"

    # 新增规则后，既有快照与既有报告不被追溯改写
    _create("banned_word", "treat", platform="Amazon")
    assert repo.get_rules_version() == 2
    assert len(repo.list_compliance_snapshots(task_id)) == 1
    assert snapshots[0]["rules_version"] == 1
    assert snapshots[0]["rows"] == frozen_rows


def test_recheck_uses_current_rules_version_in_new_snapshot(monkeypatch) -> None:
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    _create("banned_word", "cure", platform="Amazon")
    repo = get_repository()
    task_id = repo.create_task()
    repo.update_task(task_id, info=INFO)
    # M27：v2 recheck 前三段（product/insight/listing）齐备才能核验（C-REVIEW-RECHECK@1）
    repo.append_result(task_id, product="产品正文", insight="洞察正文", listing="cure 文案")
    repo.add_compliance_snapshot(task_id, FULL_V1, [{"item": "旧快照"}])
    before = repo.list_compliance_snapshots(task_id)

    result = recheck_compliance_business(task_id, demo=True)

    assert result["rows"]
    snapshots = repo.list_compliance_snapshots(task_id)
    assert len(snapshots) == len(before) + 1
    assert snapshots[-1]["rules_version"] == 1
    assert snapshots[0]["rules_version"] == 0
    assert snapshots[0]["rows"] == before[0]["rows"]


def test_run_pipeline_freezes_one_ruleset_for_listing_and_compliance(monkeypatch) -> None:
    _create("banned_word", "cure", platform="Amazon")
    repo = get_repository()
    task_id = repo.create_task()
    # M24a：断点重跑按旧四段前置表校验，种子任务显式降级 v1 保持被测语义
    repo.update_task(task_id, info=INFO, workflow_version=1)
    repo.append_result(task_id, insight="洞察正文")
    seen: list[tuple] = []

    def fake_check_text(text, platform="", ruleset=None):
        seen.append((text, platform, ruleset["version"]))
        return {
            "version": str(ruleset["version"]),
            "checked": 1,
            "platform": platform,
            "hits": [{"word": "cure", "level": "banned"}],
            "banned_hits": ["cure"],
            "risky_hits": [],
        }

    monkeypatch.setattr(pipeline, "localize_listing", lambda info, insight, cfg=None: "cure 文案")
    monkeypatch.setattr(pipeline.tools, "check_text", fake_check_text)
    monkeypatch.setattr(
        pipeline,
        "compliance_check",
        lambda info, listing, cfg=None, word_result=None: (
            [{"item": "词库命中", "risk_level": "红", "basis": "命中 cure", "action": "删除", "need_verify": "是"}],
            "raw",
        ),
    )
    monkeypatch.setattr(pipeline, "quality_check", lambda *args, **kwargs: "质检正文")

    pipeline.run_pipeline(task_id, INFO, from_stage="listing")

    # 生成链路：listing 段取一次规则集并复用给合规段，只查一次词库
    assert seen == [("cure 文案", "Amazon", 1)]
    snapshots = repo.list_compliance_snapshots(task_id)
    assert len(snapshots) == 1 and snapshots[0]["rules_version"] == 1
    task = repo.get_task(task_id)
    assert task["result"]["tool_trace"]["word_check"]["version"] == "1"
    assert task["result"]["compliance"][0]["item"] == "词库命中"

    # 仅重跑合规段：规则集与词表结果都在该段内现取一次
    pipeline.run_pipeline(task_id, INFO, from_stage="compliance")

    assert seen[-1] == ("cure 文案", "Amazon", 1)
    assert [snapshot["rules_version"] for snapshot in repo.list_compliance_snapshots(task_id)] == [1, 1]


# ---------- 场景 6：迁移与依据可追溯 ----------

def test_migration_creates_expected_rules_with_traceable_evidence(monkeypatch, capsys) -> None:
    output = _run_migration(monkeypatch, capsys)
    all_rules = rules.list_rules()

    # 数据源实测生成 243 条唯一规则（以实际生成为准，不写死旧值 244）
    assert "迁移完成：新增 243 条，已存在跳过 0 条；verified 31 条 / unverified 212 条" in output
    assert len(all_rules) == 243
    keys = {
        rules.duplicate_key(
            rule["kind"], rule["value"], rule["platform"], rule["market"], rule["category"]
        )
        for rule in all_rules
    }
    assert len(keys) == 243

    for rule in all_rules:
        # 每条规则都必须有来源名称，且不适用范围字段为 None
        assert rule["source"], rule["id"]
        assert rule["revision"] == 1 and rule["enabled"] is True
        if rule["kind"] in ("banned_word", "risky_word"):
            assert rule["platform"]
            assert rule["market"] is None and rule["category"] is None
        elif rule["kind"] == "certification":
            assert rule["market"]
            assert rule["platform"] is None
        else:
            assert rule["category"]
            assert rule["platform"] is None and rule["market"] is None

        if rule["verified"]:
            assert rule["source_url"] in VERIFIED_URLS
            assert rule["verified_at"] > 0
            if rule["kind"] == "certification":
                assert rule["source_url"] == VERIFIED_CERT_URL[rule["value"]]
            else:
                assert rule["kind"] == "category_risk"
                assert (rule["category"], rule["value"]) == ("3C电子", "无线认证")
                assert rule["source_url"] == FCC_URL
        else:
            # 未核实项：绝不留空来源、绝不留 URL、note 必须写明待核实原因
            assert rule["source_url"] == ""
            assert rule["note"].startswith("待核实：")

    unverified_lines = [line for line in output.splitlines() if line.startswith("unverified 清单：")]
    assert len(unverified_lines) == 212


def test_migration_is_idempotent(monkeypatch, capsys) -> None:
    first_output = _run_migration(monkeypatch, capsys)
    assert "新增 243 条，已存在跳过 0 条" in first_output
    version_after_first = get_repository().get_rules_version()

    second_output = _run_migration(monkeypatch, capsys)

    assert "新增 0 条，已存在跳过 243 条" in second_output
    assert "verified 31 条 / unverified 212 条" in second_output
    assert len(rules.list_rules()) == 243
    assert get_repository().get_rules_version() == version_after_first


def test_migration_preserves_manually_edited_rule(monkeypatch, capsys) -> None:
    manual = rules.create_rule(
        {
            "kind": "banned_word",
            "value": "cure",
            "platform": "Amazon",
            "source": "人工维护来源",
            "note": "人工备注：保留人工修改",
        }
    )

    output = _run_migration(monkeypatch, capsys)

    assert "新增 242 条，已存在跳过 1 条" in output
    kept = get_repository().get_compliance_rule(manual["id"])
    assert kept["source"] == "人工维护来源"
    assert kept["note"] == "人工备注：保留人工修改"
    assert kept["revision"] == 1
    assert len(rules.list_rules()) == 243