# 中国城市空气质量时空大数据分析

课程：大数据应用综合实习 II　｜　数据：全国 367+ 城市逐小时空气质量，2014-05-13 起每日更新　｜　代码仓库：<https://github.com/here-forever/china-air-quality-bigdata>

> 实践报告（2027-01-01 定稿）：[实践报告-李嘉雨-202325330112.pdf](实践报告-李嘉雨-202325330112.pdf)（29 页，含统一封面、目录、参考文献与 AI 使用说明）｜可编辑源 [DOCX](实践报告-李嘉雨-202325330112.docx)｜构建说明 [docs/report/README.md](docs/report/README.md)。
>
> 课程要求逐项对照与提交清单见 [docs/课程要求对照.md](docs/课程要求对照.md)。

一句话：**把"每天新增一天、十二年三百多亿个格子"的数据，做成一条能重复跑的数据管道 + 四个能写进报告的分析结果**（覆盖度、异常、缺测插补、逐小时预测、以及一个因果问题）。

---

## 1. 这个项目在做什么

数据是公开的（quotsoft.net 镜像的全国城市逐小时 AQI 数据），但它的价值不在"有没有"，而在**怎么用**：

| 层 | 做什么 | 产物 |
|---|---|---|
| ODS | 按天抓取原始 CSV，校验表头/行数，gzip 存档，记录 manifest | `data/raw/`，约 0.1 MB/天 |
| DWD | 宽表 → 长表，重排成分区 parquet（zstd），可增量合并 | `data/parquet/long/`，约 4 MB/天 |
| 画像 | 覆盖度、城市增减、指标完整率、AQI 自洽性检验 | `results/tables/`、`results/figures/` |
| 建模 | 缺测插补基线对比、未来 N 小时 PM2.5 预测、封控政策 DID | 同上 |

**规模参照**：15 个指标 × 24 小时 × 约 370 城 × 4500 天 ≈ **6 亿个数值**；全量原始 CSV 约 9 GB，gzip 存档 **0.56 GB**（实测 4564 天），parquet 长表 **0.62 GB**（实测 5.44 亿行）。

## 2. 快速开始

环境：Python 3.11+（本项目在 Windows 11 + Python 3.13 上验证，Linux / macOS 同样适用）。依赖见 `requirements.txt`。

```powershell
git clone https://github.com/here-forever/china-air-quality-bigdata.git
cd china-air-quality-bigdata
python -m pip install -r requirements.txt

# 0) 自检（依赖版本、目录、最新数据日期）
python -c "import pandas, numpy, pyarrow, sklearn; print(pandas.__version__)"

# 1) 下载一个季度（约 30 秒）
python scripts/01_download.py --start 2019-12-01 --end 2020-03-31 --workers 8

# 2) 构建长表分区（约 20 秒）
python scripts/02_build.py --start 2019-12-01 --end 2020-03-31 --workers 8

# 3) 数据画像（出一组报告可用图）
python scripts/03_profile.py --start 2019-12-01 --end 2020-03-31

# 4) 质量与口径检验（AQI 自洽性、异常值、卡住序列）
python scripts/04_quality.py --start 2019-12-01 --end 2020-03-31

# 5) 缺测插补基线对比
python scripts/05_impute.py --start 2019-12-01 --end 2020-03-31 --cities 60

# 6) 未来 24 小时 PM2.5 预测
python scripts/07_predict.py --start 2019-12-01 --end 2020-03-31 --cities 40 --test-days 30

# 7) 封控政策 DID（默认：武汉 vs 全国其余城市）
python scripts/08_did.py --event 2020-01-23 --pre 30 --post 30

# 8) （Web 用）训练未来 24h 模型 → results/models/pm2.5_h24.joblib
python scripts/12_train_model.py --start 2024-01-01 --end 2025-12-31 --cities 260
```

所有脚本都是幂等的：重复跑只会补缺，不会重复下载或重复写分区。

