"""证书核验路由（M15 第2轮）：识别 / 联网查询 / 人工复核。

合规底线：首版不接真实官方查询，未接入一律 match=unverified、validity=unknown，
绝不推断伪造；未查到记录也不得判为 mismatch。查询/复核记录按账号隔离。
"""
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import uuid4

import fitz
from fastapi import APIRouter, File, Request, Response, UploadFile

from ... import auth
from ...agents import llm_config
from ...agents.vision import recognize_certificate
from ...domain import certificates as cert
from ...imaging import MAX_UPLOAD_BYTES, ImageDecodeError, decode_image
from ...security import sniff_image_kind
from ...storage.repository import get_repository
from ._deps import demo_for
from .errors import ApiError
from .schemas import CertificateContextModel, CertificateReviewRequest, CertificateVerifyRequest

router = APIRouter()

PDF_MAGIC = b"%PDF"
MAX_PDF_PAGES = 10
BUSINESS_TZ = timezone(timedelta(hours=8))


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(float(ts or 0), tz=timezone.utc).astimezone(BUSINESS_TZ).isoformat()


def _now_iso() -> str:
    return datetime.now(tz=BUSINESS_TZ).isoformat()


def _validation(exc: cert.CertificateValidationError) -> ApiError:
    return ApiError("VALIDATION_ERROR", "证书字段不合法", 400, exc.details)


def _user_id(request: Request) -> str:
    """仅有效账号会话返回 user id；访客 / legacy / machine 返回空串。"""
    return auth.current_user_id(request) if auth.principal(request) in ("user", "admin") else ""


def _context_task(context, user_id: str) -> str:
    """校验可选报告上下文：存在且归属当前账号，否则 404（不泄露他人任务）。"""
    if context is None:
        return ""
    task_id = (context.task_id or "").strip()
    if not task_id or len(task_id) > 100:
        raise ApiError("VALIDATION_ERROR", "来源报告 ID 无效", 400, {"field": "context.task_id"})
    task = get_repository().get_task(task_id)
    if task is None:
        raise ApiError("NOT_FOUND", "来源报告不存在", 404)
    if user_id and (task.get("owner_id") or "") != user_id:
        raise ApiError("NOT_FOUND", "来源报告不存在", 404)
    return task_id


def _read_upload(file: Optional[UploadFile]) -> tuple[str, bytes]:
    """校验缺失/签名/大小，返回 (kind, raw)；签名与类型不符一律 415。"""
    if file is None:
        raise ApiError("VALIDATION_ERROR", "请选择要识别的证书文件", 400)
    head = file.file.read(8)
    file.file.seek(0)
    if not head:
        raise ApiError("VALIDATION_ERROR", "请选择要识别的证书文件", 400)
    if head.startswith(PDF_MAGIC):
        kind = "pdf"
    else:
        image_kind = sniff_image_kind(head)
        if image_kind is None:
            raise ApiError("UNSUPPORTED_MEDIA_TYPE", "只支持 JPG / PNG / PDF", 415)
        kind = image_kind
    raw = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ApiError("PAYLOAD_TOO_LARGE", "文件超过 20MiB，请压缩后重试", 413)
    return kind, raw


def _to_image(kind: str, raw: bytes) -> tuple[bytes, str]:
    """把上传件转成可送识图的图片字节；PDF 校验加密/页数并渲染首页。"""
    if kind == "pdf":
        try:
            doc = fitz.open(stream=raw, filetype="pdf")
        except Exception as exc:
            raise ApiError("PDF_INVALID", "PDF 文件损坏或无法解析", 400) from exc
        try:
            if getattr(doc, "needs_pass", False) or getattr(doc, "is_encrypted", False):
                raise ApiError("PDF_ENCRYPTED", "PDF 已加密，请先解除密码后再上传", 400)
            pages = int(doc.page_count or 0)
            if pages == 0:
                raise ApiError("PDF_INVALID", "PDF 没有可读页面", 400)
            if pages > MAX_PDF_PAGES:
                raise ApiError("PDF_TOO_MANY_PAGES", f"PDF 超过 {MAX_PDF_PAGES} 页，请拆分后上传", 400)
            page = doc.load_page(0)
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            return pix.tobytes("png"), "image/png"
        finally:
            # 上传件只在内存中处理，渲染后立即释放 PDF 句柄，不写盘、不落日志
            doc.close()
    try:
        return decode_image(raw), "image/jpeg"
    except ImageDecodeError as exc:
        raise ApiError("VALIDATION_ERROR", "图片损坏或无法解码，请重新拍摄", 400) from exc


