"""岚序值班台 · 值班工单与研判简报签发的本地持久化 API。

业务边界
--------
- ``POST /api/ops/orders/{city}/review``：把城市工单推进到第 3 步「待签发」，
  写入一条 ``review_ready`` 值班动态；只推进流程，不改写任何监测数值。
- ``POST /api/ops/orders/{city}/issue``：把工单推进到第 4 步「已签发」，
  归档研判简报摘要与管控建议，写入一条 ``issued`` 值班动态。

两个写接口都是幂等的：重复请求原样返回已有结果，不刷新时间戳，也不追加动态。

存储
----
SQLite 单文件：优先使用环境变量 ``LANXU_OPS_DB``，未设置时为
``<repo>/data/lanxu_ops.sqlite3``；路径在每次请求时解析（测试可 monkeypatch 环境变量切换）。
每次请求独立连接，进程内用模块级 ``threading.Lock`` 串行化读写；WAL 模式；时间戳统一为
UTC+8 的 ISO 8601（秒精度，如 ``2026-12-26T19:45:00+08:00``）。表在首次访问时按需创建，
不写入任何种子数据。数据库读写失败统一返回 503（中文 detail，不泄漏堆栈）。

维护接口
--------
``POST /api/ops/reset`` 会清空全部 orders 与 events，仅供本地演示与测试重置使用，
不是生产级管理接口。
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException
from fastapi import Path as ApiPath
from pydantic import AfterValidator, BaseModel, Field, field_validator

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_DB = _REPO_ROOT / "data" / "lanxu_ops.sqlite3"
_TZ = timezone(timedelta(hours=8))
_LOCK = threading.Lock()

_DB_ERROR_DETAIL = "值班台账数据库暂时不可用，请稍后重试。"
_DB_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    503: {"description": "值班台账数据库暂不可用（SQLite 读写失败）"}
}

_ORDER_COLUMNS = (
    "city, order_no, rank, aqi, grade, province, step, status, operator, "
    "snapshot, started_at, updated_at, issued_at, summary, measures_json"
)
_EVENT_COLUMNS = "id, city, order_no, kind, at, actor, text"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS orders (
    city TEXT PRIMARY KEY,
    order_no TEXT NOT NULL,
    rank INTEGER NOT NULL,
    aqi REAL NOT NULL,
    grade TEXT NOT NULL,
    province TEXT NOT NULL DEFAULT '',
    step INTEGER NOT NULL DEFAULT 3,
    status TEXT NOT NULL DEFAULT 'awaiting_issue',
    operator TEXT NOT NULL,
    snapshot TEXT NOT NULL DEFAULT '',
    started_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    issued_at TEXT,
    summary TEXT,
    measures_json TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_orders_updated_at ON orders(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_step ON orders(step);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    city TEXT NOT NULL,
    order_no TEXT NOT NULL,
    kind TEXT NOT NULL,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_city_id ON events(city, id DESC);
CREATE INDEX IF NOT EXISTS idx_events_at ON events(at DESC);
"""

router = APIRouter(prefix="/api/ops", tags=["lanxu-ops"])


# --------------------------------------------------------------------------- #
# 时间 / 路径 / 数据库辅助
# --------------------------------------------------------------------------- #
def _now() -> str:
    """当前时间：固定 UTC+8、ISO 8601、秒精度，例如 2026-12-26T19:45:00+08:00。"""
    return datetime.now(_TZ).isoformat(timespec="seconds")


def _db_path() -> Path:
    """在调用时解析 SQLite 路径（便于测试 monkeypatch ``LANXU_OPS_DB``）。"""
    configured = os.environ.get("LANXU_OPS_DB", "").strip()
    if configured:
        return Path(configured).expanduser()
    return _DEFAULT_DB


def _ensure_schema(conn: sqlite3.Connection) -> None:
    """按需建表与索引（CREATE TABLE IF NOT EXISTS，不写种子数据）。"""
    conn.executescript(_SCHEMA_SQL)


def _connect() -> sqlite3.Connection:
    """按请求打开 SQLite 连接并确保表结构存在；使用 WAL 与忙等待。"""
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=5.0, isolation_level=None)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA journal_mode = WAL").fetchone()
        conn.execute("PRAGMA synchronous = NORMAL")
        _ensure_schema(conn)
    except BaseException:
        conn.close()
        raise
    return conn


