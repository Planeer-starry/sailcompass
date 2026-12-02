"""销量预测与选品路由（M15 第3轮，演示版）。

诚实约束：当前无任何真实销量数据源，接口恒返回 demo:true、sources:[]、estimate:null，
decision 仅 watch/hold；输入非法返回 400，无候选返回 200 + 空数组。
"""
from fastapi import APIRouter

from ...domain import sales_forecast as forecast
from .errors import ApiError
from .schemas import SalesForecastRequest

router = APIRouter()

PATH = "/api/v1/sales-forecasts/analyze"


@router.post(PATH)
def analyze_sales_forecast(req: SalesForecastRequest):
    """返回演示版候选；不访问任何外部销量来源，不造假 URL。"""
    try:
        return forecast.analyze(req.model_dump())
    except forecast.ForecastValidationError as exc:
        raise ApiError("VALIDATION_ERROR", "销量预测请求不合法", 400, exc.details) from exc