> **仓库里有什么**：代码、文档、最终截图、`results/`（图表 + 预测模型）、`data/sample/`（3 天原始 CSV，离线单测用）、`data/geo/` 三个离线地理文件（省界、城市坐标）与 QA 日志。全量 `data/raw/`、`data/parquet/`、`data/airq.duckdb`（合计约 2.7 GB）与运行时台账 `data/lanxu_ops.sqlite3` **不进仓库**（体积大 / 可重建）；按 §2.1 的下载 → 构表 → 画像 → 落库顺序即可重建。`data/geo/` 的完整生成可运行 `python scripts/13_build_geo.py`。

## 2.1 全量数据已落盘（2026-12-12 实测）

按 12 年全量窗口跑过一次，数字直接可写进报告：

```powershell
python scripts/01_download.py --start 2014-05-13 --end 2026-12-11 --workers 8   # 4564 天成功，16 天 404、13 天源站只有 15~90 行
python scripts/02_build.py    --start 2014-05-13 --end 2026-12-11 --workers 8   # 4442 天分区，11.6 分钟
python scripts/03_profile.py                                                     # 391 城、4567 天、90.73% 有效
python scripts/09_trends.py                                                      # 十年趋势（duckdb 直扫 5.44 亿行）
```

| 指标 | 数值 |
|---|---|
| 时间跨度 | 2014-05-13 ~ 2026-12-11，**4567 天**（缺 29 天，源站断更） |
| 长表行数 | **543,714,004 行**（5.44 亿），构建约 78 万行/秒 |
| 城市 | 391 个（历年出现过的不同城市；16 个县/州中途退出） |
| 有效单元格 | 543,714,004 / 599,295,456 = **90.73%** |
| 磁盘 | parquet 0.62 GB + raw CSV.gz 0.56 GB |
| 全国 PM2.5 年均 | 2014 年 **54.7** → 2026 年 **26.7 μg/m³（−51.2%）**，中位数同趋势 |

两个值得写进报告的发现：

1. **2022 年起覆盖率明显下滑**：valid_ratio 从 2015–2021 的 97.8%–99.0% 降到 2022 的 90.7%、2024 的 81.5%、2025 的 80.0%。做跨年对比必须先控制样本（脚本里用"每年有效观测 ≥ 2000 个时段"过滤城市-年），否则趋势会被样本选择污染。
2. **区域收敛**：京津冀及周边 80.6 → 35.7、汾渭平原 56.8 → 33.7、长三角 56.1 → 29.9、成渝 54.1 → 29.6、珠三角 37.3 → 19.0 μg/m³。最脏的区域降得最多，但绝对值仍高于全国均值。

![全国十年趋势](results/figures/fig_trend_national.png)

![重点区域十年趋势](results/figures/fig_trend_regions.png)

## 3. 目录结构

```
china-air-quality-bigdata/
├─ config/settings.yaml       # 唯一配置源：数据源、路径、质量阈值、建模参数
├─ src/airq/
│   ├─ config.py              # 配置加载、日期解析、路径
│   ├─ download.py            # 并发下载 + 校验 + 断点续传 + manifest
│   ├─ parse.py               # CSV 解析、长表/宽表互转、分区读写
│   ├─ aqi.py                 # HJ 633—2012 的 IAQI 分段公式，用来反算 AQI 做自洽检验
│   ├─ quality.py             # 覆盖度、异常扫描、卡住序列、AQI 对账
│   ├─ impute.py              # 前值/插值/季节朴素/相关加权 kNN，掩蔽评估
│   ├─ features.py            # 滞后、滑动、日历、跨城特征
│   ├─ models.py              # LightGBM / HistGBR + 持续性基线
│   └─ did.py                 # 双重差分 + Bootstrap + 安慰剂检验
├─ scripts/01..13_*.py        # 一条命令对应一个步骤（含落库、建模、大屏地理预处理）
├─ docs/                      # 数据说明、指标口径、报告大纲、岚序设计（LANXU.md）、课程要求对照
├─ results/{tables,figures}/  # 报告直接引用的表和图
├─ web/                      # 岚序 dashboard（src → index.html）、旧版 ledger、离线资产
└─ tests/                     # pytest：解析、AQI 公式、DID、API、研判流程
```

