"""API 测试：用临时 duckdb 造一个小数据库，不依赖真实数据文件。

关键点：airq.api.db 的连接与 meta 缓存都指向 db_path()，
测试里 monkeypatch 它即可把整个 app 切到临时库。
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb
import pytest
from fastapi.testclient import TestClient

from airq.api import db as api_db
from airq.api.main import create_app


@pytest.fixture()
def tiny_db(tmp_path, monkeypatch):
    path = tmp_path / "airq.duckdb"
    con = duckdb.connect(str(path))
    con.execute("CREATE TABLE obs(d DATE, year SMALLINT, city VARCHAR, type VARCHAR, hour UTINYINT, value FLOAT)")
    con.execute("CREATE TABLE daily(d DATE, year SMALLINT, city VARCHAR, type VARCHAR, value FLOAT, n INTEGER)")
    con.execute("CREATE TABLE coverage(date INTEGER, city VARCHAR, cells INTEGER, valid INTEGER)")

    start = dt.date(2020, 1, 1)
    treat = {"武汉": -10.0, "黄石": 0.0, "宜昌": 0.0, "长沙": 0.0, "南昌": 0.0, "合肥": 0.0}
    for city, drop in treat.items():
        for i in range(40):
            d = start + dt.timedelta(days=i)
            v = 60.0 + (drop if i >= 20 and city == "武汉" else 0.0)
            con.execute("INSERT INTO daily VALUES (?, ?, ?, 'PM2.5', ?, 24)", [d, d.year, city, v])
            con.execute("INSERT INTO obs VALUES (?, ?, ?, 'PM2.5', 0, ?)", [d, d.year, city, v])
    con.execute("CREATE VIEW v_national_year AS SELECT year, type, avg(value) AS value, count(*) AS city_days FROM daily GROUP BY year, type")
    con.execute("CREATE VIEW v_national_month AS SELECT date_trunc('month', d) AS month, type, avg(value) AS value FROM daily GROUP BY ALL")
    con.execute("INSERT INTO coverage VALUES (20200101, '武汉', 360, 360)")
    con.close()

    monkeypatch.setattr(api_db, "db_path", lambda: path)
    api_db.meta.cache_clear()
    yield path
    api_db.meta.cache_clear()


@pytest.fixture()
def client(tiny_db):
    return TestClient(create_app())


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["daily_rows"] == 6 * 40


def test_meta_and_cities(client):
    m = client.get("/api/meta").json()
    assert m["date_min"] == "2020-01-01"
    assert "武汉" in m["cities"] and "PM2.5" in m["types"]

    r = client.get("/api/cities", params={"q": "武"})
    assert r.status_code == 200
    assert r.json()[0]["city"] == "武汉"


def test_series_and_404(client):
    r = client.get("/api/series", params={"city": "武汉", "type": "PM2.5", "freq": "daily"})
    assert r.status_code == 200
    assert len(r.json()["points"]) == 40

    assert client.get("/api/series", params={"city": "开封", "type": "PM2.5", "freq": "daily"}).status_code == 404
    assert client.get("/api/series", params={"city": "武汉", "type": "XX", "freq": "daily"}).status_code == 404
    assert client.get("/api/series", params={"type": "PM2.5", "freq": "daily"}).status_code == 404


def test_national_and_ranking(client):
    n = client.get("/api/national", params={"type": "PM2.5", "freq": "yearly"}).json()
    assert n["points"][0]["t"] == "2020"

    r = client.get("/api/ranking", params={"type": "PM2.5", "year": 2020, "order": "desc", "min_days": 30})
    assert r.status_code == 200
    items = {i["city"]: i["value"] for i in r.json()["items"]}
    assert items["武汉"] == pytest.approx(55.0, abs=0.1)  # 60 前 30 天 + 50 后 10 天
    assert max(items.values()) == pytest.approx(60.0)


def test_coverage(client):
    rows = client.get("/api/coverage").json()
    assert rows[0]["year"] == 2020 and rows[0]["valid_ratio"] == 1.0


def test_did_live(client):
    body = {
        "treatment": "武汉",
        "event": "2020-01-21",
        "pre": 20,
        "post": 19,
        "metric": "PM2.5",
        "placebos": 100,
    }
    r = client.post("/api/analysis/did", json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["effect"] == pytest.approx(-10.0, abs=0.5)
    assert out["control_cities"] == 5


def test_did_unknown_city(client):
    r = client.post("/api/analysis/did", json={
        "treatment": "开封", "event": "2020-01-21", "pre": 20, "post": 19,
        "metric": "PM2.5", "placebos": 100,
    })
    assert r.status_code == 404


def test_quality_bundle_tolerates_missing(client, monkeypatch, tmp_path):
    from airq.api import services

    class Stub:
        class paths:
            tables_dir = str(tmp_path)

    monkeypatch.setattr(services, "load_settings", lambda: Stub())
    r = client.get("/api/analysis/quality")
    assert r.status_code == 200
    assert r.json()["available"] == []

def test_hourly_and_profile(client):
    r = client.get("/api/hourly", params={"city": "武汉", "date": "2020-01-01"})
    assert r.status_code == 200
    body = r.json()
    assert body["date"] == "2020-01-01"
    pts = body["points"]
    assert len(pts) == 24
    assert pts[0]["v"] == 60.0
    assert pts[1]["v"] is None  # 造的数据只有 0 点，其余小时缺报

    r = client.get("/api/profile", params={"city": "武汉", "year": 2020})
    assert r.status_code == 200
    assert r.json()["points"][0]["t"] == "00:00"


def test_hourly_unknown_city(client):
    r = client.get("/api/hourly", params={"city": "苏州", "date": "2020-01-01"})
    assert r.status_code == 404


def test_predict_without_model_returns_503(client, monkeypatch):
    from airq.api import services

    monkeypatch.setattr(services, "_load_model", lambda *a, **k: None)
    r = client.get("/api/predict", params={"city": "武汉"})
    assert r.status_code == 503
    assert "12_train_model" in r.json()["detail"]


# --------------------------------------------------------------------------- #
# 大屏接口：地图快照 / 时间轴 / 榜单 / 预警 / 问数 / 报表 / 城市详情
# --------------------------------------------------------------------------- #

def test_screen_map_and_timeline(client):
    r = client.get("/api/map", params={"type": "PM2.5"})
    assert r.status_code == 200
    body = r.json()
    assert body["date"] == "2020-02-09"
    assert body["national"]["cities"] == 6
    assert len(body["cities"]) == 6
    assert body["provinces"]
    # 武汉在窗口后段被压到 50，应排在最干净的城市之后
    wo = next(c for c in body["cities"] if c["name"] == "武汉")
    assert wo["value"] == 50.0
    assert wo["lng"] and wo["lat"]

    r = client.get("/api/timeline", params={"type": "PM2.5", "days": 10})
    assert r.status_code == 200
    pts = r.json()["points"]
    assert len(pts) == 10
    assert pts[-1]["d"] == "2020-02-09"


def test_screen_stations_and_alerts(client):
    r = client.get("/api/stations", params={"type": "PM2.5", "order": "desc", "limit": 3})
    assert r.status_code == 200
    rows = r.json()["rows"]
    assert len(rows) == 3
    assert rows[0]["value"] >= rows[1]["value"]

    r = client.get("/api/stations", params={"type": "PM2.5", "order": "asc", "limit": 2})
    assert r.json()["rows"][0]["value"] <= r.json()["rows"][1]["value"]

    r = client.get("/api/alerts", params={"type": "PM2.5", "limit": 5})
    assert r.status_code == 200
    assert "rows" in r.json() and "total" in r.json()


def test_screen_city_detail(client, monkeypatch):
    from airq.api import screen

    monkeypatch.setattr(screen.weather, "current", lambda city: {
        "temp": 5.5, "humidity": 60, "wind": 8.0, "code": 1, "text": "晴", "source": "test",
    })
    r = client.get("/api/city/武汉", params={"type": "PM2.5"})
    assert r.status_code == 200
    body = r.json()
    assert body["city"] == "武汉"
    assert body["weather"]["text"] == "晴"
    assert body["rank"] >= 1
    assert body["pollutants"]["PM2.5"]["value"] == 50.0
    assert len(body["spark"]) >= 20


def test_screen_ask_and_reports(client):
    r = client.get("/api/ask", params={"q": "PM2.5 最差的城市", "type": "PM2.5"})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"]
    assert body["table"]["rows"]

    r = client.get("/api/ask", params={"q": "武汉的天气", "type": "PM2.5"})
    assert r.status_code == 200

    r = client.get("/api/reports")
    assert r.status_code == 200
    assert r.json()["items"]


def test_geo_endpoint(client):
    r = client.get("/api/geo/china")
    if r.status_code != 200:
        pytest.skip("缺少 data/geo/china.json")
    assert r.json()["type"] == "FeatureCollection"
    assert len(r.json()["features"]) >= 30

