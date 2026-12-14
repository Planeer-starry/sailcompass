import asyncio
from typing import Literal

from fastapi import APIRouter, Request, Response

from ...agents import llm_config
from ...exporters.market_research import build_research_export
from ...exporters.product_selection import MIME
from ...market_research import jobs
from ...market_research.schema import ResearchInput
from ...storage.repository import get_repository
from ._sse import EventStreamResponse, format_event
from .errors import ApiError
from .product_selection_v1 import _owner


router = APIRouter(prefix='/api/v1/selection/research', tags=['market-research'])


def _job(store, owner, identifier):
    job = jobs.read(store, owner, identifier)
    if not job:
        raise ApiError('NOT_FOUND', '未找到该调研任务', 404)
    return job


def _start(repo, owner, scope, request):
    config = llm_config.resolve_capability_config(request)
    job = jobs.start(repo, owner, scope, config if llm_config.capability_ready(config, 'text') else None)
    if not job:
        raise ApiError('RESEARCH_BUSY', '已有调研正在执行，请等待完成或先取消。', 409)
    return job


@router.get('/jobs')
def history(request: Request):
    return jobs.list_jobs(get_repository().selection, _owner(request))


@router.post('/jobs', status_code=202)
async def start(scope: ResearchInput, request: Request):
    return _start(get_repository(), _owner(request), scope, request)


@router.get('/jobs/{identifier}')
def get_job(identifier: str, request: Request):
    return _job(get_repository().selection, _owner(request), identifier)


@router.get('/jobs/{identifier}/products/{product_id}')
def get_product(identifier: str, product_id: str, request: Request):
    job = _job(get_repository().selection, _owner(request), identifier)
    report = job['report'] or {}
    result = next((row for row in report.get('ranking', []) if row['id'] == product_id), None)
    if not result:
        raise ApiError('NOT_FOUND', '此调研任务中没有该商品', 404)
    return {**result, 'weights': report['weights'], 'advice': [row for row in report['advice'] if product_id in row['evidence']]}


@router.post('/jobs/{identifier}/cancel')
async def stop(identifier: str, request: Request):
    owner, store = _owner(request), get_repository().selection
    return jobs.cancel(store, owner, _job(store, owner, identifier))


@router.post('/jobs/{identifier}/retry', status_code=202)
async def retry(identifier: str, request: Request):
    owner, repo = _owner(request), get_repository()
    prior = _job(repo.selection, owner, identifier)
    if prior['status'] in jobs.ACTIVE:
        raise ApiError('RESEARCH_BUSY', '当前任务仍在运行。', 409)
    return _start(repo, owner, ResearchInput.model_validate(prior['query']), request)


@router.get('/jobs/{identifier}/events')
async def events(identifier: str, request: Request):
    owner, store = _owner(request), get_repository().selection
    _job(store, owner, identifier)

    async def stream():
        previous = None
        elapsed = 0
        while not await request.is_disconnected():
            job = jobs.read(store, owner, identifier)
            if not job:
                yield format_event('missing', {'message': '任务已不可用'})
                return
            if previous != job['updated_at']:
                previous = job['updated_at']
                yield format_event('job', {key: value for key, value in job.items() if key != 'report'})
            if job['status'] not in jobs.ACTIVE:
                return
            if elapsed >= 10:
                yield ': keepalive\n\n'
                elapsed = 0
            await asyncio.sleep(1)
            elapsed += 1

    return EventStreamResponse(stream())


@router.get('/jobs/{identifier}/export/{filetype}')
def export(identifier: str, filetype: Literal['pdf', 'docx'], request: Request):
    job = _job(get_repository().selection, _owner(request), identifier)
    if not job['report']:
        raise ApiError('RESEARCH_NOT_READY', '任务尚未生成可导出的报告', 409)
    output = build_research_export(job['report'], filetype)
    return Response(output, media_type=MIME[filetype], headers={
        'Content-Disposition': f'attachment; filename="SailCompass-market-research.{filetype}"',
        'Cache-Control': 'private, no-store',
    })
