"""Authenticated research observations, opportunity ranking, and the selection pool."""
import logging
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request, Response

from ... import auth
from ...agents import llm_config, selection_agent
from ...domain import product_selection as domain
from ...domain import selection_calculations as calculations
from ...domain import warehouse_risk
from ...domain.sales_forecast import BUSINESS_TZ
from ...exporters.product_selection import MIME, build_selection_export
from ...storage.repository import get_repository
from ._access import viewer
from .errors import ApiError
from .projects_v1 import _project, _same_product, _save

router = APIRouter(prefix="/api/v1/selection", tags=["selection"])
LOGGER = logging.getLogger(__name__)


def _now():
    return datetime.now(BUSINESS_TZ)


def _owner(request):
    if viewer(request) in ("admin", "user"):
        owner = auth.current_user_id(request)
        if owner:
            return owner
    raise ApiError("AUTH_REQUIRED", "请登录后使用选品工作台", 401)


def _metadata(batch):
    dates = [row["day"] for row in batch["rows"]]
    return {key: value for key, value in batch.items() if key != "rows"} | {
        "count": len(dates), "from": min(dates), "to": max(dates),
    }


def _find(owner, query):
    repo = get_repository()
    try:
        result = domain.opportunities(query, repo.selection.list(owner, "dataset"), repo.warehouse.list(owner), _now().date())
    except domain.SelectionInputError as exc:
        raise ApiError("VALIDATION_ERROR", str(exc), 400) from exc
    if query.id and not result["items"]:
        raise ApiError("NOT_FOUND", "此条件下找不到选品机会", 404)
    return result


@router.post("/opportunities/query")
def list_opportunities(query: domain.OpportunityQuery, request: Request):
    return _find(_owner(request), query)


@router.get("/datasets")
def list_datasets(request: Request):
    owner = _owner(request)
    batches = get_repository().selection.list(owner, "dataset")
    return [_metadata(batch) for batch in sorted(batches, key=lambda item: item["imported_at"], reverse=True)]


@router.post("/datasets", status_code=201)
def save_dataset(payload: domain.Dataset, request: Request):
    owner = _owner(request)
    now = _now()
    try:
        batch = domain.prepare_dataset(payload, now.date(), now.isoformat())
    except domain.SelectionInputError as exc:
        raise ApiError("VALIDATION_ERROR", str(exc), 400) from exc
    get_repository().selection.put(owner, "dataset", batch["id"], batch)
    LOGGER.info("selection.dataset.saved id=%s rows=%d", batch["id"], len(batch["rows"]))
    return _metadata(batch)


@router.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: str, request: Request):
    owner = _owner(request)
    if not get_repository().selection.delete(owner, "dataset", dataset_id):
        raise ApiError("NOT_FOUND", "数据集不存在", 404)
    LOGGER.info("selection.dataset.removed id=%s", dataset_id)


@router.get("/pool")
def list_pool(request: Request):
    owner = _owner(request)
    return sorted(get_repository().selection.list(owner, "pool"), key=lambda item: item["saved_at"], reverse=True)


@router.get('/pool/monitor')
def monitor_pool(request: Request):
    owner = _owner(request)
    repo = get_repository()
    entries = repo.selection.list(owner, 'pool')
    datasets = repo.selection.list(owner, 'dataset')
    warehouse = repo.warehouse.list(owner)
    today = _now().date()
    grouped = {}
    reports = []
    for entry in entries:
        query = domain.OpportunityQuery(**{**entry['query'], 'id': '', 'query': '', 'category': ''})
        key = domain.fingerprint(query.model_dump())
        if key not in grouped:
            grouped[key] = {item['id']: item for item in domain.opportunities(query, datasets, warehouse, today)['items']}
        item = grouped[key].get(entry['id'])
        before = entry['opportunity']
        status, delta = 'no_current_data', None
        if item:
            status = 'updated' if item['observed_at'] > before['observed_at'] else 'same_date'
            source, previous = item['series'][0], before['series'][0]
            comparable = all(source[key] == previous[key] for key in ('kind', 'source', 'source_url', 'method'))
            if comparable and status == 'updated' and item['score'] is not None and before['score'] is not None:
                delta = round(item['score'] - before['score'], 1)
        reports.append({'id': entry['id'], 'status': status, 'score_change': delta,
                        'observed_at': item['observed_at'] if item else None})
    return reports


@router.put("/pool")
def save_to_pool(payload: domain.PoolRequest, request: Request):
    owner = _owner(request)
    store = get_repository().selection
    existing = store.get(owner, "pool", payload.id)
    if existing:
        return existing
    opportunity = _find(owner, payload)["items"][0]
    record = {"id": payload.id, "saved_at": _now().isoformat(), "notes": payload.notes, "folder": payload.folder,
              "query": payload.model_dump(exclude={"notes", "folder"}), "opportunity": opportunity}
    store.put(owner, "pool", payload.id, record)
    LOGGER.info("selection.pool.saved id=%s", payload.id)
    return record


@router.patch("/pool/{opportunity_id}")
def edit_pool(opportunity_id: str, payload: domain.PoolEdit, request: Request):
    owner = _owner(request)
    store = get_repository().selection
    record = store.get(owner, "pool", opportunity_id)
    if record is None:
        raise ApiError("NOT_FOUND", "选品记录不存在", 404)
    record.update(payload.model_dump())
    if not store.replace(owner, "pool", opportunity_id, record):
        raise ApiError("NOT_FOUND", "选品记录不存在", 404)
    LOGGER.info("selection.pool.updated id=%s", opportunity_id)
    return record


