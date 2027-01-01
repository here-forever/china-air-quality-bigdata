# 后端接口说明（Web 系统）

服务底座是单文件 duckdb（`data/airq.duckdb`），由 `scripts/10_load_db.py` 从 parquet 生成：

| 表 | 行数 | 用途 |
|---|---|---|
| `obs` | 5.44 亿 | 小时级原始观测，`(d, year, city, type, hour, value)`，按 `city,type,d` 排序利于 zonemap 裁剪 |
| `daily` | 约 2500 万 | 城市-日聚合，接口默认查这张 |
| `coverage` | 169 万 | 城市-日覆盖度，用于"数据可得性" |
| `v_national_year` / `v_national_month` | 视图 | 全国均值 |

启动：

```powershell
python scripts/10_load_db.py        # 首次：灌库（约 10 分钟）
python scripts/11_serve.py          # http://127.0.0.1:8000
python scripts/11_serve.py --reload # 开发热重载
```

- 看板：<http://127.0.0.1:8000/>
- Swagger：<http://127.0.0.1:8000/docs>（模型由 pydantic 生成，可在线调试）
- 所有接口前缀 `/api`，错误统一返回 `{"detail": "..."}`；参数错误 422，查不到 404，底座缺失 503。

## 接口清单

### `GET /api/health`

```json
{"status":"ok","version":"0.3.0","db":"...airq.duckdb","obs_rows":543714004,"daily_rows":23435769}
```

### `GET /api/meta`

数据窗口与维度清单。前端启动时拉一次。

```json
{"date_min":"2014-05-13","date_max":"2026-12-11","days":4567,
 "cities":["七台河","三亚",...],"types":["AQI","CO","CO_24h",...],"years":[2014,...,2026]}
```

### `GET /api/cities?q=武&limit=100`

城市列表（模糊搜索），带首末日与 PM2.5 均值。

```json
[{"city":"武汉","first_date":"2014-05-13","last_date":"2026-12-11","days":4567,"pm25":46.2}]
```

### `GET /api/series?city=北京&type=PM2.5&freq=monthly&start=2014-01-01&end=2026-12-31`

单城市序列，`freq=daily|monthly|yearly`；`daily` 必须给 `city`。单次上限 12000 点。

```json
{"city":"北京","type":"PM2.5","freq":"monthly","points":[{"t":"2014-05","v":61.2}, ...]}
```

### `GET /api/national?type=PM2.5&freq=yearly`

全国均值序列（`yearly` 或 `monthly`）。

### `GET /api/ranking?type=PM2.5&year=2025&order=desc&limit=20&min_days=300`

某年城市排名。`min_days` 是"该年至少有多少天有效数据"，避免半年报数据的城市混进榜单。

```json
{"type":"PM2.5","year":2025,"order":"desc",
 "items":[{"city":"和田","value":68.4,"days":340}, ...]}
```

### `GET /api/coverage?year=2025`

逐年覆盖率（来自 `02_build` 的覆盖表）。

```json
[{"year":2025,"city_days":136500,"cities":375,"hours_expected":48476250,
  "hours_valid":38779544,"valid_ratio":0.8}]
```

### `POST /api/analysis/did`

实时计算 DID（数据来自 `daily` 表，单次约 1–3 秒）。

```json
// 请求
{"treatment":"武汉","event":"2020-01-23","pre":30,"post":30,
 "metric":"PM2.5","placebos":300,"controls":null}

// 响应
{"treatment":"武汉","control_cities":363,"event":"2020-01-23","pre":30,"post":30,
 "metric":"PM2.5","diff_before":21.8,"diff_after":15.5,"effect":-6.01,
 "ci_low":-7.36,"ci_high":-4.5,"effect_pct":-0.09,"placebo_p":0.644}
```

`controls=null` 表示用全国其余城市作对照组；传城市数组则指定对照组。`placebo_p` 是随机伪处理组的置换检验 p 值 —— 大于 0.1 说明效应与"随机挑一个城市"区分不开。

注意：接口默认对照组含湖北城市（脚本 `08_did.py` 会剔除湖北 14 城）。要复现脚本结果，请显式传 `controls`。

### `POST /api/analysis/yoy-did`

同比 DID：用基年（默认 2019）同一窗口再扣一次趋势，单次约 0.4 秒。窗口对齐方式 `align`：

