"""M24c 合规扫描域层：扫描状态机、抓取/LLM 提取注入点、Check 投影与 apply 事务。

红线（R2）：官方源抓取失败不得被记录为「确认没有变化」——失败源不写快照、
不产生 change、不产生候选，warnings 非空；LLM 提取不可用同样保留待复核状态
（不写快照，下次扫描可重试）。failed 终态仅在 repo 写入异常时使用。
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable
from uuid import uuid4

from ..compliance_sources import COMPLIANCE_SOURCES

FetchFn = Callable[[str], tuple[str, str]]
ExtractFn = Callable[[str, dict], "dict | None"]

# manifest 清单随镜像发布；T3 会为条目补 id 字段（= 技能目录名）
_MANIFEST_PATH = Path(__file__).resolve().parents[1] / "skills_manifest.json"

# 送入 LLM 的正文截断上限，避免超长页面拖垮提取
_EXTRACT_BODY_LIMIT = 12000

_IN_PROGRESS_STATUSES = ("queued", "running")


# ---- 错误类（域层定义，API 层映射状态码） ----

class ComplianceWatchError(Exception):
    """合规扫描域层错误基类。"""


class ScanNotFoundError(ComplianceWatchError):
    """scan id 不存在（API 404 SCAN_NOT_FOUND）。"""


class ScanNotCompletedError(ComplianceWatchError):
    """scan 未到达 succeeded 终态（API 409 SCAN_NOT_COMPLETED）。"""


class ApplyValidationError(ComplianceWatchError):
    """updates 结构非法（API 400 VALIDATION_ERROR）。"""


class CandidateNotFoundError(ComplianceWatchError):
    """候选不存在或不属于该 scan（API 404 CANDIDATE_NOT_FOUND）。"""


class CandidateNotReadyError(ComplianceWatchError):
    """候选状态不是 ready（API 409 CANDIDATE_NOT_READY）。"""


class LifecycleRevisionConflictError(ComplianceWatchError):
    """expected_revision 与当前 lifecycle revision 不一致（API 409）。"""


class SkillDisabledError(ComplianceWatchError):
    """目标 Skill 已停用（API 409 SKILL_DISABLED）。"""


# ---- 默认抓取与提取实现 ----

def default_fetch(url: str) -> tuple[str, str]:
    """默认抓取：复用 security_net.safe_fetch_page（默认参数，仅 HTTPS）。

    safe_fetch_page 返回 (最终URL, HTML文本)，此处适配为合同形状
    (text, content_type)：text 位必须是页面正文，content_type 位取
    "text/html"（safe_fetch_page 内部已校验仅放行 html/xhtml/plain 文本页）。
    任何不合规或失败都由 UnsafePageError / UnsafeDownloadError 抛出，
    由 _execute 统一收敛为 warning。
    """
    from ..security_net import safe_fetch_page

    _final_url, text = safe_fetch_page(url)
    return text, "text/html"


def _parse_llm_json(raw: str) -> dict | None:
    """从模型输出中截取首个完整 JSON 对象；解析失败返回 None。"""
    if not raw:
        return None
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(raw[start : end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def default_extract(text: str, source: dict) -> dict | None:
    """默认提取：调用现有文本模型客户端，未配置或任何失败返回 None。

    参考 brand_operations_v1 的单次请求先例：cfg=None 时 call_llm_messages
    走平台 .env 配置（API_BASE_URL / API_KEY / MODEL），未配置即抛错。
    """
    try:
        from ..agents.client import call_llm_messages

        system = "你是合规情报提取助手。只输出一个 JSON 对象，不要输出其他文字。"
        user = (
            f"以下是官方监管页面正文（来源：{source.get('title') or ''}，"
            f"市场：{source.get('market') or ''}）。请提取本次公告的标题、"
            "摘要（不超过 200 字）、市场代码（如 EU/US/CN，无法判断用空字符串）、"
            "生效日期（ISO 格式 YYYY-MM-DD，无法确定用 null）。"
            '输出 JSON：{"title": ..., "summary": ..., "market": ..., "effective_date": ...}\n\n'
            "正文：\n" + text[:_EXTRACT_BODY_LIMIT]
        )
        raw = call_llm_messages(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.2,
        )
        data = _parse_llm_json(raw)
        if data is None:
            return None
        title = str(data.get("title") or "").strip()
        summary = str(data.get("summary") or "").strip()
        if not title or not summary:
            return None
        market = str(data.get("market") or "").strip() or str(source.get("market") or "")
        effective = data.get("effective_date")
        effective_date: str | None = None
        if isinstance(effective, str) and effective.strip():
            try:
                date.fromisoformat(effective.strip())
                effective_date = effective.strip()
            except ValueError:
                effective_date = None
        return {"title": title, "summary": summary, "market": market, "effective_date": effective_date}
    except Exception:
        return None


# ---- manifest 与候选匹配辅助 ----

def _load_manifest_skills() -> list[dict]:
    """读取静态 Skill 清单条目；清单不可用时降级为空（project 侧无匹配）。"""
    try:
        with _MANIFEST_PATH.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    skills = data.get("skills") if isinstance(data, dict) else None
    if not isinstance(skills, list):
        return []
    return [entry for entry in skills if isinstance(entry, dict)]


def _match_skills(keywords: list, manifest_skills: list[dict], import_rows: list[dict]) -> list[tuple[str, str, str]]:
    """关键字匹配候选 Skill：返回 [(scope, skill_id, name), ...]。

    匹配规则：skill 的 id 或 name 含任一关键字（大小写不敏感）；project 取
    manifest 条目（id 缺失时降级 name），import 取当前所有导入行；
    同 (scope, skill_id) 只命中一次。
    """
    normalized = [str(k).casefold() for k in keywords if str(k).strip()]
    hits: list[tuple[str, str, str]] = []
    if not normalized:
        return hits
    seen: set[tuple[str, str]] = set()
    for entry in manifest_skills:
        skill_id = str(entry.get("id") or entry.get("name") or "").strip()
        if not skill_id:
            continue
        key = ("project", skill_id)
        if key in seen:
            continue
        name = str(entry.get("name") or skill_id)
        haystack = f"{skill_id} {name}".casefold()
        if any(token in haystack for token in normalized):
            seen.add(key)
            hits.append(("project", skill_id, name))
    for row in import_rows:
        skill_id = str(row.get("id") or "").strip()
        if not skill_id:
            continue
        key = ("import", skill_id)
        if key in seen:
            continue
        name = str(row.get("name") or "")
        haystack = f"{skill_id} {name}".casefold()
        if any(token in haystack for token in normalized):
            seen.add(key)
            hits.append(("import", skill_id, name or skill_id))
    return hits


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _body_hash(text: str) -> str:
    """正文规范化（折叠空白）后的 sha256，区分排版抖动与实质内容变化。"""
    return _sha256(" ".join(text.split()))


# ---- Check 投影 ----

def _format_checked_at(checked_at) -> str | None:
    """终态 UTC 时间戳投影为 ISO 8601 "…Z"；queued/running 为 None。"""
    if not checked_at:
        return None
    return datetime.fromtimestamp(float(checked_at), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _candidate_name(repo, row: dict, manifest_by_id: dict) -> str:
    """候选投影的 name：project 取 manifest，import 取导入行；缺失兜底 skill_id。"""
    skill_id = str(row.get("skill_id") or "")
    if row.get("scope") == "project":
        return manifest_by_id.get(skill_id, skill_id)
    imported = repo.get_skill_import(skill_id)
    if imported:
        return str(imported.get("name") or skill_id)
    return skill_id


def build_check_payload(repo, scan_row: dict) -> dict:
    """完整 Check dict：scan 行 + 该 scan 的 change / 候选投影。

    候选 status 投影规则：DB 为 applied → "applied"；DB 为 ready/review_required
    且候选 revision 与当前 lifecycle revision（无行按 1）不一致 → "stale"
    （仅投影层改写，DB 不写）；否则原值。
    """
    scan_id = str(scan_row.get("id") or "")
    try:
        warnings = json.loads(scan_row.get("warnings_json") or "[]")
    except ValueError:
        warnings = []
    if not isinstance(warnings, list):
        warnings = []

    changes = []
    for row in repo.list_compliance_changes(scan_id):
        try:
            sources = json.loads(row.get("sources_json") or "[]")
        except ValueError:
            sources = []
        changes.append(
            {
                "id": row.get("id"),
                "kind": row.get("kind"),
                "title": row.get("title"),
                "summary": row.get("summary"),
                "market": row.get("market"),
                "effective_date": row.get("effective_date"),
                "sources": sources,
            }
        )

    manifest_by_id = {
        str(entry.get("id") or entry.get("name") or ""): str(entry.get("name") or entry.get("id") or "")
        for entry in _load_manifest_skills()
    }
    skills = []
    for row in repo.list_skill_update_candidates(scan_id):
        status = str(row.get("status") or "")
        if status in ("ready", "review_required"):
            lifecycle = repo.get_skill_lifecycle(str(row.get("skill_id")), str(row.get("scope")))
            current_revision = int(lifecycle["revision"]) if lifecycle else 1
            if int(row.get("revision") or 0) != current_revision:
                status = "stale"
        try:
            change_ids = json.loads(row.get("change_ids_json") or "[]")
        except ValueError:
            change_ids = []
        skills.append(
            {
                "skill_id": row.get("skill_id"),
                "name": _candidate_name(repo, row, manifest_by_id),
                "revision": row.get("revision"),
                "summary": row.get("summary"),
                "change_ids": change_ids,
                "status": status,
            }
        )

    return {
        "id": scan_id,
        "status": scan_row.get("status"),
        "checked_at": _format_checked_at(scan_row.get("checked_at")),
        "warnings": warnings,
        "changes": changes,
        "skills": skills,
    }


# ---- 扫描状态机 ----

class ScanManager:
    """进程内扫描状态机：queued → running → succeeded/failed，线程池单 worker。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="compliance-scan")
        self._fetcher: FetchFn = default_fetch
        self._extractor: ExtractFn = default_extract

    # -- 注入点 --

    def set_injectables(self, fetcher: FetchFn | None = None, extractor: ExtractFn | None = None) -> None:
        """全局注入抓取/提取实现；None 表示恢复真实实现（测试隔离用）。"""
        with self._lock:
            self._fetcher = fetcher if fetcher is not None else default_fetch
            self._extractor = extractor if extractor is not None else default_extract

    def shutdown(self) -> None:
        """放弃未开始的任务，不等待进行中任务（reset 时由新实例接管）。"""
        self._executor.shutdown(wait=False)

    # -- 启动 --

    def start_scan(self, repo) -> dict:
        """同项目仅一个进行中 scan：存在 queued/running 即复用；否则创建并提交后台执行。"""
        with self._lock:
            for scan in repo.list_compliance_scans():
                if scan.get("status") in _IN_PROGRESS_STATUSES:
                    return scan
            scan_id = "scan-" + uuid4().hex[:16]
            scan = repo.create_compliance_scan(scan_id, "queued", time.time())
            fetcher, extractor = self._fetcher, self._extractor
        self._executor.submit(self._execute, repo, scan_id, fetcher, extractor)
        return scan

    # -- 执行 --

    def _execute(self, repo, scan_id: str, fetcher: FetchFn, extractor: ExtractFn) -> None:
        """queued→running→succeeded/failed；终态写 checked_at=now。

        repo 写入异常 → failed + "<scan_id>: repository error"；抓取/提取异常
        收敛为源级 warning，不冒泡。
        """
        warnings: list[str] = []
        try:
            repo.update_compliance_scan(scan_id, status="running")
            for source in COMPLIANCE_SOURCES:
                warnings.extend(self._process_source(repo, scan_id, source, fetcher, extractor))
            repo.update_compliance_scan(
                scan_id,
                status="succeeded",
                checked_at=time.time(),
                warnings_json=json.dumps(warnings, ensure_ascii=False),
            )
        except Exception:
            # failed 写入自身再失败则无能为力，静默保持 running（尽力而为）
            try:
                repo.update_compliance_scan(
                    scan_id,
                    status="failed",
                    checked_at=time.time(),
                    warnings_json=json.dumps(warnings + [f"{scan_id}: repository error"], ensure_ascii=False),
                )
            except Exception:
                pass

    def _process_source(self, repo, scan_id: str, source: dict, fetcher: FetchFn, extractor: ExtractFn) -> list[str]:
        """逐源处理；返回该源追加的 warnings。

        - fetch 失败（红线）：warning，不写快照、不产生 change / 候选；
        - 首扫（无快照行）：写快照建基线，不产生 change、warnings 不加；
        - 哈希相同：无变化；
        - 哈希变化 + 提取 None：warning 且不写快照（保留旧快照可重试）；
        - 提取成功：create change + 写快照 + 按关键字命中生成 ready 候选。
        """
        try:
            text, _content_type = fetcher(source["url"])
        except Exception:
            return [f"{source['id']}: fetch failed (official source unavailable)"]
        if not str(text or "").strip():
            return [f"{source['id']}: fetch failed (official source unavailable)"]

        now = time.time()
        content_hash = _sha256(text)
        snapshot = repo.get_skill_source_snapshot(source["url"])
        if snapshot is None:
            repo.upsert_skill_source_snapshot(source["url"], content_hash, _body_hash(text), now)
            return []
        if snapshot.get("content_hash") == content_hash:
            return []

        extraction = extractor(text, source)
        if extraction is None:
            return [f"{source['id']}: llm unavailable, requires review"]

        sources_json = json.dumps(
            [{"title": source.get("title", ""), "url": source.get("url", "")}], ensure_ascii=False
        )
        change = repo.create_compliance_change(
            "change-" + uuid4().hex[:16],
            scan_id,
            str(source.get("kind") or ""),
            str(extraction.get("title") or ""),
            str(extraction.get("summary") or ""),
            str(extraction.get("market") or ""),
            extraction.get("effective_date"),
            sources_json,
            now,
        )
        repo.upsert_skill_source_snapshot(source["url"], content_hash, _body_hash(text), now)

        matches = _match_skills(
            source.get("skill_keywords") or [], _load_manifest_skills(), repo.list_all_skill_imports()
        )
        for scope, skill_id, _name in matches:
            lifecycle = repo.get_skill_lifecycle(skill_id, scope)
            revision = int(lifecycle["revision"]) if lifecycle else 1
            repo.create_skill_update_candidate(
                "cand-" + uuid4().hex[:16],
                scan_id,
                skill_id,
                scope,
                revision,
                str(extraction.get("summary") or ""),
                json.dumps([change["id"]], ensure_ascii=False),
                "ready",
                str(extraction.get("summary") or ""),
                now,
            )
        return []

    # -- apply --

    def apply_updates(self, repo, scan_id: str, updates: list[dict], operator_id: str) -> tuple[dict, int]:
        """先全量校验后写入；返回 (check_payload, http_status)。成功与幂等均为 200。"""
        scan = repo.get_compliance_scan(scan_id)
        if scan is None:
            raise ScanNotFoundError(scan_id)
        if scan.get("status") != "succeeded":
            raise ScanNotCompletedError(scan_id)
        _validate_updates(updates)

        key = ",".join(sorted(str(u["skill_id"]) for u in updates))
        try:
            applied_keys = json.loads(scan.get("applied_keys_json") or "[]")
        except ValueError:
            applied_keys = []
        if key in applied_keys:
            return build_check_payload(repo, repo.get_compliance_scan(scan_id)), 200

        # 全量校验：任一失败抛错，发生在任何写入之前
        candidates_by_skill: dict[str, list[dict]] = {}
        for row in repo.list_skill_update_candidates(scan_id):
            candidates_by_skill.setdefault(str(row.get("skill_id")), []).append(row)
        plan: list[tuple[dict, dict | None, int]] = []
        planned: set[str] = set()
        for item in updates:
            skill_id = str(item["skill_id"])
            if skill_id in planned:
                continue
            rows = candidates_by_skill.get(skill_id, [])
            if not rows:
                raise CandidateNotFoundError(skill_id)
            ready = [row for row in rows if row.get("status") == "ready"]
            candidate = ready[0] if ready else rows[0]
            if candidate.get("scan_id") != scan_id:
                raise CandidateNotFoundError(skill_id)
            if candidate.get("status") != "ready":
                raise CandidateNotReadyError(skill_id)
            scope = str(candidate.get("scope") or "")
            lifecycle = repo.get_skill_lifecycle(skill_id, scope)
            current_revision = int(lifecycle["revision"]) if lifecycle else 1
            if current_revision != int(item["expected_revision"]):
                raise LifecycleRevisionConflictError(skill_id)
            if lifecycle and not lifecycle.get("enabled"):
                raise SkillDisabledError(skill_id)
            planned.add(skill_id)
            plan.append((candidate, lifecycle, current_revision))

        # 先算后写：固定顺序 lifecycle → candidate → audit → scan keys，异常直接冒泡
        now = time.time()
        changes_by_id = {str(row.get("id")): row for row in repo.list_compliance_changes(scan_id)}
        for candidate, lifecycle, current_revision in plan:
            skill_id = str(candidate.get("skill_id"))
            scope = str(candidate.get("scope") or "")
            old_content = ""
            if scope == "import":
                imported = repo.get_skill_import(skill_id)
                old_content = str((imported or {}).get("content") or "")
                patch = str(candidate.get("proposed_patch") or "")
                new_content = old_content + "\n\n<!-- compliance-update " + scan_id + " -->\n" + patch
                repo.update_skill_import_content(skill_id, new_content)
            new_revision = current_revision + 1
            repo.upsert_skill_lifecycle(
                skill_id,
                scope,
                owner_id=str((lifecycle or {}).get("owner_id") or ""),
                enabled=bool((lifecycle or {}).get("enabled", True)),
                revision=new_revision,
                updated_at=now,
            )
            repo.update_skill_update_candidate(
                str(candidate.get("id")), status="applied", applied_at=now, applied_by=str(operator_id or "")
            )
            repo.create_skill_update_audit(
                "audit-" + uuid4().hex[:16],
                scan_id,
                str(candidate.get("id")),
                skill_id,
                scope,
                current_revision,
                new_revision,
                old_content,
                str(operator_id or ""),
                json.dumps(_merge_change_sources(changes_by_id, candidate), ensure_ascii=False),
                now,
            )
        repo.update_compliance_scan(scan_id, applied_keys_json=json.dumps(applied_keys + [key], ensure_ascii=False))
        return build_check_payload(repo, repo.get_compliance_scan(scan_id)), 200


