"""API 的请求/响应模型。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    db: str
    obs_rows: int
    daily_rows: int


class Meta(BaseModel):
    date_min: str
    date_max: str
    days: int
    observed_days: int
    obs_rows: int
    daily_rows: int
    cities: list[str]
    types: list[str]
    years: list[int]


class CityInfo(BaseModel):
    city: str
    first_date: str
    last_date: str
    days: int
    pm25: float | None = None


class Point(BaseModel):
    t: str
    v: float


class Series(BaseModel):
    city: str | None = None
    type: str
    freq: Literal["daily", "monthly", "yearly"]
    points: list[Point]


class RankItem(BaseModel):
    city: str
    value: float
    days: int


class Ranking(BaseModel):
    type: str
    year: int
    order: Literal["asc", "desc"]
    items: list[RankItem]


class CoverRow(BaseModel):
    year: int
    city_days: int
    cities: int
    hours_expected: int
    hours_valid: int
    valid_ratio: float


class RegionPoint(Point):
    n: int = 0


class RegionsResponse(BaseModel):
    type: str
    freq: Literal["yearly"]
    regions: dict[str, list[RegionPoint]]
    national: list[RegionPoint]


class DidRequest(BaseModel):
    treatment: str = Field(default="武汉", description="处理组城市")
    controls: list[str] | None = Field(default=None, description="对照组城市；None=全国其余城市")
    event: str = Field(default="2020-01-23", description="事件日（封城）YYYY-MM-DD")
    pre: int = Field(default=30, ge=7, le=120)
    post: int = Field(default=30, ge=7, le=120)
    metric: Literal["PM2.5", "PM10", "NO2", "SO2", "AQI"] = "PM2.5"
    placebos: int = Field(default=300, ge=100, le=500)


class DidResponse(BaseModel):
    treatment: str
    control_cities: int
    event: str
    pre: int
    post: int
    metric: str
    diff_before: float
    diff_after: float
    effect: float
    ci_low: float
    ci_high: float
    effect_pct: float
    placebo_p: float


class YoyDidRequest(BaseModel):
    treatment: str = Field(default="武汉", description="处理组城市")
    controls: list[str] | None = Field(default=None, description="对照组城市；None=全国其余城市")
    event: str = Field(default="2020-01-23", description="本年事件日 YYYY-MM-DD")
    base_year: int = Field(default=2019, ge=2015, le=2024, description="同比基年")
    align: Literal["cny", "calendar"] = Field(
        default="cny", description="基年窗口对齐：cny=距春节天数，calendar=公历月日")
    pre: int = Field(default=30, ge=7, le=120)
    post: int = Field(default=30, ge=7, le=120)
    metric: Literal["PM2.5", "PM10", "NO2", "SO2", "AQI"] = "PM2.5"
    placebos: int = Field(default=300, ge=100, le=500)


class YoyDidResponse(BaseModel):
    treatment: str
    control_cities: int
    event: str
    base_event: str
    align: str
    metric: str
    did_current: float
    did_base: float
    yoy_effect: float
    ci_low: float
    ci_high: float
    placebo_p: float
    points: list[dict]


class QualityBundle(BaseModel):
    """现有分析产物（CSV 表）的汇总，供前端"分析结论"页直接展示。"""

    available: list[str]
    aqi_consistency: list[dict] | None = None
    impute_rmse: list[dict] | None = None
    predict: list[dict] | None = None
    did: list[dict] | None = None


# ---------------------------------------------------------------- 小时级

class HourlyPoint(BaseModel):
    t: str
    v: float | None = None  # 小时缺报时为 null，前端画断点


class HourlySeries(BaseModel):
    city: str
    type: str
    date: str
    points: list[HourlyPoint]


class ProfilePoint(BaseModel):
    t: str
    v: float


class ProfileSeries(BaseModel):
    city: str
    type: str
    year: int | None = None
    points: list[ProfilePoint]


class PredictMetrics(BaseModel):
    rmse: float
    persistence_rmse: float
    skill: float
    r2: float


class PredictPoint(BaseModel):
    t: str
    v: float


class PredictAnchor(BaseModel):
    t: str
    v: float


class PredictResponse(BaseModel):
    city: str
    type: str
    hours: int
    method: str
    trained_at: str | None = None
    window: list[str] | None = None
    metrics: PredictMetrics
    anchor: PredictAnchor
    points: list[PredictPoint]
    persistence: list[PredictPoint]
