from datetime import datetime
from hashlib import sha256
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from ... import auth
from ...domain.sales_forecast import BUSINESS_TZ
from ...storage.manual_processing import ProcessingConflict, TargetUnavailable
from ...storage.repository import get_repository
from ._access import require_task, viewer
from .admin_v1 import _require_admin
from .errors import ApiError


router = APIRouter(tags=['manual-processing'])
PATH = '/api/v1/tasks/{task_id}/compliance/{row_key}/manual-processing'
PENDING = '待处理'


class ProcessingInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    expected_revision: int = Field(ge=0, strict=True)
    operation_id: UUID
    handler_id: str | None = Field(default=None, max_length=80)
    handler_name: str = Field(min_length=1, max_length=100)
    processing_time: AwareDatetime | None = None
    status: Literal['待处理', '处理中', '已处理', '需进一步复核']
    conclusion: str = Field(default='', max_length=2000)
    notes: str = Field(default='', max_length=8000)
    change_reason: str = Field(default='', max_length=500)


def _context(request, task_id):
    identity = viewer(request)
    repo = get_repository()
    if identity == 'admin':
        _require_admin(request)
        if repo.get_task(task_id) is None:
            raise ApiError('NOT_FOUND', '报告不存在', 404)
    else:
        require_task(request, task_id)
    return repo, identity


def _not_found():
    return ApiError('NOT_FOUND', '合规条目不存在', 404)


def _no_cache(response):
    response.headers['Cache-Control'] = 'private, no-store'


@router.get(PATH)
def current(task_id: str, row_key: str, request: Request, response: Response):
    repo, identity = _context(request, task_id)
    _no_cache(response)
    writable = identity in ('admin', 'user')
    versions = repo.manual_processing.history(task_id, row_key, limit=1) if writable else []
    active = any(row['row_key'] == row_key for row in repo.get_compliance_rows(task_id))
    if not active and not versions:
        raise _not_found()
    return {'current': versions[0] if versions else None, 'server_time': datetime.now(BUSINESS_TZ).isoformat(),
            'can_edit': writable and active, 'can_assign': identity == 'admin' and active,
            'can_backdate': identity == 'admin' and active}


@router.get(PATH + '/history')
def history(task_id: str, row_key: str, request: Request, response: Response,
            before: int | None = Query(default=None, ge=1)):
    repo, identity = _context(request, task_id)
    _no_cache(response)
    if identity not in ('admin', 'user'):
        raise ApiError('AUTH_REQUIRED', '请登录后查看人工处理历史', 401)
    if not any(row['row_key'] == row_key for row in repo.get_compliance_rows(task_id)) and not repo.manual_processing.history(task_id, row_key, limit=1):
        raise _not_found()
    versions = repo.manual_processing.history(task_id, row_key, before, limit=21)
    return {'versions': versions[:20], 'next_before': versions[19]['revision'] if len(versions) > 20 else None}


@router.put(PATH)
def save_record(task_id: str, row_key: str, payload: ProcessingInput, request: Request, response: Response):
    repo, identity = _context(request, task_id)
    _no_cache(response)
    actor = (auth.current_session(request) or {}).get('user') if identity in ('admin', 'user') else None
    if not actor:
        raise ApiError('AUTH_REQUIRED', '请登录后填写处理记录', 401)
    if payload.processing_time is not None and identity != 'admin':
        raise ApiError('FORBIDDEN', '补录历史时间需要管理员权限', 403)
    if payload.expected_revision and not payload.change_reason:
        raise ApiError('VALIDATION_ERROR', '编辑处理记录时请填写修改说明', 400)
    if payload.status in ('已处理', '需进一步复核') and not payload.conclusion:
        raise ApiError('VALIDATION_ERROR', '请填写本次处理的结论', 400)
    digest = sha256((actor['id'] + '\0' + payload.model_dump_json()).encode()).hexdigest()

    def build(previous, item):
        updated = datetime.now(BUSINESS_TZ)
        if payload.processing_time and payload.processing_time > updated:
            raise ApiError('VALIDATION_ERROR', '处理时间不能晚于服务器当前时间', 400)
        handler_id, handler_name = payload.handler_id, payload.handler_name
        if identity == 'admin' and handler_id:
            assigned = repo.get_user_by_id(handler_id)
            if not assigned or (assigned.get('status') or 'active') != 'active':
                raise ApiError('VALIDATION_ERROR', '请选择启用中的处理人账号', 400)
            handler_name = assigned['username']
        elif identity == 'user':
            if previous and previous['handler_id'] and previous['handler_id'] != actor['id']:
                if (handler_id, handler_name) != (previous['handler_id'], previous['handler_name']):
                    raise ApiError('FORBIDDEN', '管理员分配的处理人由管理员调整', 403)
            elif handler_id not in (None, actor['id']):
                raise ApiError('FORBIDDEN', '只有管理员可以分配其他处理人', 403)
            else:
                handler_id = actor['id'] if handler_name == actor['username'] else None
        submitted = updated.isoformat()
        processing_time = (payload.processing_time.astimezone(BUSINESS_TZ).isoformat() if payload.processing_time
                           else previous['processing_time'] if previous else submitted)
        return {'task_id': task_id, 'row_key': row_key, 'row_name': item, 'revision': payload.expected_revision + 1,
                'handler_id': handler_id, 'handler_name': handler_name, 'status': payload.status,
                'previous_status': previous['status'] if previous else PENDING, 'processing_time': processing_time,
                'submitted_at': submitted, 'created_at': previous['created_at'] if previous else submitted,
                'operator_id': actor['id'], 'operator_name': actor['username'], 'conclusion': payload.conclusion,
                'notes': payload.notes, 'change_reason': payload.change_reason}

    try:
        repo.manual_processing.save(task_id, row_key, str(payload.operation_id), digest, payload.expected_revision, build)
    except TargetUnavailable as exc:
        raise _not_found() from exc
    except ProcessingConflict as exc:
        raise ApiError('VERSION_CONFLICT', '已有更新的处理记录，请查看最新版本后再编辑', 409) from exc
    return current(task_id, row_key, request, response)


@router.get('/api/v1/admin/manual-processing/reports')
def recent_reports(request: Request, response: Response):
    _require_admin(request)
    _no_cache(response)
    return [{'id': row['id'], 'product': row['info']['product']} for row in get_repository().list_tasks(limit=40)]


@router.get('/api/v1/admin/manual-processing/reports/{task_id}')
def report_risks(task_id: str, request: Request, response: Response):
    _require_admin(request)
    _no_cache(response)
    repo = get_repository()
    task = repo.get_task(task_id)
    if task is None:
        raise ApiError('NOT_FOUND', '报告不存在', 404)
    rows = {row['row_key']: {'row_key': row['row_key'], 'item': row['item'], 'archived': False}
            for row in repo.get_compliance_rows(task_id)}
    for version in repo.manual_processing.recorded_rows(task_id):
        key = version['row_key']
        rows.setdefault(key, {'row_key': key, 'item': version['row_name'], 'archived': True})
        rows[key]['status'] = version['status']
    return {'product': (task.get('info') or {}).get('product') or '', 'rows': list(rows.values())}