## 3.5 Web 系统 · 岚序 Lanxu（当前主看板）

把分析能力包成服务，答辩时可以直接打开页面演示，而不是只放 PPT。当前 `web/index.html` 是 **岚序 · 全国空气质量值班台**：一张 NASA Blue Marble 东亚夜图上，叠着全国快照、超标城市、工单、值班动态，以及一条能走完的流程——**开始研判 → 校对研判简报 → 签发归档 → 研判台账 → 城市档案（年度走势 / 24h 实况 / 次日预测）**。完整设计、交互与口径见 **[docs/LANXU.md](docs/LANXU.md)**。

```powershell
python scripts/10_load_db.py      # 首次：parquet → duckdb（190 秒，1.57 GB）
python scripts/12_train_model.py   # 首次：训练 24h 预测模型（20 秒，0.9 MB）
python scripts/11_serve.py --port 8077   # http://127.0.0.1:8077 ，接口文档 /docs
```

打开 **<http://127.0.0.1:8077/>**（岚序）；`http://127.0.0.1:8077/?still=1` 跳过入场动画，便于截图；`http://127.0.0.1:8077/ledger.html` 为旧版巡检簿（见 §3.6）。

![岚序 · 全国空气质量值班台（1440×900）](docs/lanxu-desktop.png)

