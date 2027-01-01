"""值班台账（ops）API 测试。

每个测试用临时 SQLite 文件（monkeypatch ``LANXU_OPS_DB``）+ 新建 app 的 TestClient，
不依赖 data/ 下的真实数据；覆盖 review / issue / state / reset 的契约、幂等性、
校验、排序、持久化与 503 错误处理。
"""

from __future__ import annotations

import datetime as dt
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest
from fastapi.testclient import TestClient

from airq.api import ops as ops_module
from airq.api.main import create_app

TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$")

ORDER_KEYS = {
    "city", "order_no", "rank", "aqi", "grade", "province", "step", "status",
    "operator", "snapshot", "started_at", "updated_at", "issued_at", "summary", "measures",
}
EVENT_KEYS = {"id", "city", "order_no", "kind", "at", "actor", "text"}
EMPTY_COUNTS = {"reviewed": 0, "awaiting_issue": 0, "issued": 0}

VALID_SUMMARY = (
    "受西北沙尘回流影响，石河子 PM2.5 浓度短时升高，建议加强道路扬尘与工业源巡查，"
    "并做好公众健康提示。"
)
VALID_MEASURES = [
    "加强施工工地与道路扬尘管控",
    "对重点工业企业开展错峰生产与排放核查",
    "发布健康防护提示并加密监测频次",
]
NOT_REVIEWED_DETAIL = "该城市尚未完成前三步研判。"


# --------------------------------------------------------------------------- #
# fixtures / helpers
# --------------------------------------------------------------------------- #
@pytest.fixture()
def ops_db(tmp_path, monkeypatch):
    """每个测试独立 SQLite 文件，通过环境变量在调用时解析。"""
    path = tmp_path / "ops.sqlite3"
    monkeypatch.setenv("LANXU_OPS_DB", str(path))
    return path


@pytest.fixture()
def client(ops_db):
    """新建 app 的 TestClient；先用维护接口 reset，确保从空台账开始。"""
    with TestClient(create_app()) as test_client:
        reset = test_client.post("/api/ops/reset")
        assert reset.status_code == 200
        assert reset.json() == {"ok": True, "cleared": 0}
        yield test_client


@pytest.fixture()
def clock(monkeypatch):
    """把 ``ops._now`` 换成预置时间队列，让时间戳、排序与事件顺序完全确定。"""
    stamps: list[str] = []
    monkeypatch.setattr(ops_module, "_now", lambda: stamps.pop(0))
    return stamps


def _review_body(**overrides):
    body = {
        "order_no": "WO-1226-001",
        "rank": 3,
        "aqi": 141.4,
        "grade": "轻度污染",
        "province": "新疆",
        "operator": "林沐",
        "snapshot": "2026-12-26",
    }
    body.update(overrides)
    return body


def _issue_body(**overrides):
    body = {
        "summary": VALID_SUMMARY,
        "measures": list(VALID_MEASURES),
        "operator": "林沐",
    }
    body.update(overrides)
    return body


def _review(client, city="石河子", **overrides):
    response = client.post(f"/api/ops/orders/{city}/review", json=_review_body(**overrides))
    assert response.status_code == 200, response.text
    return response.json()


def _db_scalar(db_path, sql, params=()):
    conn = sqlite3.connect(str(db_path))
    try:
        return conn.execute(sql, params).fetchone()[0]
    finally:
        conn.close()


def _db_execute(db_path, sql, params=()):
    conn = sqlite3.connect(str(db_path))
    try:
        with conn:
            conn.execute(sql, params)
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# 基础：空状态、时间、路径
# --------------------------------------------------------------------------- #
def test_empty_state_and_unknown_order(client, ops_db):
    response = client.get("/api/ops/state")
    assert response.status_code == 200
    assert response.json() == {"orders": [], "events": [], "counts": EMPTY_COUNTS}
    assert ops_db.exists()

    missing = client.get("/api/ops/orders/不存在")
    assert missing.status_code == 404
    assert isinstance(missing.json().get("detail"), str)


def test_now_is_fixed_utc_plus_8():
    value = ops_module._now()
    assert TS_RE.match(value), value
    parsed = dt.datetime.fromisoformat(value)
    assert parsed.utcoffset() == dt.timedelta(hours=8)
    now_utc = dt.datetime.now(dt.timezone.utc)
    assert abs((now_utc - parsed.astimezone(dt.timezone.utc)).total_seconds()) < 10


