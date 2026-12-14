"""Deterministic SKU forecasting and unit economics for product research."""
from collections import Counter
from datetime import date, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal
from statistics import mean, median
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .product_selection import Amount, Currency, InputModel, PositiveAmount, SelectionInputError, normalize_scope
from .sales_forecast import ForecastValidationError, build_warehouse_forecast
from .warehouse_risk import assess


class Sale(InputModel):
    day: date
    units: int = Field(strict=True, ge=0, le=10_000_000)


class ForecastInput(InputModel):
    product: str = Field(min_length=1, max_length=120)
    category: str = Field(default='', max_length=80)
    market: str = Field(min_length=1, max_length=80)
    platform: str = Field(min_length=1, max_length=80)
    source: str = Field(min_length=1, max_length=200)
    horizon: Literal[7, 30, 60, 90]
    sale_price: PositiveAmount | None = None
    currency: Currency | None = None
    warehouse_id: str = Field(default='', max_length=80)
    sales: list[Sale] = Field(max_length=90)

    @model_validator(mode='after')
    def check_price(self):
        if (self.sale_price is None) != (self.currency is None):
            raise ValueError('售价和币种需同时填写')
        return self


def forecast(payload: ForecastInput, today: date):
    market, platform = normalize_scope(payload.market, payload.platform)
    unique_days = Counter(sale.day for sale in payload.sales)
    duplicate = sorted(day for day, count in unique_days.items() if count > 1)
    if duplicate:
        raise SelectionInputError('销量记录日期重复：' + '、'.join(str(day) for day in duplicate[:5]))
    if len(unique_days) < 14:
        raise SelectionInputError('当前数据不足以形成可靠销量预测，请补充至少 14 天连续日销量。')
    first, last = min(unique_days), max(unique_days)
    if (last - first).days >= 90:
        raise SelectionInputError('日期跨度超过 90 天，请提供最近 14–90 天的记录。')
    missing = [first + timedelta(days=offset) for offset in range((last - first).days + 1)
               if first + timedelta(days=offset) not in unique_days]
    if missing:
        raise SelectionInputError('缺少日销量：' + '、'.join(str(day) for day in missing[:8])
                                  + (' 等日期' if len(missing) > 8 else '') + '。零销量日请明确填写 0。')
    try:
        result = build_warehouse_forecast([sale.model_dump(mode='json') for sale in payload.sales], payload.horizon, today)
    except ForecastValidationError as exc:
        raise SelectionInputError(exc.details['sales']) from exc
    values = [sale['units'] for sale in result['sales']]
    baseline = median(values)
    mad = median(abs(value - baseline) for value in values)
    unusual = [sale for sale in result['sales'] if abs(sale['units'] - baseline) > max(3 * 1.4826 * mad, 3)]
    errors = [abs(values[index] - mean(values[index - 7:index])) for index in range(7, len(values))]
    return {**result, 'product': payload.product, 'category': payload.category, 'market': market, 'platform': platform,
            'source': payload.source, 'units_estimate': int((Decimal(sum(values[-7:]) * payload.horizon) / 7).quantize(Decimal('1'), rounding=ROUND_HALF_UP)),
            'mae_daily': round(mean(errors), 2), 'backtest_days': len(errors), 'observations': len(values),
            'anomalies': unusual, 'model': '7 日滚动均量', 'start_on': today.isoformat(),
            'end_on': (today + timedelta(days=payload.horizon - 1)).isoformat()}


def check_forecast_accuracy(snapshot, sales):
    today = date.fromisoformat(snapshot['start_on'])
    actual = {row['day']: row['units'] for row in sales}
    window = [(today + timedelta(days=offset)).isoformat() for offset in range(snapshot['horizon_days'])]
    values = [actual[day] for day in window if day in actual]
    complete = len(values) == len(window)
    total = sum(values) if complete else None
    return {
        **snapshot, 'covered_days': len(values), 'actual_units': total,
        'absolute_error': abs(total - snapshot['units_estimate']) if complete else None,
        'within_range': snapshot['units_low'] <= total <= snapshot['units_high'] if complete else None,
    }