- `cny`：按"距春节天数"对齐，2020-01-23（除夕前两天）对应 2019-02-03；
- `calendar`：按公历月日对齐，对应 2019-01-23。

```json
// 请求
{"treatment":"武汉","event":"2020-01-23","base_year":2019,"align":"cny",
 "pre":30,"post":30,"metric":"PM2.5","placebos":300,"controls":null}

// 响应（节选）
{"treatment":"武汉","control_cities":365,"event":"2020-01-23","base_event":"2019-02-03",
 "align":"cny","metric":"PM2.5","did_current":-5.973,"did_base":-26.35,
 "yoy_effect":20.377,"ci_low":17.962,"ci_high":22.549,"placebo_p":0.3,
 "points":[{"rel":-30,"gap_current":13.6,"gap_base":16.17}, "…共 60 个点"]}
```

`did_current` 是本年的 DID、`did_base` 是基年窗口的 DID，`yoy_effect = did_current - did_base`。`points` 是两年同一相对窗口的组间差（画 `fig_did_yoy.png` 用）。

> 判读提醒：该设计对基年/对齐方式非常敏感（同一事件可给出 −11 ~ +21 的估计），且实测安慰剂检验全部不显著。接口只负责算，不负责替结论背书——报告里应按"识别边界 + 稳健性"口径写。

### `GET /api/analysis/quality`

把 `04/05/07/08` 已产出的 CSV 汇总成一个响应（AQI 自洽率、插补 RMSE、预测指标、DID 表），供"分析结论"页直接渲染。

### `GET /api/hourly?city=北京&type=PM2.5&date=2024-06-01`

单城市单日 24 小时曲线；`date` 缺省取该城最新一天。

```json
{"city":"北京","type":"PM2.5","date":"2024-06-01",
 "points":[{"t":"00:00","v":10.0},{"t":"01:00","v":12.0}, "…共 24 点，缺报小时 v=null"]}
```

### `GET /api/profile?city=北京&type=PM2.5&year=2024`

逐小时（0–23 点）的平均浓度，用来展示"早高峰 / 凌晨低值"的日变化形态；`year` 省略则用全部年份。

### `GET /api/predict?city=北京&type=PM2.5`

未来 24 小时逐小时预测（LightGBM 模型在线推理，约 20 ms）。模型文件 `results/models/pm2.5_h24.joblib` 不存在时返回 **503**，提示先跑 `scripts/12_train_model.py`。

```json
{"city":"北京","type":"PM2.5","hours":24,"method":"lgbm",
 "trained_at":"2026-12-12T11:02:46","window":["2024-01-01","2025-12-31"],
 "metrics":{"rmse":30.51,"persistence_rmse":35.86,"skill":0.149,"r2":0.208},
 "anchor":{"t":"2026-12-11 23","v":66.0},
 "points":[{"t":"2026-12-12 00","v":61.92}, "…"],
 "persistence":[{"t":"2026-12-12 00","v":66.0}, "…"]}
```

`anchor` 是最后一条实测，`persistence` 是"一直保持 anchor 值"的基线，前端把它画成虚线，一眼能看出模型是否比"什么都不做"强。

### 大屏接口（`web/index.html` 使用）

#### `GET /api/geo/china`

省级边界 GeoJSON（离线预处理结果，`scripts/13_build_geo.py` 产出 `data/geo/china.json`，约 90 KB gzip）。缺文件时返回 404，页面会显示"地图边界缺失"并提示先跑预处理。

#### `GET /api/map?type=AQI&date=2026-12-11`

全国城市当日快照，一次返回地图与 KPI 需要的全部字段。

```json
{"date":"2026-12-11","type":"AQI","limit":100,
 "national":{"mean":54.3,"coverage":334,"exceed":16,"reliable":308,
             "worst":{"city":"石河子","value":141.4},
             "best":{"city":"汕尾","value":12.2}},
 "grades":[{"grade":"优","count":105,"color":"#8fe6d3"}, "…六档"],
 "cities":[{"name":"北京","province":"北京市","lng":116.4,"lat":39.9,
            "value":63.5,"level":1,"grade":"良","color":"#8fe6d3","coverage":14},
           "…391 城"],
 "provinces":[{"name":"河南省","value":68.8}]}
```

