from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, model_validator

from ..domain.product_selection import OpportunityQuery, normalize_scope, score_weights


class ResearchInput(OpportunityQuery):
    id: str = Field(default='', max_length=0)

    @model_validator(mode='after')
    def check_research(self):
        self.market, self.platform = normalize_scope(self.market, self.platform)
        score_weights(self.weights)
        if not (self.query or self.category):
            raise ValueError('请填写商品关键词或类目')
        return self


class Product(BaseModel):
    external_id: str
    product_name: str
    brand: str | None = None
    platform: str | None = None
    market: str | None = None
    category: str | None = None
    price: Annotated[Decimal, Field(ge=0, le=1_000_000)] | None = None
    currency: str | None = None
    product_url: str
    rating: Annotated[Decimal, Field(ge=0, le=5)] | None = None
    review_count: Annotated[int, Field(ge=0)] | None = None
    product_features: list[str] = Field(default_factory=list)
    source_name: str
    source_url: str
    collected_at: datetime


class MarketObservation(BaseModel):
    keyword: str
    market: str
    platform: str
    trend_value: float
    observation_period: date
    source_name: str
    source_url: str | None = None
    collected_at: datetime | None = None
    kind: str
    method: str


def https_url(value):
    if not isinstance(value, str) or len(value) > 2048:
        return None
    try:
        parts = urlsplit(value)
        if parts.scheme == 'https' and parts.hostname and not (parts.username or parts.password):
            return value
    except ValueError:
        pass
    return None


def label(value, maximum=200):
    return ' '.join(value.split())[:maximum] or None if isinstance(value, str) else None
