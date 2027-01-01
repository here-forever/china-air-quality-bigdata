"""步骤 11：启动 Web 服务（FastAPI + 静态看板）。

    python scripts/11_serve.py                    # http://127.0.0.1:8000
    python scripts/11_serve.py --port 8080        # 换端口
    python scripts/11_serve.py --reload           # 改代码自动重载（开发用）

接口文档在 /docs，看板在 /。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--reload", action="store_true")
    args = p.parse_args()

    import uvicorn

    uvicorn.run(
        "airq.api.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        app_dir=str(ROOT / "src"),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