@router.post("/api/v1/certificates/recognize")
def recognize_certificate_v1(request: Request, file: Optional[UploadFile] = File(None)):
    """识别证书证面字段：按账号选识图配置，演示模式返回清楚标记的示例。"""
    kind, raw = _read_upload(file)
    image_bytes, mime = _to_image(kind, raw)

    cfg = llm_config.resolve_capability_config(request)
    if demo_for(request, cfg, "vision"):
        return cert.demo_recognition()
    try:
        result = recognize_certificate(image_bytes, mime, cfg=cfg)
    except RuntimeError as exc:
        raise ApiError("VISION_UNAVAILABLE", str(exc), 503) from exc
    except Exception as exc:
        raise ApiError("CERTIFICATE_RECOGNIZE_FAILED", "证书识别失败，请稍后重试", 500) from exc
    if result.get("error"):
        raise ApiError("CERTIFICATE_RECOGNIZE_FAILED", str(result["error"]), 500)
    return cert.normalize_recognition(result, demo=False)


@router.post("/api/v1/certificates/verify")
def verify_certificate_v1(req: CertificateVerifyRequest, request: Request):
    """联网查询：M19 探测确认 FCC 自动查询被反爬拦截，本版统一 unverified + unknown 并给官方人工入口。"""
    try:
        fields = cert.normalize_certificate(req.certificate.model_dump(), require_number=True)
    except cert.CertificateValidationError as exc:
        raise _validation(exc) from exc

    user_id = _user_id(request)
    context_id = _context_task(req.context, user_id)
    sources = cert.official_sources(fields["scheme"])

    if not user_id:
        return {
            "id": None,
            "match": "unverified",
            "validity": "unknown",
            "checked_at": _now_iso(),
            "summary": cert.unverified_summary(fields["scheme"]),
            "record": None,
            "sources": sources,
            "demo": True,
        }

    # M19 探测：FCC 官方接口被 Akamai 反爬 403，query_official 仍返回 None，
    # 绝不推断伪造，也不编造查询结果，只给官方人工核验入口。
    official = cert.query_official(fields["scheme"], fields)
    if official is not None:  # pragma: no cover - 未来接入真实来源时启用
        return official

    record = get_repository().save_certificate_lookup(
        "cert-" + uuid4().hex[:16],
        user_id,
        fields["scheme"],
        fields["number"],
        "unverified",
        "unknown",
        _now_iso(),
        cert.unverified_summary(fields["scheme"]),
        None,
        sources,
        False,
        context_id,
    )
    return {
        "id": record["id"],
        "match": record["match"],
        "validity": record["validity"],
        "checked_at": record["checked_at"],
        "summary": record["summary"],
        "record": None,
        "sources": sources,
        "demo": False,
    }


@router.post("/api/v1/certificates/reviews", status_code=201)
def create_certificate_review(req: CertificateReviewRequest, request: Request):
    """保存人工复核记录：校验字段、来源链接与 lookup_id 归属，按账号隔离。"""
    user_id = _user_id(request)
    if not user_id:
        raise ApiError("UNAUTHORIZED", "请先登录普通账号", 401)

    try:
        fields = cert.normalize_certificate(req.certificate.model_dump())
        if not fields["number"] and not fields["holder"]:
            raise cert.CertificateValidationError({"certificate.number": "请至少填写编号或持有人"})
        outcome = cert.normalize_outcome(req.outcome)
        checked = cert.normalize_checked_fields(req.checked_fields)
        source_url = cert.validate_source_url(req.source_url)
        note = cert.validate_note(req.note)
        if not source_url and not note:
            raise cert.CertificateValidationError({"source_url": "请填写 HTTPS 依据链接或复核说明"})
    except cert.CertificateValidationError as exc:
        raise _validation(exc) from exc

    context_id = _context_task(req.context, user_id)
    lookup_id = (req.lookup_id or "").strip()
    if lookup_id:
        lookup = get_repository().get_certificate_lookup(user_id, lookup_id)
        if not lookup:
            raise ApiError("NOT_FOUND", "查询记录不存在", 404)
        if (lookup["context_task_id"] != context_id or lookup["number"] != fields["number"]
                or lookup["scheme"] != fields["scheme"]):
            raise ApiError("VALIDATION_ERROR", "查询与复核的商品项目或证书不一致，请重新查询", 400)

    record = get_repository().create_certificate_review(
        "rev-" + uuid4().hex[:16],
        user_id,
        lookup_id,
        outcome,
        checked,
        source_url,
        note,
        fields,
        context_id,
    )
    return {"id": record["id"], "created_at": _iso(record["created_at"])}


@router.get("/api/v1/certificates/history")
def certificate_history(request: Request, response: Response, task_id: Optional[str] = None):
    """按账号或来源报告读取最近 50 条查询及 50 条人工复核，不合并两种结论。"""
    user_id = _user_id(request)
    if not user_id:
        raise ApiError("UNAUTHORIZED", "请登录后查看证书档案", 401)
    context_id = "" if task_id is None else _context_task(CertificateContextModel(task_id=task_id), user_id)
    response.headers["Cache-Control"] = "private, no-store"
    history = get_repository().certificate_history(user_id, context_id)
    for records in history.values():
        for record in records:
            record.pop("user_id", None)
            record["created_at"] = _iso(record["created_at"])
    return history