def test_db_path_resolution(monkeypatch, tmp_path):
    monkeypatch.delenv("LANXU_OPS_DB", raising=False)
    assert ops_module._db_path() == ops_module._DEFAULT_DB
    assert ops_module._DEFAULT_DB == (
        Path(ops_module.__file__).resolve().parents[3] / "data" / "lanxu_ops.sqlite3"
    )

    custom = tmp_path / "custom" / "ops.sqlite3"
    monkeypatch.setenv("LANXU_OPS_DB", str(custom))
    assert ops_module._db_path() == custom


def test_missing_parent_directory_is_created(tmp_path, monkeypatch):
    db_path = tmp_path / "nested" / "deeper" / "ops.sqlite3"
    monkeypatch.setenv("LANXU_OPS_DB", str(db_path))
    with TestClient(create_app()) as test_client:
        response = test_client.get("/api/ops/state")
    assert response.status_code == 200
    assert db_path.exists()


# --------------------------------------------------------------------------- #
# review
# --------------------------------------------------------------------------- #
def test_review_creates_order_and_review_event(client):
    response = client.post("/api/ops/orders/石河子/review", json=_review_body())
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"order", "created"}
    assert payload["created"] is True

    order = payload["order"]
    assert set(order) == ORDER_KEYS
    assert order["city"] == "石河子"
    assert order["order_no"] == "WO-1226-001"
    assert order["rank"] == 3
    assert order["aqi"] == pytest.approx(141.4)
    assert order["grade"] == "轻度污染"
    assert order["province"] == "新疆"
    assert order["step"] == 3
    assert order["status"] == "awaiting_issue"
    assert order["operator"] == "林沐"
    assert order["snapshot"] == "2026-12-26"
    assert TS_RE.match(order["started_at"])
    assert TS_RE.match(order["updated_at"])
    assert order["started_at"] == order["updated_at"]
    assert order["issued_at"] is None
    assert order["summary"] is None
    assert order["measures"] == []

    assert client.get("/api/ops/orders/石河子").json() == order

    state = client.get("/api/ops/state").json()
    assert state["orders"] == [order]
    assert state["counts"] == {"reviewed": 1, "awaiting_issue": 1, "issued": 0}
    assert len(state["events"]) == 1
    event = state["events"][0]
    assert set(event) == EVENT_KEYS
    assert isinstance(event["id"], int)
    assert event["city"] == "石河子"
    assert event["order_no"] == "WO-1226-001"
    assert event["kind"] == "review_ready"
    assert event["at"] == order["updated_at"]
    assert event["actor"] == "值班组"
    assert event["text"] == "石河子研判已推进至第 3 步，3 条管控建议待签发。"


def test_review_defaults(client):
    minimal = {"order_no": "WO-2", "rank": 7, "aqi": 88, "grade": "良"}
    response = client.post("/api/ops/orders/克拉玛依/review", json=minimal)
    assert response.status_code == 200
    order = response.json()["order"]
    assert order["operator"] == "林沐"
    assert order["province"] == ""
    assert order["snapshot"] == ""
    assert isinstance(order["aqi"], float) and order["aqi"] == pytest.approx(88.0)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("order_no", "ab"),            # 2 < 3
        ("order_no", "x" * 25),        # 25 > 24
        ("order_no", 123),             # 类型错误
        ("rank", 0),
        ("rank", 10001),
        ("rank", "not-an-int"),
        ("aqi", "not-a-float"),
        ("grade", ""),
        ("grade", "x" * 21),
        ("province", "x" * 41),
        ("operator", "x" * 21),
        ("snapshot", "x" * 11),
    ],
)
def test_review_validation_422(client, field, value):
    body = _review_body()
    body[field] = value
    response = client.post("/api/ops/orders/石河子/review", json=body)
    assert response.status_code == 422, (field, value, response.text)
    assert client.get("/api/ops/state").json() == {
        "orders": [], "events": [], "counts": EMPTY_COUNTS,
    }


@pytest.mark.parametrize("missing", ["order_no", "rank", "aqi", "grade"])
def test_review_missing_required_field_422(client, missing):
    body = _review_body()
    body.pop(missing)
    assert client.post("/api/ops/orders/石河子/review", json=body).status_code == 422


