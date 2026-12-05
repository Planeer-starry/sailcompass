"""Authenticated warehouse operations. Ownership and forecast association are server-side."""
import logging
from datetime import date, datetime
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from ... import auth
from ...agents import llm_config, warehouse_agent
from ...demo.warehouse import warehouse_demo
from ...domain import sales_forecast as sales
from ...domain import warehouse_risk as domain
from ...storage.repository import get_repository
from ...storage.warehouse import WarehouseDuplicate
from ._access import viewer
from .errors import ApiError

router = APIRouter()
PATH = "/api/v1/warehouse/items"
DEMO_PATH = "/api/v1/warehouse/demo"
LOGGER = logging.getLogger(__name__)


class WarehouseForecast(BaseModel):
    basis: Literal["sales_history"]
    observed_from: date
    observed_to: date
    generated_on: date
    horizon_days: Literal[30, 60, 90]
    units_low: int
    units_high: int
    daily_high: str
    sales: list[domain.WarehouseSale]


class WarehouseOverview(BaseModel):
    level: Literal["clear", "unknown", "warning", "high"]
    available: int
    first_finding: str | None


class WarehouseRecord(BaseModel):
    id: str
    revision: int
    stock: domain.WarehouseStock
    forecast: WarehouseForecast | None
    overview: WarehouseOverview


class WarehouseFinding(BaseModel):
    code: str
    severity: Literal["high", "warning", "unknown"]
    title: str
    evidence: str
    action: str


class WarehouseAssessment(BaseModel):
    revision: int
    assessed_on: date
    level: Literal["clear", "unknown", "warning", "high"]
    available: int
    coverage_days: float | None
    suggested_replenishment: int | None
    findings: list[WarehouseFinding]
    ai_status: Literal["not_requested", "unconfigured", "available", "unavailable"]
    ai_summary: str | None


class WarehouseDemoRecord(WarehouseRecord):
    scenario: str


class WarehouseDemoCatalog(BaseModel):
    demo: Literal[True] = True
    items: list[WarehouseDemoRecord]


class WarehouseDemoAssessment(WarehouseAssessment):
    demo: Literal[True] = True


class WarehousePreviewRequest(BaseModel):
    stock: domain.WarehouseStock
    sales: list[domain.WarehouseSale] = Field(default_factory=list, max_length=90)


class HistoryForecastPreviewRequest(BaseModel):
    sales: list[domain.WarehouseSale] = Field(min_length=14, max_length=90)
    horizon_days: Literal[30, 60, 90] = 30


def _history_forecast(entries, horizon, today):
    try:
        return sales.build_warehouse_forecast(
            [entry.model_dump(mode="json") for entry in entries], horizon, today,
        )
    except sales.ForecastValidationError as exc:
        raise ApiError("VALIDATION_ERROR", exc.details["sales"], 400, exc.details) from exc


def _owner(request: Request) -> str:
    if viewer(request) in ("admin", "user"):
        owner = auth.current_user_id(request)
        if owner:
            return owner
    raise ApiError("AUTH_REQUIRED", "请登录后管理仓库数据", 401)


def _record(request: Request, item_id: str, revision: int):
    owner = _owner(request)
    store = get_repository().warehouse
    row = store.get(owner, item_id)
    if row is None:
        raise ApiError("NOT_FOUND", "仓库商品不存在", 404)
    if row["revision"] != revision:
        raise _conflict()
    return store, owner, row


def _conflict():
    return ApiError("WAREHOUSE_CONFLICT", "仓库资料已更新，请重新载入后再操作", 409)


def _duplicate(exc):
    raise ApiError("WAREHOUSE_DUPLICATE", "同仓库、SKU、市场和渠道的记录已存在", 409) from exc


def _today() -> date:
    return datetime.now(sales.BUSINESS_TZ).date()


def _stock(req: domain.WarehouseStock) -> dict:
    stock = req.model_dump(mode="json", exclude={"revision"})
    if req.stock_as_of > _today():
        raise ApiError("VALIDATION_ERROR", "库存日期不能晚于今天", 400)
    return stock


def _response(row, today):
    assessment = domain.assess(row["stock"], row["forecast"], today)
    findings = assessment["findings"]
    return {
        **row,
        "overview": {
            "level": assessment["level"],
            "available": assessment["available"],
            "first_finding": findings[0]["title"] if findings else None,
        },
    }