- **一个页面 + 同源本地流程 API**：单 HTML、内联 CSS 与原生 JS，无前端框架、无 bundler、无 CDN/第三方请求；地图、Inter + Noto Sans SC 字体、雾纹理全部在 `web/assets/` 本地，页面监测数据为 **2026-12-11** 的全国 334 城日均快照（由 `/api/map` 等抓取后内联），不混入不同日期的实时天气/逐时值。二阶段的研判、签发与台账写入本地 SQLite（`data/lanxu_ops.sqlite3`），刷新或重启后仍在；`POST /api/ops/reset` 可清空演示台账再开始。
- **信息架构**：左上「全国空气概览」（AQI 54.3 / 超标 16 城 / PM2.5 37.1 / 优良率 95.2%，30 日 sparkline、超标点阵、半圆刻度）＋左中「值班工单」＋左下「值班动态」＋下方「超标构成」（河南 6 / 新疆 5 / 其他 5）和「月度空气质量」（AQI / PM2.5 / 优良率三指标、限值线、tooltip）；地图上有 334 个可点城市、3 枚重点标记（石河子 141.4、北京 64.4、汕尾 12.1）、浓度场/省界两图层，右侧是六项 icon 轨。
- **能点、能查、能走完一次流程**：城市详情卡带碰撞避让；**地图可按住空白处或标记拖动**（118% 锚定构图、5 px 阈值、四向边界不露底，已打开的详情 1:1 跟随并在松手后重新避让，标记起拖不误点；双击/Home/「复位视图」/rail「总览」回中，方向键 48 px / Shift 96 px；松手带可封顶的衰减惯性，`prefers-reduced-motion` 与 `?still` 下无惯性；390 横向触摸滑动平移、纵向仍滚动页面）。**地图还可缩放 85%–200%**：右侧 `− 120% +` 控件按约 ±20% 的梯级步进并在两端禁用，滚轮以指针为焦点（单次封顶 1.22×）、Ctrl+滚轮由地图接管，触屏双指捏合以两指中点为焦点，双击或 `0`/Home 复位，`+ −` 键盘同样可用；缩放/平移后边界与详情持续重算、缩放控件显示当前百分比，重新打开详情或点「复位视图」仍以锚定石河子为准，rail 展开时控件自动让位。`/` 搜索 334 城；16 城超标预警、全国概览、数据与方法、研判简报、研判台账、城市档案均为原生 `<dialog>`（共 7 个）。点「开始研判」后，工单推进到 3/4、75%，概览 meta 变为「已研判 N 城」，值班动态置顶新记录，月度图基准切到 12 月——**只推进流程与状态，不改写监测数字**；每城只有一条研判记录，进行中切换城市会取消未完成进度。落定后按钮变为「研判完成 · 签发简报」：可修改 20–1200 字结论、从 5 条建议中至少选 1 条（默认 3 条），校验通过后「签发并归档」→ 4/4、100%、只读简报 + 下载 Markdown；台账跨刷新恢复，已签发再签发幂等。城市档案给出各城市实际可得年份的 AQI/PM2.5 年度柱（159 城 2014–2026 共 13 年、155 城 2015–2026 共 12 年，另有 18 城 6 年及陇南 11 年 / 漳州 10 年；柱数与手机轴标随 6–13 年自适应，可切指标、悬停/点击/键盘）、12-11 的 24h PM2.5 实况与 12-12 的 LGBM 次日逐时预测双栏（含模型指标与“不替代官方预警”声明）。
- **视觉与动效**：深墨绿夜色 + 暖色雾面玻璃卡片（骨白 / 琥珀 / 陶橙与低饱和等级色），1440×900 设计画布按 `--u` 缩放；入场、雾气、标记、图表与研判采用 Web Animations API + CSS transition，全部尊重 `prefers-reduced-motion`，桌面无滚动。≤820px 改为地图 + 单列卡片 + 底部 dock，390/768/360 均无横向溢出，详情卡变为地图内 sheet；新增的三个弹窗在手机上正文独立滚动、底部操作固定，年度图最多收成 7 个刻度（6 年及以下显示全部），24h 图纵向堆叠。地图拖拽使用 Pointer Events + 指针捕获，CSS 变量 `--mx/--my` 驱动 `.world`；缩放用 `--map-zoom` 与 `#zoomCtl`（85%–200%，118% 为 100% 基准）；惯性滑行走 rAF，普通复位走 480 ms CSS 落位，加速/捏合即时跟手。
- **数据口径**：AQI 为 334 城日均的算术平均（非官方加权）；超标为 AQI>100；12 月月均为 12-01～12-11 月初至今；7 个城市有 30 日区间明细，其余只显示快照日值；质量指标引用既有 `analysis/quality` 结果（AQI 自洽 100%、插值 RMSE 6.33、LightGBM 24h RMSE 26.64、DID −6.01 μg/m³）。城市档案的年度/逐时/预测直接来自既有分析接口：2026 年度仅 12 月月初至今；预测仅 PM2.5、仅次日 24h，标注为统计估计，不进入主看板 KPI 或超标名单。地图为 NASA Blue Marble（公有领域），省界与城市点由数据另绘。
- **可复跑构建**：`python scripts/ui/build_dashboard.py --api http://127.0.0.1:8077` 从本地 API 取数、去噪并内联为 `web/index.html`（约 478 KiB；构建脚本按 LF 口径报 473 KB，Windows 落盘含 CRLF 时 489,375 bytes）；`--offline` 复用 `web/src/data.snapshot.json`。源文件在 `web/src/`（`dashboard.template.html` / `.css` / `.js`），不是前端打包步骤。
- **QA**：`logs/ui-audit/` 下 9 个 Playwright 套件、**592 项断言全部通过**（桌面交互 135、移动 77、入场动效 36、详情避让 13、资产/截图 12、浓度场 15、二阶段流程 127、地图拖拽 84、地图缩放 93），另有后端 `tests/test_ops.py` 56 项、`tests/test_api.py` 16 项，共 72 项通过；最终 QA 日志（`logs/ui-audit/qa_*`）与代表性截图（`docs/lanxu-*.png`）随仓库保留，过程截图与浏览器缓存不入库。复跑命令见 [docs/LANXU.md §6](docs/LANXU.md)。
- **查询底座**：单文件 `data/airq.duckdb`，`obs`（5.44 亿行小时值）、`daily`（2344 万城市-日）、`coverage`（169 万）；按 `city,type,d` 排序，zonemap 裁剪后单城市 12 年序列 **40 ms** 返回。
- **接口**：`/api/meta`、`/api/cities`、`/api/series`、`/api/national`、`/api/ranking`、`/api/coverage`、`/api/hourly`、`/api/profile`、`/api/predict`、`POST /api/analysis/did`、`POST /api/analysis/yoy-did`、`/api/analysis/quality`，以及岚序使用的 `/api/map`、`/api/alerts`、`/api/timeline`、`/api/geo/china`、`/api/city/{city}`、`/api/stations`。二阶段新增 `GET /api/ops/state`、`POST /api/ops/orders/{city}/review`、`POST /api/ops/orders/{city}/issue`、`GET /api/ops/orders/{city}`、`POST /api/ops/reset`。完整说明见 [docs/API.md](docs/API.md)。
- **模型**：`scripts/12_train_model.py` 用最近两年（2024–2025）、260 城、404 万样本训练 24h PM2.5 模型并存到 `results/models/pm2.5_h24.joblib`（0.9 MB，20 秒）；回测 RMSE 30.5 vs 持续性 35.9（skill 0.15），接口加载后单次推理约 20 ms。
- **测试**：`tests/test_api.py` 用临时 duckdb 造数，覆盖路由、404、DID 已知效应复原、缺模型时 503（16 项）；`tests/test_ops.py` 用临时 SQLite 覆盖研判/签发幂等、校验、404/409/503、事件截断与 OpenAPI（56 项）。