@router.delete("/pool/{opportunity_id}", status_code=204)
def delete_pool(opportunity_id: str, request: Request):
    owner = _owner(request)
    if not get_repository().selection.delete(owner, "pool", opportunity_id):
        raise ApiError("NOT_FOUND", "选品记录不存在", 404)
    LOGGER.info("selection.pool.removed id=%s", opportunity_id)


@router.post('/forecast')
def forecast_sales(payload: calculations.ForecastInput, request: Request, project_id: str = ""):
    owner = _owner(request)
    repo = get_repository()
    today = _now().date()
    project = _project(request, project_id)[1] if project_id else None
    try:
        warehouse = repo.warehouse.get(owner, payload.warehouse_id) if payload.warehouse_id else None
        if payload.warehouse_id and not warehouse:
            raise ApiError('NOT_FOUND', '找不到该仓库 SKU', 404)
        stock = warehouse['stock'] if warehouse else None
        if stock:
            persisted = (warehouse.get('forecast') or {}).get('sales', [])
            payload = calculations.ForecastInput.model_validate({
                **payload.model_dump(), 'product': stock['product'], 'market': stock['market'], 'platform': stock['platform'],
                'source': f"{stock['warehouse']} / {stock['sku']}", 'sales': persisted,
            })
        result = calculations.forecast(payload, today)
    except domain.SelectionInputError as exc:
        raise ApiError('VALIDATION_ERROR', str(exc), 400) from exc
    if project:
        _same_product(project, result["product"])
        summary = {key: result[key] for key in ("product", "source", "observations", "units_estimate",
                                               "start_on", "end_on", "model")}
        _save(repo, owner, project_id, "forecast", "生成销量预测", summary, domain.fingerprint(summary))
    if stock:
        snapshot = {key: result[key] for key in ('product', 'start_on', 'end_on', 'horizon_days', 'units_estimate', 'units_low', 'units_high')}
        snapshot['warehouse_id'] = payload.warehouse_id
        snapshot['stock_scope'] = warehouse_risk.stock_scope(stock)
        snapshot['id'] = domain.fingerprint(snapshot)
        repo.selection.put(owner, 'forecast', snapshot['id'], snapshot)
        result['warehouse'] = calculations.inventory_plan(stock, result, today)
    LOGGER.info('selection.forecast observations=%d horizon=%d', result['observations'], payload.horizon)
    return result


@router.get('/forecast/history')
def forecast_history(warehouse_id: str, request: Request):
    owner = _owner(request)
    repo = get_repository()
    row = repo.warehouse.get(owner, warehouse_id)
    if not row:
        raise ApiError('NOT_FOUND', '找不到该仓库 SKU', 404)
    scope = warehouse_risk.stock_scope(row['stock'])
    snapshots = [snap for snap in repo.selection.list(owner, 'forecast') if snap['warehouse_id'] == warehouse_id and snap['stock_scope'] == scope]
    sales = (row.get('forecast') or {}).get('sales', [])
    return [calculations.check_forecast_accuracy({key: value for key, value in snap.items() if key != 'stock_scope'}, sales)
            for snap in sorted(snapshots, key=lambda item: item['start_on'], reverse=True)[:30]]


@router.post('/profit')
def calculate_profit(payload: calculations.ProfitInput, request: Request):
    _owner(request)
    try:
        return calculations.profit(payload, _now().date())
    except domain.SelectionInputError as exc:
        raise ApiError('VALIDATION_ERROR', str(exc), 400) from exc


def _report_evidence(owner, query, saved):
    if saved:
        entry = get_repository().selection.get(owner, 'pool', query.id)
        if not entry:
            raise ApiError('NOT_FOUND', '选品记录不存在', 404)
        item, weights = entry['opportunity'], entry['query']['weights']
    else:
        result = _find(owner, query)
        item, weights = result['items'][0], result['weights']
    return item, weights


@router.post('/advice')
def advise_selection(query: domain.PoolRequest, request: Request, saved: bool = False):
    owner = _owner(request)
    item, weights = _report_evidence(owner, query, saved)
    if not item['coverage']:
        raise ApiError('VALIDATION_ERROR', '请补充可分析的观测，再生成选品建议', 400)
    config = llm_config.resolve_capability_config(request)
    if not llm_config.capability_ready(config, 'text'):
        raise ApiError('MODEL_NOT_CONFIGURED', '设置文字模型后，可基于当前证据生成 AI 选品建议', 409)
    try:
        advice = selection_agent.advise(item, config)
        if not advice:
            raise ValueError('Empty analysis')
    except Exception as exc:
        LOGGER.warning('selection.advice unavailable id=%s', item['id'])
        raise ApiError('MODEL_UNAVAILABLE', '模型暂时未返回选品建议，请重试', 502) from exc
    store = get_repository().selection
    key = domain.fingerprint(item, weights)
    record = {'text': advice, 'generated_at': _now().isoformat()}
    store.put(owner, 'advice', key, record)
    LOGGER.info('selection.advice.generated id=%s', item['id'])
    return record


@router.post('/export/{filetype}')
def export_selection(filetype: Literal['pdf', 'docx', 'xlsx'], query: domain.PoolRequest, request: Request, saved: bool = False):
    owner = _owner(request)
    item, weights = _report_evidence(owner, query, saved)
    advice = get_repository().selection.get(owner, 'advice', domain.fingerprint(item, weights))
    output = build_selection_export(item, weights, filetype, advice)
    LOGGER.info('selection.export format=%s id=%s', filetype, item['id'])
    return Response(output, media_type=MIME[filetype], headers={'Content-Disposition': f'attachment; filename="SailCompass-selection.{filetype}"'})