def _replace(store, owner, row, revision) -> WarehouseRecord:
    try:
        if not store.replace(owner, row, revision):
            raise _conflict()
    except WarehouseDuplicate as exc:
        _duplicate(exc)
    return WarehouseRecord.model_validate(_response(row, _today()))


@router.get(DEMO_PATH, response_model=WarehouseDemoCatalog)
def list_demo_items():
    today = _today()
    return {"demo": True, "items": [_response(row, today) for row in warehouse_demo(today)]}


@router.get(DEMO_PATH + "/{item_id}/analyze", response_model=WarehouseDemoAssessment)
def assess_demo_item(item_id: str):
    today = _today()
    row = next((row for row in warehouse_demo(today) if row["id"] == item_id), None)
    if row is None:
        raise ApiError("NOT_FOUND", "演示场景不存在", 404)
    assessment = domain.assess(row["stock"], row["forecast"], today)
    return {
        **assessment, "demo": True, "revision": row["revision"], "assessed_on": today,
        "ai_status": "not_requested", "ai_summary": None,
    }


@router.post(DEMO_PATH + "/preview", response_model=WarehouseDemoAssessment)
def preview_uploaded_stock(req: WarehousePreviewRequest):
    stock = _stock(req.stock)
    today = _today()
    forecast = _history_forecast(req.sales, 30, today) if req.sales else None
    return {
        **domain.assess(stock, forecast, today), "demo": True, "revision": 1, "assessed_on": today,
        "ai_status": "not_requested", "ai_summary": None,
    }


@router.post("/api/v1/sales-forecasts/history-preview", response_model=WarehouseForecast)
def preview_history_forecast(req: HistoryForecastPreviewRequest):
    return _history_forecast(req.sales, req.horizon_days, _today())


@router.get(PATH, response_model=list[WarehouseRecord])
def list_items(request: Request):
    owner = _owner(request)
    today = _today()
    return [_response(row, today) for row in get_repository().warehouse.list(owner)]


@router.post(PATH, response_model=WarehouseRecord, status_code=201)
def create_item(req: domain.WarehouseStock, request: Request):
    owner = _owner(request)
    stock = _stock(req)
    row = {"id": uuid4().hex, "revision": 1, "scope_key": domain.stock_scope(stock), "stock": stock, "forecast": None}
    try:
        get_repository().warehouse.create(owner, row)
    except WarehouseDuplicate as exc:
        _duplicate(exc)
    return _response(row, _today())


@router.patch(PATH + "/{item_id}", response_model=WarehouseRecord)
def update_item(item_id: str, req: domain.WarehouseUpdate, request: Request):
    store, owner, row = _record(request, item_id, req.revision)
    stock = _stock(req)
    scope = domain.stock_scope(stock)
    if scope != row["scope_key"]:
        row["forecast"] = None
    row.update(stock=stock, scope_key=scope, revision=req.revision + 1)
    return _replace(store, owner, row, req.revision)


@router.post("/api/v1/sales-forecasts/warehouse/{item_id}", response_model=WarehouseRecord)
def generate_forecast(item_id: str, req: domain.WarehouseForecastRequest, request: Request):
    store, owner, row = _record(request, item_id, req.revision)
    report = _history_forecast(req.sales, req.horizon_days, _today())
    row.update(forecast=report, revision=req.revision + 1)
    return _replace(store, owner, row, req.revision)


@router.post("/api/v1/agents/warehouse-risk/{item_id}/analyze", response_model=WarehouseAssessment)
def assess_risk(item_id: str, req: domain.WarehouseAssessRequest, request: Request):
    store, owner, row = _record(request, item_id, req.revision)
    today = _today()
    assessment = domain.assess(row["stock"], row["forecast"], today)
    status, summary = "not_requested", None
    if req.use_ai:
        cfg = llm_config.resolve_capability_config(request)
        status = "unconfigured"
        if llm_config.capability_ready(cfg, "text"):
            status = "unavailable"
            try:
                summary = warehouse_agent.explain(assessment, cfg) or None
                if summary:
                    status = "available"
            except Exception:
                LOGGER.warning("Warehouse risk explanation unavailable")
        latest = store.get(owner, item_id)
        if latest is None or latest["revision"] != req.revision:
            raise _conflict()
    return {**assessment, "revision": req.revision, "assessed_on": today,
            "ai_status": status, "ai_summary": summary}