def inventory_plan(stock, forecast, today):
    result = assess(stock, forecast, today)
    result['estimated_stockout_on'] = result['order_by'] = None
    if result['coverage_days'] is not None:
        daily = Decimal(forecast['daily_high'])
        days = int((Decimal(result['available']) / daily).to_integral_value(rounding=ROUND_FLOOR))
        deadline = (Decimal(result['available'] - stock['safety_stock']) / daily).to_integral_value(rounding=ROUND_FLOOR)
        buffer = max(0, int(deadline) - stock['lead_days'])
        if days <= 365:
            result['estimated_stockout_on'] = (today + timedelta(days=days)).isoformat()
            result['order_by'] = (today + timedelta(days=buffer)).isoformat()
    return result


Rate = Annotated[Decimal, Field(ge=0, lt=100, max_digits=7, decimal_places=4)]


class Scenario(InputModel):
    name: Literal['conservative', 'base', 'optimistic']
    price: PositiveAmount
    units: int = Field(strict=True, ge=0, le=10_000_000)


class ProfitInput(InputModel):
    currency: Currency
    cost_currency: Currency
    price: PositiveAmount
    purchase: Amount
    inland: Amount = Decimal(0)
    international: Amount = Decimal(0)
    advertising: Amount = Decimal(0)
    storage: Amount = Decimal(0)
    other: Amount = Decimal(0)
    fixed: Amount = Decimal(0)
    fee: Rate
    tax: Rate
    fx: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=6)
    source: str = Field(min_length=1, max_length=200)
    as_of: date
    units: int = Field(strict=True, ge=0, le=10_000_000)
    scenarios: list[Scenario] = Field(default_factory=list, max_length=3)

    @model_validator(mode='after')
    def check_terms(self):
        if self.currency == self.cost_currency and self.fx not in (None, Decimal(1)):
            raise ValueError('同币种汇率为 1')
        if self.currency != self.cost_currency and self.fx is None:
            raise ValueError('跨币种测算需输入 1 单位成本币种对应的销售币金额')
        if self.tax + self.fee >= 100:
            raise ValueError('平台佣金与税率合计必须小于 100%')
        if len({scenario.name for scenario in self.scenarios}) != len(self.scenarios):
            raise ValueError('场景名称不可重复')
        return self


def profit(payload: ProfitInput, today: date):
    if payload.as_of > today:
        raise SelectionInputError('税费、佣金与汇率依据日期不能晚于今天')
    rate = (payload.fee + payload.tax) / 100
    fx = payload.fx or Decimal(1)
    variable = (payload.purchase + payload.inland + payload.international + payload.advertising + payload.storage + payload.other) * fx
    fixed = payload.fixed * fx

    def money(value):
        return str(value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))

    def calculate(price, units):
        cost = variable + price * rate
        margin = price - cost
        required_price = (variable + fixed / units) / (1 - rate) if units else None
        breakeven = 0 if not fixed and margin >= 0 else int((fixed / margin).to_integral_value(rounding=ROUND_CEILING)) if margin > 0 else None
        return {'price': money(price), 'units': units, 'unit_cost': money(cost), 'unit_margin': money(margin),
                'margin_rate': money(100 * margin / price), 'net_profit': money(margin * units - fixed),
                'breakeven_price': str(required_price.quantize(Decimal('0.01'), rounding=ROUND_CEILING)) if required_price is not None else None,
                'breakeven_units': breakeven}

    return {'currency': payload.currency, 'cost_currency': payload.cost_currency, 'fx': str(fx),
            'fee': str(payload.fee), 'tax': str(payload.tax), 'source': payload.source, 'as_of': payload.as_of.isoformat(),
            'base': calculate(payload.price, payload.units),
            'scenarios': [{'name': scenario.name, **calculate(scenario.price, scenario.units)} for scenario in payload.scenarios]}