#### `GET /api/city/{city}?type=AQI&date=2026-12-11`

右侧悬浮面板：AQI 与等级、全国排位、近 14 天有效天数、实时天气（Open-Meteo，15 分钟缓存，失败返回 null 不影响主数据）、六项污染物、近 30 天 AQI 迷你曲线。

```json
{"city":"北京","date":"2026-12-11","type":"AQI",
 "aqi":{"value":63.5,"level":1,"grade":"良","color":"#8fe6d3"},
 "rank":{"position":115,"total":334},
 "coverage":{"valid":14,"expected":14},
 "weather":{"temp":-1.9,"humidity":63,"wind":15.2,"desc":"晴","cached":false},
 "pollutants":[{"type":"PM2.5","value":46.4,"limit":75,"pct":0.62}, "…六项"],
 "spark":[{"t":"2026-11-12","v":30.1}, "…30 点"]}
```

#### `GET /api/timeline?type=AQI&days=180`

底部时间轴：最近 N 天全国日均序列（缺日给出 null），前端滑块/播放逐日切换地图与面板。

#### `GET /api/stations?type=AQI&date=…&order=desc&limit=24`

监测站点榜：按浓度排序，返回城市名、省份、数值、等级、有效天数。

#### `GET /api/alerts?type=PM2.5&limit=40`

预警列表：取当日各城市值与该指标国标比较（AQI 100、PM2.5 75、PM10 150、NO2 80、SO2 150、CO 4、O₃8h 160），按浓度降序返回前 `limit` 条，附 `total` 与 `limit` 字段。

#### `GET /api/ask?q=…&type=PM2.5`

AI 分析助手：**本地规则引擎**，不是 LLM。识别问句里的指标（PM2.5/PM10/臭氧/NO₂/CO）、城市与显式日期；未提指标时用 `type` 兜底，未提日期用该指标最新一天。按关键词分派到总览、城市详情、最差城市、超标预警、趋势、封控 DID 六类模板，答案与表格全部来自本库 SQL。

```json
{"answer":"2026-12-11 全国 334 个城市 PM2.5 均值 37.1，15 个城市超过限值 75，最重的是 石河子（109）。",
 "table":{"title":"…","columns":["…"],"rows":[["…"]]},
 "followups":["今天全国 AQI 多少","PM2.5 最差的城市","北京近 30 天趋势"]}
```

#### `GET /api/reports`

回溯"报表"页：列出 `results/tables`、`results/figures`、`results/models` 下的产物，给出大小与直接下载地址。

## 岚序值班流程接口 `/api/ops`（第二阶段）

岚序的服务端值班台账：工单、事件与研判/签发状态持久化在本地 SQLite（默认 `data/lanxu_ops.sqlite3`，WAL；可用环境变量 `LANXU_OPS_DB` 覆盖，测试即用临时库）。实现见 `src/airq/api/ops.py`，路由随主应用注册，OpenAPI 标签为 `lanxu-ops`。所有错误统一 `{"detail": "…"}`；参数校验 422，无工单 404，未完成前三步就签发 409，SQLite/文件异常 503（中文 detail、不含堆栈）。

| 方法与路径 | 说明 |
|---|---|
| `GET /api/ops/state` | 台账全量状态：`{"orders": [...], "events": [...], "counts": {"reviewed": n, "awaiting_issue": n, "issued": n}}`。orders 含 step 3 `awaiting_issue` 与 step 4 `issued`；events 按 `at DESC, id DESC`，最多 50 条。`reviewed` 与 `awaiting_issue` 均统计第 3 步（待签发）工单。 |
| `POST /api/ops/orders/{city}/review` | 创建或原样返回工单（幂等：已存在时 `created=false`，不更新时间/不新增事件）→ `step=3`、`status="awaiting_issue"`，写入 `review_ready` 事件。请求体：`order_no`（3–24）、`rank`（正整数）、`aqi`（数值）、`grade`（1–20）、`province`（≤40）、`operator`（≤20，默认“林沐”）、`snapshot`（≤10）。 |
| `POST /api/ops/orders/{city}/issue` | 要求已有前三步（否则 409）→ 写入 `summary`（去首尾空白 20–1200 字）、`measures`（1–8 条、每条 2–100 字）、`operator`（1–20 字），置 `step=4`、`status="issued"`、`issued_at`，写入 `issued` 事件。已签发再次调用幂等：`created=false`，返回同一工单与已有事件，不新增事件。 |
| `GET /api/ops/orders/{city}` | 单城工单；无记录 404（`该城市暂无值班工单。`）。 |
| `POST /api/ops/reset` | **仅本地演示与测试维护**：清空 orders/events 并归零计数（不重置 AUTOINCREMENT 序列）。生产/公网部署应移除或加管理员鉴权。 |