@contextmanager
def _connection() -> Iterator[sqlite3.Connection]:
    """每次请求独立连接；任何 SQLite / 文件系统错误都转成中文 503。"""
    try:
        conn = _connect()
    except (sqlite3.Error, OSError) as exc:
        raise HTTPException(status_code=503, detail=_DB_ERROR_DETAIL) from exc
    try:
        yield conn
    except (sqlite3.Error, OSError) as exc:
        raise HTTPException(status_code=503, detail=_DB_ERROR_DETAIL) from exc
    finally:
        try:
            conn.close()
        except sqlite3.Error:
            pass


@contextmanager
def _transaction(conn: sqlite3.Connection) -> Iterator[None]:
    """显式写事务：BEGIN IMMEDIATE → COMMIT；异常回滚后继续抛出。"""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    else:
        conn.execute("COMMIT")


def _get_order(conn: sqlite3.Connection, city: str) -> sqlite3.Row | None:
    return conn.execute(
        f"SELECT {_ORDER_COLUMNS} FROM orders WHERE city = ?", (city,)
    ).fetchone()


def _latest_issued_event(conn: sqlite3.Connection, city: str) -> sqlite3.Row | None:
    return conn.execute(
        f"SELECT {_EVENT_COLUMNS} FROM events "
        "WHERE city = ? AND kind = 'issued' ORDER BY id DESC LIMIT 1",
        (city,),
    ).fetchone()


def _order_row(row: sqlite3.Row) -> dict[str, Any]:
    """orders 行 → 契约里的 Order 字典（measures_json 反序列化为 measures 列表）。"""
    try:
        measures = json.loads(row["measures_json"] or "[]")
    except (TypeError, ValueError):
        measures = []
    if not isinstance(measures, list):
        measures = []
    return {
        "city": row["city"],
        "order_no": row["order_no"],
        "rank": int(row["rank"]),
        "aqi": float(row["aqi"]),
        "grade": row["grade"],
        "province": row["province"],
        "step": int(row["step"]),
        "status": row["status"],
        "operator": row["operator"],
        "snapshot": row["snapshot"],
        "started_at": row["started_at"],
        "updated_at": row["updated_at"],
        "issued_at": row["issued_at"],
        "summary": row["summary"],
        "measures": [str(item) for item in measures],
    }


def _event_row(row: sqlite3.Row) -> dict[str, Any]:
    """events 行 → 契约里的 Event 字典。"""
    return {
        "id": int(row["id"]),
        "city": row["city"],
        "order_no": row["order_no"],
        "kind": row["kind"],
        "at": row["at"],
        "actor": row["actor"],
        "text": row["text"],
    }


# --------------------------------------------------------------------------- #
# 请求 / 响应模型
# --------------------------------------------------------------------------- #
def _clean_city(value: str) -> str:
    """路径城市名去首尾空白并拒绝空白值（空串长度约束之外再兜底）。"""
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("城市名不能为空。")
    return cleaned


CityPath = Annotated[
    str,
    ApiPath(min_length=1, max_length=30, description="城市名（1–30 字符）"),
    AfterValidator(_clean_city),
]


class ReviewRequest(BaseModel):
    """进入研判（第 3 步）的请求体。"""

    order_no: str = Field(min_length=3, max_length=24, description="值班工单号，3–24 字符")
    rank: int = Field(ge=1, le=10000, description="全国 AQI 排名，1–10000")
    aqi: float = Field(allow_inf_nan=False, description="当前城市 AQI 数值")
    grade: str = Field(min_length=1, max_length=20, description="空气质量等级，1–20 字符")
    province: str = Field(default="", max_length=40, description="所属省份，最多 40 字符")
    operator: str = Field(default="林沐", max_length=20, description="值班研判员，最多 20 字符")
    snapshot: str = Field(default="", max_length=10, description="数据快照日期，最多 10 字符")