def test_city_path_validation(client):
    long_city = "城" * 31
    assert client.post(f"/api/ops/orders/{long_city}/review", json=_review_body()).status_code == 422
    assert client.get(f"/api/ops/orders/{long_city}").status_code == 422
    assert client.post(f"/api/ops/orders/{long_city}/issue", json=_issue_body()).status_code == 422
    # 仅空白的城市名也视为空
    assert client.post("/api/ops/orders/%20/review", json=_review_body()).status_code == 422
    assert client.get("/api/ops/orders/%20").status_code == 422
    assert client.get("/api/ops/state").json()["orders"] == []


def test_review_accepts_boundary_values(client):
    city = "城" * 30
    body = {
        "order_no": "W" * 24,
        "rank": 10000,
        "aqi": 0.0,
        "grade": "级" * 20,
        "province": "省" * 40,
        "operator": "员" * 20,
        "snapshot": "2026-12-26",
    }
    response = client.post(f"/api/ops/orders/{city}/review", json=body)
    assert response.status_code == 200, response.text
    order = response.json()["order"]
    assert order["city"] == city
    assert order["order_no"] == "W" * 24
    assert order["rank"] == 10000
    assert order["grade"] == "级" * 20
    assert order["province"] == "省" * 40
    assert order["operator"] == "员" * 20
    assert order["snapshot"] == "2026-12-26"

    minimum = {"order_no": "abc", "rank": 1, "aqi": 1.0, "grade": "优"}
    assert client.post("/api/ops/orders/甲/review", json=minimum).status_code == 200


def test_review_repeat_is_idempotent(client, clock):
    clock.extend([
        "2026-12-26T19:00:00+08:00",
        "2026-12-26T21:00:00+08:00",  # 若重复 review 错误地调用 _now，时间戳会变成这个
    ])
    first = _review(client, "石河子")
    assert first["created"] is True
    state_before = client.get("/api/ops/state").json()
    assert state_before["orders"] == [first["order"]]
    assert len(state_before["events"]) == 1

    changed = _review_body(
        order_no="WO-OTHER-999", rank=99, aqi=55.5, grade="良",
        province="别省", operator="他人", snapshot="2030-01-01",
    )
    response = client.post("/api/ops/orders/石河子/review", json=changed)
    assert response.status_code == 200
    assert response.json() == {"order": first["order"], "created": False}
    assert client.get("/api/ops/state").json() == state_before


# --------------------------------------------------------------------------- #
# issue：409 与校验
# --------------------------------------------------------------------------- #
def test_issue_before_review_returns_409(client):
    response = client.post("/api/ops/orders/石河子/issue", json=_issue_body())
    assert response.status_code == 409
    assert response.json() == {"detail": NOT_REVIEWED_DETAIL}
    assert isinstance(response.json()["detail"], str)
    assert client.get("/api/ops/state").json() == {
        "orders": [], "events": [], "counts": EMPTY_COUNTS,
    }
    assert client.get("/api/ops/orders/石河子").status_code == 404


def test_issue_blocked_when_order_step_below_three(client, ops_db):
    _review(client, "石河子")
    _db_execute(ops_db, "UPDATE orders SET step = 2 WHERE city = ?", ("石河子",))
    before = client.get("/api/ops/state").json()

    response = client.post("/api/ops/orders/石河子/issue", json=_issue_body())
    assert response.status_code == 409
    assert response.json() == {"detail": NOT_REVIEWED_DETAIL}

    after = client.get("/api/ops/state").json()
    assert after["events"] == before["events"]  # 没有追加 issued 动态
    row = after["orders"][0]
    assert row["step"] == 2
    assert row["status"] == "awaiting_issue"
    assert row["issued_at"] is None
    assert row["summary"] is None
    assert row["measures"] == []


@pytest.mark.parametrize(
    "bad",
    [
        {"summary": "太短"},
        {"summary": "x" * 19},
        {"summary": " " * 30},
        {"summary": " " + "x" * 18 + " "},   # 原始 20 字符，strip 后 18 → 422
        {"summary": "x" * 1201},
        {"summary": 123},
        {"measures": []},
        {"measures": ["x"] * 9},
        {"measures": ["好"]},
        {"measures": [" 好 "]},               # strip 后 1 字符
        {"measures": ["x" * 101]},
        {"measures": ["有效建议", "x"]},
        {"measures": "单条建议"},
        {"measures": ["有效建议", 123]},
        {"operator": ""},
        {"operator": "   "},
        {"operator": "x" * 21},
    ],
)
def test_issue_validation_422(client, bad):
    _review(client, "石河子")
    body = _issue_body()
    body.update(bad)
    response = client.post("/api/ops/orders/石河子/issue", json=body)
    assert response.status_code == 422, (bad, response.text)

    state = client.get("/api/ops/state").json()
    order = state["orders"][0]
    assert order["step"] == 3
    assert order["status"] == "awaiting_issue"
    assert order["issued_at"] is None
    assert order["summary"] is None
    assert order["measures"] == []
    assert len(state["events"]) == 1
    assert state["counts"] == {"reviewed": 1, "awaiting_issue": 1, "issued": 0}


