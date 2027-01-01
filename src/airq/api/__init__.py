"""空气质量数据服务：Web 后端（FastAPI）。

模块划分：
  db.py         duckdb 只读连接（每请求一个），以及带缓存的元信息查询
  schemas.py    请求/响应模型（pydantic v2，自动生成 /docs 的 OpenAPI）
  services.py   纯查询函数：SQL 全部集中在这里，便于测试与复用
  routes.py     HTTP 路由
  main.py       app 工厂、CORS、静态看板挂载

启动：
  python scripts/11_serve.py          # 默认 http://127.0.0.1:8000
  python scripts/11_serve.py --port 8080 --reload
"""

__version__ = "0.3.0"