工单对象字段：`city, order_no, rank, aqi, grade, province, step, status, operator, snapshot, started_at, updated_at, issued_at, summary, measures`；时间均为带 `+08:00` 的 ISO 字符串，来自本机 `_now()`。事件字段：`id, city, order_no, kind`（`review_ready` / `issued`）、`at, actor, text`。

示例（`review` 后紧接 `issue`，`operator="王敏"`）：

```json
{"order": {"city": "石河子", "order_no": "WO-1211-001", "rank": 1, "aqi": 141.4,
  "grade": "轻度污染", "province": "新疆", "step": 4, "status": "issued",
  "operator": "王敏", "snapshot": "2026-12-26", "started_at": "2026-12-26T19:45:00+08:00",
  "updated_at": "2026-12-26T20:05:00+08:00", "issued_at": "2026-12-26T20:05:00+08:00",
  "summary": "受西北沙尘回流影响，石河子 PM2.5 浓度短时升高，建议加强道路扬尘与工业源巡查，并做好公众健康提示。",
  "measures": ["加强施工工地与道路扬尘管控", "对重点工业企业开展错峰生产与排放核查", "发布健康防护提示并加密监测频次"]},
 "event": {"id": 2, "city": "石河子", "order_no": "WO-1211-001", "kind": "issued",
  "at": "2026-12-26T20:05:00+08:00", "actor": "王敏",
  "text": "石河子研判简报已签发，3 条管控建议已归档。"},
 "created": true}
```

说明：以上是示例值；实际 `order_no / rank / snapshot` 由岚序前端按快照生成，`started_at / issued_at` 取服务端本机时间（与监测快照日 2026-12-11 独立）。该接口不做登录/角色/审批，属于本机演示流程；测试见 `tests/test_ops.py`（56 项）。

## 设计取舍

1. **不走 ORM**：数据是分析型宽表，ORM 只会添麻烦；SQL 统一收在 `services.py`，方便加 `EXPLAIN` 和复用。
2. **每请求一个只读连接**：duckdb 2.x 支持同进程多 reader 并发打开，开销约 1 ms，比连接池加锁简单，也不会串行化请求。
3. **小时级只开单日**：`series` 只到日/月/年；小时明细走 `/api/hourly`（限定 city+date，最多 24 点），避免一次返回几十万点。
4. **DID 放服务端**：计算逻辑与 `scripts/08_did.py` 共用 `airq.did`，网页和命令行结果一致，报告可复现。
5. **静态前端零依赖**：看板 `web/index.html` 与记录簿 `web/ledger.html` 都是手写 SVG/原生 JS + 内联样式，不引 CDN、无构建器；基础快照与资产全部本地，断网时仍可浏览（答辩现场网络不可控时很关键）。二阶段的研判/签发/台账与城市档案需要同源本地 FastAPI 服务，流程数据落本地 SQLite。
6. **地图离线预处理**：省级边界只在构建时抓一次并落成 `data/geo/china.json`，运行时零外网依赖；`geo/china` 未知时页面降级提示，而不是白屏。
7. **实时天气不阻断主数据**：`/api/city` 里天气是"锦上添花"，Open-Meteo 超时/无网时 `weather=null`，面板照常渲染 AQI 与污染物。

## 后续可加

- （已实现）`POST /api/analysis/yoy-did`：2020 vs 2019 同比 DID；
- 预测多指标（PM10/NO2/O₃）与多步长（48h/72h）：需要按指标重训模型；
- 值班流程的登录/角色、签批留痕、CSRF/限流与正式数据库：当前 `/api/ops` 明确为单机演示台账，公网部署前必须补齐；
- 鉴权与限流：目前是单机教学服务，未做鉴权，部署到公网前必须加。
