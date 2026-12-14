import asyncio
import logging
from datetime import datetime
from uuid import uuid4

from ..agents import market_research_agent
from ..domain.sales_forecast import BUSINESS_TZ
from .analysis import local_observations, report
from .collector import gather


KIND = 'internet_research'
ACTIVE = {'queued', 'running'}
COMPLETE = {'completed', 'partial'}
RUNNING = {}
LOGGER = logging.getLogger(__name__)


def now():
    return datetime.now(BUSINESS_TZ)


def read(store, owner, identifier):
    job = store.get(owner, KIND, identifier)
    if job and job['status'] in ACTIVE and (now() - datetime.fromisoformat(job['updated_at'])).total_seconds() > 180:
        job.update(status='failed', error='任务执行中断，可以重试', updated_at=now().isoformat())
        store.replace(owner, KIND, identifier, job)
    return job


def list_jobs(store, owner):
    result = []
    for job in sorted(store.list(owner, KIND), key=lambda item: item['created_at'], reverse=True)[:40]:
        task = read(store, owner, job['id']) if job['status'] in ACTIVE else job
        if task:
            result.append({key: value for key, value in task.items() if key != 'report'})
    return result


def start(repo, owner, scope, config):
    store = repo.selection
    current = list_jobs(store, owner)
    if any(job['status'] in ACTIVE for job in current) or len(RUNNING) >= 8:
        return None
    if len(current) >= 40:
        store.delete(owner, KIND, current[-1]['id'])
    timestamp = now().isoformat()
    job = {'id': uuid4().hex, 'created_at': timestamp, 'updated_at': timestamp, 'status': 'queued',
           'query': scope.model_dump(mode='json'), 'steps': [], 'sources': [], 'report': None, 'error': None}
    store.put(owner, KIND, job['id'], job)
    key = (owner, job['id'])
    runner = asyncio.create_task(run(repo, owner, job, scope, config))
    RUNNING[key] = runner
    runner.add_done_callback(lambda _task: RUNNING.pop(key, None))
    return job


async def run(repo, owner, job, scope, config):
    store = repo.selection
    identifier = job['id']

    def update(**data):
        current = store.get(owner, KIND, identifier)
        if not current or current['status'] == 'cancelled':
            raise asyncio.CancelledError
        job.update(**data, updated_at=now().isoformat())
        store.replace(owner, KIND, identifier, job)

    async def stage(code):
        update(status='running', steps=[*job['steps'], {'stage': code, 'at': now().isoformat()}])
        # Yield between persisted phases so cancellation and readers observe the latest real work.
        await asyncio.sleep(0)

    try:
        started = now()
        await stage('connect')
        await stage('search')
        products, links, sources = await gather(scope, started, lambda entries: update(sources=entries))
        update(sources=sources)
        if products:
            await stage('extract')
            await stage('competitors')
        await stage('demand')
        local, series = local_observations(repo, owner, scope, started.date())
        sources = [*sources, {'id': 'local', 'name': '当前账号市场观测', 'status': 'ok' if series else 'empty',
                              'message': '选定窗口内的已有导入记录', 'count': len(series)}]
        update(sources=sources)
        if not (products or links or series):
            update(status='failed', error='没有得到可用的数据，请查看各来源状态或更换条件。')
            return
        result = report(scope, started, sources, products, links, local, series)
        result.update(ai_status='unconfigured', advice=[])
        if config:
            await stage('advice')
            try:
                async with asyncio.timeout(75):
                    result['advice'] = await asyncio.to_thread(market_research_agent.analyze, result, config)
                result['ai_status'] = 'available' if result['advice'] else 'insufficient'
            except Exception:
                result['ai_status'] = 'unavailable'
        # Status refers to the evidence returned. Per-source and AI status remain separately visible.
        update(status='completed' if (products or links) and not any(s['status'] == 'failed' for s in sources) else 'partial', report=result)
        LOGGER.info('market research finished id=%s products=%d web_links=%d', identifier, len(products), len(links))
    except asyncio.CancelledError:
        return
    except Exception:
        LOGGER.exception('market research failed id=%s', identifier)
        update(status='failed', error='生成调研报告失败，请重试。')


def cancel(store, owner, job):
    if job['status'] not in ACTIVE:
        return job
    job.update(status='cancelled', updated_at=now().isoformat())
    store.replace(owner, KIND, job['id'], job)
    if task := RUNNING.get((owner, job['id'])):
        task.cancel()
    return job