<table>
<tr>
<td width="50%"><img src="docs/lanxu-detail.png" alt="岚序 · 石河子详情卡"><br><sub>点击石河子：详情卡自动避让、30 日区间与开始研判</sub></td>
<td width="50%"><img src="docs/lanxu-reviewed.png" alt="岚序 · 研判完成"><br><sub>研判完成：3/4、75%、已研判 1 城、动态置顶、12 月基准</sub></td>
</tr>
<tr>
<td><img src="docs/lanxu-mobile.png" alt="岚序 · 390px 手机端"><br><sub>390×844：地图 + 单列卡片 + 底部 dock，无横向溢出</sub></td>
<td><img src="docs/lanxu-mobile-detail.png" alt="岚序 · 手机端详情 sheet"><br><sub>手机端详情 sheet 与图层 chip 的让位</sub></td>
</tr>
</table>

<table>
<tr>
<td width="50%"><img src="docs/lanxu-brief-issued.png" alt="岚序 · 已签发的研判简报"><br><sub>签发后的只读研判简报：可下载 Markdown，结论与建议不可再改</sub></td>
<td width="50%"><img src="docs/lanxu-ledger.png" alt="岚序 · 研判台账"><br><sub>研判台账：待签发与已签发分开统计，跨刷新/重启保留</sub></td>
</tr>
<tr>
<td><img src="docs/lanxu-cityfile-forecast.png" alt="岚序 · 城市档案 24 小时与预测"><br><sub>城市档案：12-11 的 24h 实况与 12-12 的 LGBM 次日逐时预测分栏</sub></td>
<td><img src="docs/lanxu-mobile-brief.png" alt="岚序 · 手机端研判简报"><br><sub>390 手机端：简报正文独立滚动，底部签发按钮固定可达</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/lanxu-cityfile-13year.png" alt="岚序 · 北京 13 年城市档案"><br><sub>北京 13 年（2014–2026）：13 根柱、13 个刻度、均值与页脚随实际序列自适应</sub></td>
<td width="50%"><img src="docs/lanxu-mobile-cityfile-6year.png" alt="岚序 · 390 博尔塔拉 6 年城市档案"><br><sub>390 博尔塔拉 6 年（2021–2026）：六个刻度全部展示且不重叠</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/lanxu-pan.png" alt="岚序 · 拖拽地图后的复位视图"><br><sub>拖拽到边界：地图始终盖满视口，chip 行最左出现「复位视图」，提示已淡出；双击 / Home / 总览均回中</sub></td>
<td width="50%"><img src="docs/lanxu-mobile-pan.png" alt="岚序 · 390 手机横向拖动地图"><br><sub>390 横向触摸滑动：复位视图 / 浓度场 / 省界三枚同排，纵向仍滚动页面</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/lanxu-zoom.png" alt="岚序 · 120% 缩放视图"><br><sub>地图缩放：− 120% + 读数与「复位视图」；滚轮以指针为焦点、双指捏合，85%–200% 限位</sub></td>
<td width="50%"><img src="docs/lanxu-mobile-zoom.png" alt="岚序 · 390 双指捏合缩放"><br><sub>390 双指捏合到 157%：焦点稳定、三枚 chip 同排，纵向页面滚动不受影响</sub></td>
</tr>
</table>