@pytest.mark.parametrize("missing", ["summary", "measures"])
def test_issue_missing_required_field_422(client, missing):
    _review(client, "石河子")
    body = _issue_body()
    body.pop(missing)
    assert client.post("/api/ops/orders/石河子/issue", json=body).status_code == 422


def test_issue_accepts_boundary_values(client, clock):
    clock.extend(["2026-12-26T19:00:00+08:00", "2026-12-26T19:10:00+08:00"])
    _review(client, "石河子")

    summary = "甲" * 20
    measures = ["乙" * 2] + ["丙" * 100] + ["丁" * 5] * 6  # 8 条
    body = {
        "summary": "  " + summary + "  ",
        "measures": ["  " + item + "  " for item in measures],
        "operator": "签" * 20,
    }
    response = client.post("/api/ops/orders/石河子/issue", json=body)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["created"] is True
    assert payload["order"]["summary"] == summary
    assert payload["order"]["measures"] == measures
    assert payload["order"]["operator"] == "签" * 20
    assert payload["order"]["issued_at"] == "2026-12-26T19:10:00+08:00"
    assert payload["event"]["text"] == "石河子研判简报已签发，8 条管控建议已归档。"


# --------------------------------------------------------------------------- #
# issue：成功、幂等、状态
# --------------------------------------------------------------------------- #
def test_issue_success_updates_order_and_writes_event(client, clock):
    clock.extend(["2026-12-26T19:30:00+08:00", "2026-12-26T19:45:00+08:00"])
    created_order = _review(client, "石河子")["order"]
    review_event = client.get("/api/ops/state").json()["events"][0]

    body = {
        "summary": "  " + VALID_SUMMARY + "  ",
        "measures": ["  " + item + "  " for item in VALID_MEASURES],
        "operator": " 王敏 ",
    }
    response = client.post("/api/ops/orders/石河子/issue", json=body)
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"order", "event", "created"}
    assert payload["created"] is True

    order = payload["order"]
    assert order["city"] == "石河子"
    assert order["order_no"] == "WO-1226-001"
    assert order["rank"] == 3
    assert order["aqi"] == pytest.approx(141.4)
    assert order["grade"] == "轻度污染"
    assert order["province"] == "新疆"
    assert order["snapshot"] == "2026-12-26"
    assert order["step"] == 4
    assert order["status"] == "issued"
    assert order["operator"] == "王敏"
    assert order["started_at"] == created_order["started_at"]
    assert order["issued_at"] == "2026-12-26T19:45:00+08:00"
    assert order["updated_at"] == "2026-12-26T19:45:00+08:00"
    assert order["summary"] == VALID_SUMMARY
    assert order["measures"] == list(VALID_MEASURES)

    event = payload["event"]
    assert set(event) == EVENT_KEYS
    assert isinstance(event["id"], int) and event["id"] > review_event["id"]
    assert event["city"] == "石河子"
    assert event["order_no"] == "WO-1226-001"
    assert event["kind"] == "issued"
    assert event["at"] == "2026-12-26T19:45:00+08:00"
    assert event["actor"] == "王敏"
    assert event["text"] == "石河子研判简报已签发，3 条管控建议已归档。"

    assert client.get("/api/ops/orders/石河子").json() == order
    state = client.get("/api/ops/state").json()
    assert state["orders"] == [order]
    assert state["events"] == [event, review_event]
    assert state["counts"] == {"reviewed": 0, "awaiting_issue": 0, "issued": 1}

    # 已签发后再 review：原样返回第 4 步工单，不改时间戳、不追加动态
    again = client.post(
        "/api/ops/orders/石河子/review",
        json=_review_body(order_no="WO-NEW-000", rank=88, aqi=66.6, grade="良"),
    )
    assert again.status_code == 200
    assert again.json() == {"order": order, "created": False}
    assert client.get("/api/ops/state").json() == state