def _validate_updates(updates) -> None:
    """updates 必须是非空列表，每项含非空字符串 skill_id 与整型 expected_revision。"""
    if not isinstance(updates, list) or not updates:
        raise ApplyValidationError("updates 不能为空")
    for item in updates:
        if not isinstance(item, dict):
            raise ApplyValidationError("updates 元素必须是对象")
        skill_id = item.get("skill_id")
        if not isinstance(skill_id, str) or not skill_id.strip():
            raise ApplyValidationError("updates 元素缺少合法 skill_id")
        expected = item.get("expected_revision")
        if isinstance(expected, bool) or not isinstance(expected, int):
            raise ApplyValidationError("updates 元素缺少合法 expected_revision")


def _merge_change_sources(changes_by_id: dict, candidate: dict) -> list[dict]:
    """合并候选关联 change 的官方来源（按 url 去重），供审计记录。"""
    try:
        change_ids = json.loads(candidate.get("change_ids_json") or "[]")
    except ValueError:
        change_ids = []
    merged: list[dict] = []
    seen: set[str] = set()
    for change_id in change_ids:
        row = changes_by_id.get(str(change_id))
        if not row:
            continue
        try:
            sources = json.loads(row.get("sources_json") or "[]")
        except ValueError:
            sources = []
        for src in sources:
            if not isinstance(src, dict):
                continue
            url = str(src.get("url") or "")
            if not url or url in seen:
                continue
            seen.add(url)
            merged.append({"title": str(src.get("title") or ""), "url": url})
    return merged


# ---- 模块级单例 ----

_scan_manager: ScanManager | None = None
_scan_manager_lock = threading.Lock()


def get_scan_manager() -> ScanManager:
    """模块级单例状态机。"""
    global _scan_manager
    with _scan_manager_lock:
        if _scan_manager is None:
            _scan_manager = ScanManager()
        return _scan_manager


def reset_scan_manager() -> None:
    """重建单例（测试隔离用）：同时清空注入并停用旧实例的 worker 池。"""
    global _scan_manager
    with _scan_manager_lock:
        old = _scan_manager
        _scan_manager = ScanManager()
    if old is not None:
        old.shutdown()