class IssueRequest(BaseModel):
    """研判简报签发（第 4 步）的请求体。"""

    summary: str = Field(description="研判简报摘要（去除首尾空白后 20–1200 字符）")
    measures: list[str] = Field(description="管控建议（1–8 条，每条去除首尾空白后 2–100 字符）")
    operator: str = Field(default="林沐", description="签发人（去除首尾空白后 1–20 字符）")

    @field_validator("summary")
    @classmethod
    def _validate_summary(cls, value: str) -> str:
        cleaned = value.strip()
        if not 20 <= len(cleaned) <= 1200:
            raise ValueError("研判简报摘要去除首尾空白后需为 20–1200 个字符。")
        return cleaned

    @field_validator("measures")
    @classmethod
    def _validate_measures(cls, value: list[str]) -> list[str]:
        if not 1 <= len(value) <= 8:
            raise ValueError("管控建议需为 1–8 条。")
        cleaned: list[str] = []
        for index, item in enumerate(value, start=1):
            text = item.strip()
            if not 2 <= len(text) <= 100:
                raise ValueError(f"第 {index} 条管控建议去除首尾空白后需为 2–100 个字符。")
            cleaned.append(text)
        return cleaned

    @field_validator("operator")
    @classmethod
    def _validate_operator(cls, value: str) -> str:
        cleaned = value.strip()
        if not 1 <= len(cleaned) <= 20:
            raise ValueError("签发人去除首尾空白后需为 1–20 个字符。")
        return cleaned


class Order(BaseModel):
    """值班工单。"""

    city: str
    order_no: str
    rank: int
    aqi: float
    grade: str
    province: str
    step: int
    status: Literal["awaiting_issue", "issued"]
    operator: str
    snapshot: str
    started_at: str
    updated_at: str
    issued_at: str | None = None
    summary: str | None = None
    measures: list[str] = Field(default_factory=list)


class Event(BaseModel):
    """值班动态。"""

    id: int
    city: str
    order_no: str
    kind: Literal["review_ready", "issued"]
    at: str
    actor: str
    text: str


class OpsCounts(BaseModel):
    reviewed: int
    awaiting_issue: int
    issued: int


class OpsState(BaseModel):
    orders: list[Order]
    events: list[Event]
    counts: OpsCounts


class ReviewResponse(BaseModel):
    order: Order
    created: bool


class IssueResponse(BaseModel):
    order: Order
    event: Event | None = None
    created: bool


class ResetResponse(BaseModel):
    ok: bool
    cleared: int


# --------------------------------------------------------------------------- #
# 路由
# --------------------------------------------------------------------------- #
@router.get(
    "/state",
    response_model=OpsState,
    summary="值班台账状态：工单、动态与计数",
    description=(
        "返回全部值班工单（按 updated_at 倒序）、最近 50 条值班动态（最新在前）"
        "以及 reviewed / awaiting_issue / issued 计数。"
        "reviewed 与 awaiting_issue 都统计第 3 步「待签发」工单，issued 统计第 4 步工单；"
        "空库返回空列表与全 0 计数。"
    ),
    responses=_DB_ERROR_RESPONSES,
)
def ops_state():
    with _LOCK, _connection() as conn:
        order_rows = conn.execute(
            f"SELECT {_ORDER_COLUMNS} FROM orders ORDER BY updated_at DESC, rowid DESC"
        ).fetchall()
        event_rows = conn.execute(
            f"SELECT {_EVENT_COLUMNS} FROM events ORDER BY at DESC, id DESC LIMIT 50"
        ).fetchall()
        counts = {"reviewed": 0, "awaiting_issue": 0, "issued": 0}
        for row in conn.execute("SELECT step, COUNT(*) AS n FROM orders GROUP BY step"):
            if int(row["step"]) == 3:
                counts["reviewed"] = counts["awaiting_issue"] = int(row["n"])
            elif int(row["step"]) == 4:
                counts["issued"] = int(row["n"])
    return {
        "orders": [_order_row(row) for row in order_rows],
        "events": [_event_row(row) for row in event_rows],
        "counts": counts,
    }