更多截图（概览 / 预警 / 数据与方法 / rail 展开 / 待签简报 / 年度走势 / 13 年与 6 年对照 / 拖动后的详情避让 / 缩放视图 / 完整手机长页）在 `docs/lanxu-*.png`。

## 3.6 旧版页面存档（历史）

新旧两版共用同一后端，互不冲突；旧版入口仍可访问：

- **`web/ledger.html` · 监测站巡检记录簿**：旧版设计的单页看板，手写 SVG、零外部依赖，断网可演示；全国趋势 / 区域对比 / 单城年均 / 城市排名 / 逐年覆盖率 / 封控 DID / 单日小时曲线 / 未来 24h 预测，每张浓度图带国标限值线。`?demo=1` 会自动跑一次逐时、预测与判定；`&still=1` 关闭入场动画。设计说明见 [DESIGN.md](DESIGN.md)。入口在岚序的头像菜单、预警弹窗与数据与方法弹窗底部。
- **旧版 1920×1080 时空大屏**：代码已由岚序替换（`web/index.html` 现在是岚序），仅保留截图 `docs/screen-refined.png` / `docs/screen-mobile-refined.png`，以及 `docs/dashboard.png` / `docs/dashboard-mobile.png` 作为报告版本对照。其接口（`/api/city/{city}`、`/api/map`、`/api/timeline`、`/api/stations`、`/api/alerts`、`/api/ask`、`/api/reports`）仍在服务中，`/docs` 可交互调试。

旧版巡检簿桌面截图：

![旧版巡检簿 · 桌面](docs/dashboard.png)

旧版巡检簿 390px：

![旧版巡检簿 · 移动端](docs/dashboard-mobile.png)



## 4. 方法验证（2019-12-01 ~ 2020-03-31 季度）

（全量 12 年的规模与趋势见 §2.1；下面这些是方法层面的验证，用 2019-12-01 ~ 2020-03-31 这个季度跑）