def test_issue_repeat_is_idempotent(client, clock):
    clock.extend([
        "2026-12-26T19:30:00+08:00",
        "2026-12-26T19:45:00+08:00",
        "2026-12-26T22:00:00+08:00",  # 若重复 issue 错误地刷新时间戳会变成这个
    ])
    _review(client, "石河子")
    first = client.post("/api/ops/orders/石河子/issue", json=_issue_body())
    assert first.status_code == 200
    first_payload = first.json()
    assert first_payload["created"] is True
    state_before = client.get("/api/ops/state").json()

    different = _issue_body(
        summary="这是一段完全不同的研判简报摘要，长度同样满足二十个字符以上的要求。",
        measures=["另一条管控建议"],
        operator="另一签发人",
    )
    response = client.post("/api/ops/orders/石河子/issue", json=different)
    assert response.status_code == 200
    assert response.json() == {
        "order": first_payload["order"],
        "event": first_payload["event"],
        "created": False,
    }
    assert client.get("/api/ops/state").json() == state_before
    assert client.get("/api/ops/orders/石河子").json() == first_payload["order"]


def test_state_counts_and_sorting(client, clock):
    clock.extend([
        "2026-12-26T19:00:00+08:00",
        "2026-12-26T19:01:00+08:00",
        "2026-12-26T19:02:00+08:00",
        "2026-12-26T19:03:00+08:00",
    ])
    _review(client, "石河子", order_no="WO-A-001", rank=3)
    _review(client, "乌鲁木齐", order_no="WO-B-001", rank=1)
    _review(client, "克拉玛依", order_no="WO-C-001", rank=2)
    issued = client.post("/api/ops/orders/乌鲁木齐/issue", json=_issue_body())
    assert issued.status_code == 200

    state = client.get("/api/ops/state").json()
    # 已签发（19:03）的乌鲁木齐应排到最前
    assert [o["city"] for o in state["orders"]] == ["乌鲁木齐", "克拉玛依", "石河子"]
    assert [o["updated_at"] for o in state["orders"]] == [
        "2026-12-26T19:03:00+08:00",
        "2026-12-26T19:02:00+08:00",
        "2026-12-26T19:00:00+08:00",
    ]
    assert [o["step"] for o in state["orders"]] == [4, 3, 3]
    assert state["counts"] == {"reviewed": 2, "awaiting_issue": 2, "issued": 1}

    assert [e["kind"] for e in state["events"]] == [
        "issued", "review_ready", "review_ready", "review_ready",
    ]
    assert [e["city"] for e in state["events"]] == [
        "乌鲁木齐", "克拉玛依", "乌鲁木齐", "石河子",
    ]
    assert [e["at"] for e in state["events"]] == [
        "2026-12-26T19:03:00+08:00",
        "2026-12-26T19:02:00+08:00",
        "2026-12-26T19:01:00+08:00",
        "2026-12-26T19:00:00+08:00",
    ]
    ids = [e["id"] for e in state["events"]]
    assert ids == sorted(ids, reverse=True)


def test_events_newest_first_and_limited_to_50(client, clock):
    base = dt.datetime(2026, 12, 26, 19, 0, 0, tzinfo=dt.timezone(dt.timedelta(hours=8)))
    clock.extend((base + dt.timedelta(seconds=i)).isoformat(timespec="seconds") for i in range(52))
    for i in range(52):
        payload = _review(client, f"测试城{i:02d}", order_no=f"WO-{i:04d}-X", rank=i + 1)
        assert payload["created"] is True

    state = client.get("/api/ops/state").json()
    assert len(state["orders"]) == 52
    assert state["counts"] == {"reviewed": 52, "awaiting_issue": 52, "issued": 0}
    assert len(state["events"]) == 50
    events = state["events"]
    # 最新 50 条：创建顺序 51..2 的 50 个城市（最早的两个被截掉）
    assert [e["city"] for e in events] == [f"测试城{i:02d}" for i in range(51, 1, -1)]
    ids = [e["id"] for e in events]
    assert ids == sorted(ids, reverse=True)
    assert all(TS_RE.match(e["at"]) for e in events)