@router.post(
    "/orders/{city}/review",
    response_model=ReviewResponse,
    summary="进入研判：推进至第 3 步（待签发）",
    description=(
        "为城市创建值班工单并推进到第 3 步，status=awaiting_issue，同时写入一条 "
        "review_ready 值班动态（值班组）。若该城市已有第 3 步或第 4 步工单，则原样返回已有工单 "
        "（created=false），不刷新时间戳、不追加动态。"
    ),
    responses=_DB_ERROR_RESPONSES,
)
def review_order(city: CityPath, body: ReviewRequest):
    with _LOCK, _connection() as conn:
        with _transaction(conn):
            existing = _get_order(conn, city)
            if existing is not None:
                return {"order": _order_row(existing), "created": False}
            now = _now()
            conn.execute(
                "INSERT INTO orders (city, order_no, rank, aqi, grade, province, step, status, "
                "operator, snapshot, started_at, updated_at, issued_at, summary, measures_json) "
                "VALUES (?, ?, ?, ?, ?, ?, 3, 'awaiting_issue', ?, ?, ?, ?, NULL, NULL, '[]')",
                (
                    city,
                    body.order_no,
                    body.rank,
                    body.aqi,
                    body.grade,
                    body.province,
                    body.operator,
                    body.snapshot,
                    now,
                    now,
                ),
            )
            text = f"{city}研判已推进至第 3 步，3 条管控建议待签发。"
            conn.execute(
                "INSERT INTO events (city, order_no, kind, at, actor, text) "
                "VALUES (?, ?, 'review_ready', ?, '值班组', ?)",
                (city, body.order_no, now, text),
            )
            created = _get_order(conn, city)
    return {"order": _order_row(created), "created": True}


@router.post(
    "/orders/{city}/issue",
    response_model=IssueResponse,
    summary="签发研判简报：推进至第 4 步（已签发）",
    description=(
        "校验并归档研判简报摘要与管控建议：工单推进到第 4 步、status=issued，"
        "issued_at=updated_at=now，operator 记为签发人，并写入一条 issued 动态。"
        "尚未完成前三步研判（无工单或 step<3）返回 409；已签发（step=4）时幂等返回已有工单"
        "与最近一条 issued 动态（created=false），不改任何数据。"
        "摘要与每条管控建议在入库前去除首尾空白。"
    ),
    responses={409: {"description": "该城市尚未完成前三步研判。"}, **_DB_ERROR_RESPONSES},
)
def issue_order(city: CityPath, body: IssueRequest):
    with _LOCK, _connection() as conn:
        with _transaction(conn):
            row = _get_order(conn, city)
            if row is None or int(row["step"]) < 3:
                raise HTTPException(status_code=409, detail="该城市尚未完成前三步研判。")
            if int(row["step"]) == 4:
                latest = _latest_issued_event(conn, city)
                return {
                    "order": _order_row(row),
                    "event": _event_row(latest) if latest is not None else None,
                    "created": False,
                }
            now = _now()
            conn.execute(
                "UPDATE orders SET step = 4, status = 'issued', issued_at = ?, updated_at = ?, "
                "summary = ?, measures_json = ?, operator = ? WHERE city = ?",
                (
                    now,
                    now,
                    body.summary,
                    json.dumps(body.measures, ensure_ascii=False),
                    body.operator,
                    city,
                ),
            )
            text = f"{city}研判简报已签发，{len(body.measures)} 条管控建议已归档。"
            cur = conn.execute(
                "INSERT INTO events (city, order_no, kind, at, actor, text) "
                "VALUES (?, ?, 'issued', ?, ?, ?)",
                (city, row["order_no"], now, body.operator, text),
            )
            event_row = conn.execute(
                f"SELECT {_EVENT_COLUMNS} FROM events WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            updated = _get_order(conn, city)
    return {"order": _order_row(updated), "event": _event_row(event_row), "created": True}


@router.get(
    "/orders/{city}",
    response_model=Order,
    summary="查询单个城市的值班工单",
    description="按城市名读取值班工单；该城市尚无工单时返回 404。",
    responses={404: {"description": "该城市暂无值班工单。"}, **_DB_ERROR_RESPONSES},
)
def get_order(city: CityPath):
    with _LOCK, _connection() as conn:
        row = _get_order(conn, city)
    if row is None:
        raise HTTPException(status_code=404, detail="该城市暂无值班工单。")
    return _order_row(row)


@router.post(
    "/reset",
    response_model=ResetResponse,
    summary="清空值班台账（本地演示 / 测试维护）",
    description=(
        "本地演示与测试用的维护接口：在一个事务里删除全部 orders 与 events，"
        "返回 ok 与被清除的工单数 cleared；无请求体，空库调用返回 cleared=0。"
        "仅用于本地重置，请勿在生产环境暴露。"
    ),
    responses=_DB_ERROR_RESPONSES,
)
def reset_ops():
    with _LOCK, _connection() as conn:
        with _transaction(conn):
            cleared = conn.execute("DELETE FROM orders").rowcount
            conn.execute("DELETE FROM events")
    return {"ok": True, "cleared": max(int(cleared), 0)}