- **数据规模**：122 天 → 1575 万行长表，构建速度约 83 万行/秒；单日解析 0.19 s。
- **数据提供方的 AQI 口径**：用 HJ 633 公式反算，**实时（1 小时）口径自洽率 100.00%**（8707 个城市-小时），24 小时滑动口径只有 63.50%。→ 说明源数据用的是实时 AQI，做日均 AQI 时不能直接拿它当 24 小时 AQI 用。
- **AQI 决定项**：PM10 占 61.3%、O₃ 占 26.7%、PM2.5 占 11.6%（冬春季样本）。
- **缺测插补**：随机掩蔽 10% 时，线性插值 RMSE 6.33、前值填充 10.23、季节朴素（前一日同时刻）38.74。**短缺口用插值就够，长缺口必须引入空间信息**。
- **未来 24 小时预测**：16 个特征（滞后 1/2/3/6/12/24、滑动均值、日历、全国"t−24h"均值——既无泄漏又与递归推理对齐），季度测试集 **skill = 0.12**（RMSE 26.6 vs 持续性基线 30.1；R² 0.197 —— 没有气象输入时这是诚实的水平）。
- **封控 DID**：武汉相对全国其余城市的净效应 **−6.01 μg/m³（95%CI [−7.36, −4.50]）**，但**安慰剂检验 p = 0.64（零分布 σ ≈ 14）**；把处理组换成湖北 13 城后净效应只有 −1.42（CI 含 0）。
- **同比 DID（YoY）**：用 2019 年同一窗口再扣一次趋势。春节对齐时基年同窗口 DID 就有 **−27.20**（2019 年节前武汉异常脏、节后回落），相减得 **+21.19（95%CI [+18.71, +23.13]）**，但**安慰剂 p = 0.32、且 0/6 个基年×对齐组合通过检验**：基年换成 2017/2018 后估计在 **−11.12 ~ +21.19** 之间摆动、符号翻转；再做一个"伪处理年份"（2019 vs 2018）也有 **+11.77**。→ 结论不是"封控没用"，而是**城市日度均值层面无法把"全国同步停工"与"气象"分开，单城 DID/YoY 识别不出特异性效应**；同法做 NO2（2020 DID −5.05、YoY +3.40、p=0.62）结论一致，且 2020 年对照城市 NO2 也降了 53%。这正是报告里值得展开的"识别边界 + 稳健性"讨论。

## 5. 常见坑（都踩过）

1. **`date` 列陷阱**：分区里的日期是 `20200123` 这种整数，直接 `pd.to_datetime` 会变成 1970 年（被当纳秒）。统一走 `parse.ts_of` 或向量化的 `format="%Y%m%d"`。
2. **文件名**：数据源用 `china_cities_YYYYMMDD.csv`（不是 `china_city`）。
3. **缺失不是随机的**：46 个县级市在 2014 年有数据、2019 年后消失；某些城市整日缺失（如 2026-12-11 寿光等 41 城无数据）。做城市对比前先看 `data/parquet/_coverage.csv`。
4. **不要全量读进内存**：全量 6 亿行，务必用 `read_long(..., start, end)` 限定窗口，或直接 duckdb 查 parquet。
5. **matplotlib 中文字体**：已配置 SimHei；上标 ³ 在 SimHei 里缺字形，图中用 mathtext `$\mu g/m^3$`。

## 6. 下一步（按性价比排序）

1. ~~同比 DID~~：已做（`08_did.py --base-year 2019 --sensitivity`，§4）；结论是**稳健性不足**——要在报告里写成识别边界，而不是继续调参凑显著。真正的升级是"分省封控强度 × 时间"的连续处理 DID，需要省级政策强度数据。
2. **站点级数据**（`china_sites_YYYYMMDD.csv`，约 1500 站）：有经纬度，空间插补可以做 IDW/克里金，且能测"封控期间城区站点 vs 郊区站点"的差异，比城市均值更有说服力。
3. ~~全量落库~~：已跑完（§2.1），并已灌成单文件 duckdb（1.57 GB，三张表，见 `docs/API.md`），所有分析可以一条 SQL。
4. **预测升级**：加上天气预报/气象再分析（温度、风速、边界层高度）通常是决定性的；纯历史序列的上限就在 skill≈0.2–0.3。
5. ~~交互看板~~：已重做为 **岚序 · 全国空气质量值班台**（真实地图 + 研判 → 简报 → 签发 → 台账 + 城市档案 + 完整交互，见 §3.5 与 [docs/LANXU.md](docs/LANXU.md)）；旧版巡检簿（`web/ledger.html`）与大屏截图作为历史版本保留。再往下是部署到公网（反向代理 + 只读口令 + 登录/角色/审计）、全城市 30 日明细缓存、城市档案扩展到更多污染物与预测区间、正式数据库与并发部署。

## 7. 致谢与合规

- 数据来源：quotsoft.net 公开镜像（原始表结构见 `docs/数据说明.md`），仅用于课程学习。
- 抓取遵守：单线程友好间隔、失败重试退避、不重复抓取。