# --------------------------------------------------------------------------- #
# reset / 持久化 / 503 / OpenAPI
# --------------------------------------------------------------------------- #
def test_reset_clears_everything(client, ops_db):
    assert client.post("/api/ops/reset").json() == {"ok": True, "cleared": 0}
    _review(client, "石河子")
    _review(client, "乌鲁木齐", order_no="WO-B-002")
    assert client.post("/api/ops/orders/石河子/issue", json=_issue_body()).status_code == 200
    assert client.get("/api/ops/state").json()["counts"]["issued"] == 1

    response = client.post("/api/ops/reset")
    assert response.status_code == 200
    assert response.json() == {"ok": True, "cleared": 2}
    assert client.get("/api/ops/state").json() == {
        "orders": [], "events": [], "counts": EMPTY_COUNTS,
    }
    assert client.get("/api/ops/orders/石河子").status_code == 404
    assert _db_scalar(ops_db, "SELECT COUNT(*) FROM orders") == 0
    assert _db_scalar(ops_db, "SELECT COUNT(*) FROM events") == 0

    # 清空后可以重新 review，旧动态不残留
    again = _review(client, "石河子")
    assert again["created"] is True
    state = client.get("/api/ops/state").json()
    assert [o["city"] for o in state["orders"]] == ["石河子"]
    assert [e["kind"] for e in state["events"]] == ["review_ready"]
    assert state["counts"] == {"reviewed": 1, "awaiting_issue": 1, "issued": 0}
    assert client.post("/api/ops/orders/乌鲁木齐/issue", json=_issue_body()).status_code == 409


def test_persists_across_fresh_app_and_client(ops_db, clock):
    clock.extend(["2026-12-26T19:30:00+08:00", "2026-12-26T19:45:00+08:00"])
    with TestClient(create_app()) as first:
        assert first.post("/api/ops/reset").json()["ok"] is True
        assert first.post("/api/ops/orders/石河子/review", json=_review_body()).status_code == 200
        assert first.post("/api/ops/orders/石河子/issue", json=_issue_body()).status_code == 200
        before = first.get("/api/ops/state").json()

    assert ops_db.exists()
    with TestClient(create_app()) as second:
        after = second.get("/api/ops/state").json()
        assert after == before
        assert second.get("/api/ops/orders/石河子").json() == before["orders"][0]
        assert after["counts"] == {"reviewed": 0, "awaiting_issue": 0, "issued": 1}

    assert _db_scalar(ops_db, "SELECT COUNT(*) FROM orders") == 1
    assert _db_scalar(ops_db, "SELECT COUNT(*) FROM events") == 2


def test_db_operational_error_returns_503_without_traceback(tmp_path, monkeypatch):
    # 指向目录而不是文件：SQLite 打开失败（OperationalError）
    monkeypatch.setenv("LANXU_OPS_DB", str(tmp_path))
    with TestClient(create_app()) as test_client:
        requests = [
            ("get", "/api/ops/state", {}),
            ("get", "/api/ops/orders/石河子", {}),
            ("post", "/api/ops/orders/石河子/review", {"json": _review_body()}),
            ("post", "/api/ops/orders/石河子/issue", {"json": _issue_body()}),
            ("post", "/api/ops/reset", {}),
        ]
        for method, path, kwargs in requests:
            response = getattr(test_client, method)(path, **kwargs)
            assert response.status_code == 503, (method, path, response.text)
            assert response.json() == {"detail": ops_module._DB_ERROR_DETAIL}
            assert "Traceback" not in response.text


def test_unwritable_db_parent_returns_503(tmp_path, monkeypatch):
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    monkeypatch.setenv("LANXU_OPS_DB", str(blocker / "ops.sqlite3"))
    with TestClient(create_app()) as test_client:
        response = test_client.get("/api/ops/state")
    assert response.status_code == 503
    assert response.json() == {"detail": ops_module._DB_ERROR_DETAIL}
    assert "Traceback" not in response.text


def test_openapi_documents_ops_routes(client):
    spec = client.get("/openapi.json").json()
    operations = [
        ("get", "/api/ops/state"),
        ("post", "/api/ops/orders/{city}/review"),
        ("post", "/api/ops/orders/{city}/issue"),
        ("get", "/api/ops/orders/{city}"),
        ("post", "/api/ops/reset"),
    ]
    for method, path in operations:
        operation = spec["paths"][path][method]
        assert operation["tags"] == ["lanxu-ops"]
        assert operation["summary"]
        assert operation["description"]

    reset_description = spec["paths"]["/api/ops/reset"]["post"]["description"]
    assert "演示" in reset_description and "测试" in reset_description
