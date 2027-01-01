"""HTTP 路由。校验都交给 FastAPI + pydantic，业务异常统一抛 services.NotFound → 404。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
import duckdb

from airq.api import geo, screen, services
from airq.api.db import get_db, meta as cached_meta
from airq.api.schemas import (
    CityInfo, CoverRow, DidRequest, DidResponse, Health, Meta, Point,
    HourlyPoint, HourlySeries, PredictAnchor, PredictMetrics, PredictPoint,
    PredictResponse, ProfilePoint, ProfileSeries, QualityBundle, Ranking, RankItem, Series,
    RegionPoint, RegionsResponse, YoyDidRequest, YoyDidResponse,
)

router = APIRouter(prefix="/api", tags=["air-quality"])


@router.get("/health", response_model=Health, summary="健康检查")
def health(con: duckdb.DuckDBPyConnection = Depends(get_db)):
    from airq.api import __version__

    return Health(
        version=__version__,
        db=str(con.execute("PRAGMA database_list").fetchone()[2]),
        obs_rows=cached_meta()["obs_rows"],
        daily_rows=cached_meta()["daily_rows"],
    )


@router.get("/meta", response_model=Meta, summary="数据窗口、城市与指标清单")
def meta():
    return Meta(**cached_meta())


@router.get("/cities", response_model=list[CityInfo], summary="城市列表（可模糊搜索）")
def cities(
    q: str | None = Query(default=None, description="按城市名模糊匹配"),
    limit: int = Query(default=100, ge=1, le=500),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    return services.city_list(con, q, limit)


@router.get("/series", response_model=Series, summary="单城市时间序列")
def series(
    type: str = Query(default="PM2.5", description="指标，如 PM2.5 / AQI / O3_8h"),
    city: str | None = Query(default=None),
    start: str | None = Query(default=None, description="YYYY-MM-DD"),
    end: str | None = Query(default=None, description="YYYY-MM-DD"),
    freq: str = Query(default="monthly", pattern="^(daily|monthly|yearly)$"),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    pts = services.series(con, city, type, start, end, freq)
    return Series(city=city, type=type, freq=freq, points=[Point(**p) for p in pts])


@router.get("/national", response_model=Series, summary="全国均值序列")
def national(
    type: str = Query(default="PM2.5"),
    freq: str = Query(default="yearly", pattern="^(yearly|monthly)$"),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    pts = services.national(con, type, freq)
    return Series(type=type, freq=freq, points=[Point(**p) for p in pts])


@router.get("/regions", response_model=RegionsResponse, summary="重点区域年均浓度")
def regions(
    type: str = Query(default="PM2.5"),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    payload = services.regions(con, type)
    return RegionsResponse(
        type=payload["type"],
        freq="yearly",
        regions={k: [RegionPoint(**p) for p in v] for k, v in payload["regions"].items()},
        national=[RegionPoint(**p) for p in payload["national"]],
    )


@router.get("/ranking", response_model=Ranking, summary="某年城市排名（最脏/最干净）")
def ranking(
    type: str = Query(default="PM2.5"),
    year: int = Query(default=2025, ge=2014, le=2030),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: int = Query(default=20, ge=1, le=100),
    min_days: int = Query(default=300, ge=1, le=366),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    items = services.ranking(con, type, year, order, limit, min_days)
    return Ranking(type=type, year=year, order=order,
                   items=[RankItem(**i) for i in items])


@router.get("/coverage", response_model=list[CoverRow], summary="逐年数据覆盖率")
def coverage(
    year: int | None = Query(default=None, ge=2014, le=2030),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    return [CoverRow(**r) for r in services.coverage(con, year)]


@router.post("/analysis/did", response_model=DidResponse, summary="DID 因果估计（实时计算）")
def did(
    req: DidRequest,
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    return DidResponse(**services.run_did(
        con, req.treatment, req.controls, req.event, req.pre, req.post,
        req.metric, req.placebos,
    ))


@router.post("/analysis/yoy-did", response_model=YoyDidResponse,
             summary="同比 DID（扣掉基年同窗口趋势，实时计算）")
def yoy_did(
    req: YoyDidRequest,
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    return YoyDidResponse(**services.yoy_did(
        con, req.treatment, req.controls, req.event, req.base_year, req.align,
        req.pre, req.post, req.metric, req.placebos,
    ))


@router.get("/analysis/quality", response_model=QualityBundle, summary="已有分析产物汇总")
def quality():
    return QualityBundle(**services.quality_bundle())


# ---------------------------------------------------------------- 小时级与预测

@router.get("/hourly", response_model=HourlySeries, summary="单城市单日 24 小时曲线")
def hourly(
    city: str = Query(..., description="城市名"),
    type: str = Query(default="PM2.5"),
    date: str | None = Query(default=None, description="YYYY-MM-DD，缺省取该城最新一天"),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    if date is None:
        row = con.execute(
            "SELECT max(d) FROM obs WHERE city = ? AND type = ?", [city, type]
        ).fetchone()
        if row is None or row[0] is None:
            raise services.NotFound(f"城市 {city} 没有 {type} 数据")
        date = str(row[0])
    pts = services.hourly_day(con, city, type, date)
    return HourlySeries(city=city, type=type, date=date,
                        points=[HourlyPoint(**p) for p in pts])


@router.get("/profile", response_model=ProfileSeries, summary="逐小时平均浓度（日变化）")
def profile(
    city: str = Query(..., description="城市名"),
    type: str = Query(default="PM2.5"),
    year: int | None = Query(default=None, ge=2014, le=2030),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    pts = services.diurnal(con, city, type, year)
    return ProfileSeries(city=city, type=type, year=year,
                         points=[ProfilePoint(**p) for p in pts])


@router.get("/predict", response_model=PredictResponse, summary="未来 N 小时浓度预测（模型推理）")
def predict(
    city: str = Query(..., description="城市名"),
    type: str = Query(default="PM2.5"),
    hours: int = Query(default=24, ge=24, le=24, description="当前模型只支持 24h"),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    r = services.forecast(con, city, type, hours)
    return PredictResponse(
        city=r["city"], type=r["type"], hours=r["hours"], method=r["method"],
        trained_at=r["trained_at"], window=r["window"],
        metrics=PredictMetrics(**r["metrics"]),
        anchor=PredictAnchor(**r["anchor"]),
        points=[PredictPoint(**p) for p in r["points"]],
        persistence=[PredictPoint(**p) for p in r["persistence"]],
    )

# --------------------------------------------------------------------------- #
# 大屏接口（web/index.html）
# --------------------------------------------------------------------------- #

@router.get("/geo/china", summary="全国省界 GeoJSON（大屏底图）")
def geo_china():
    return geo.china()


@router.get("/map", summary="某日全国城市空气质量快照（地图/热力）")
def map_snapshot(
    date: str | None = Query(default=None, description="YYYY-MM-DD，缺省取最新"),
    type: str = Query(default="AQI"),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    return screen.map_snapshot(con, type, date)


@router.get("/city/{city}", summary="城市详情（含实时温湿度）")
def city_detail(
    city: str,
    type: str = Query(default="AQI"),
    date: str | None = Query(default=None),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    return screen.city_detail(con, city, type, date)


@router.get("/timeline", summary="全国日均时间轴（播放器用）")
def timeline(
    type: str = Query(default="AQI"),
    days: int = Query(default=120, ge=2, le=2000),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    return screen.timeline(con, type, days)


@router.get("/stations", summary="城市榜单（监测站点列表）")
def stations(
    type: str = Query(default="AQI"),
    date: str | None = Query(default=None),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: int = Query(default=80, ge=1, le=391),
    q: str | None = Query(default=None, description="按城市名模糊过滤"),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    return screen.stations(con, type, date, order, limit, q)


@router.get("/alerts", summary="预警城市（AQI>100）")
def alerts(
    date: str | None = Query(default=None),
    limit: int = Query(default=40, ge=1, le=200),
    type: str = Query(default="AQI", description="指标，阈值取国家限值"),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    return screen.alerts(con, date, limit, type)


@router.get("/ask", summary="智能问数（本地规则引擎，答案来自 SQL 结果）")
def ask(
    q: str = Query(..., min_length=1, max_length=120),
    type: str = Query(default="AQI", description="问句里没提指标时用它"),
    con: duckdb.DuckDBPyConnection = Depends(get_db),
):
    return screen.ask(con, q, type)


@router.get("/reports", summary="报表与产物清单")
def reports(con: duckdb.DuckDBPyConnection = Depends(get_db)):
    return screen.reports(con)
