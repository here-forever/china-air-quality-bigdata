"""FastAPI 应用装配。

  python scripts/11_serve.py --reload

- /           静态看板（web/index.html，无外部 CDN 依赖，离线可用）
- /api/*      JSON 接口
- /docs       Swagger（pydantic 模型自动生成）
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from airq.api import __version__
from airq.api.ops import router as ops_router
from airq.api.routes import router
from airq.api.services import NotFound

WEB_DIR = Path(__file__).resolve().parents[3] / "web"
RESULTS_DIR = Path(__file__).resolve().parents[3] / "results"


def create_app() -> FastAPI:
    app = FastAPI(
        title="中国空气质量数据服务",
        version=__version__,
        description="基于 quotsoft 城市小时级数据（2014–2026，5.44 亿行）的查询与分析接口。",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # 省界 GeoJSON 约 0.36 MB、地图快照 40 KB 级，gzip 后小一半以上
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.include_router(router)
    app.include_router(ops_router)

    @app.exception_handler(NotFound)
    async def _not_found(_: Request, exc: NotFound):  # noqa: ANN001
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(RuntimeError)
    async def _runtime(_: Request, exc: RuntimeError):  # noqa: ANN001
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    if RESULTS_DIR.exists():
        app.mount("/files", StaticFiles(directory=str(RESULTS_DIR)), name="files")

    if WEB_DIR.exists():
        app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")

    return app


app = create_app()
