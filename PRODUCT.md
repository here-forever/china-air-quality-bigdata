# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

课程答辩的评委老师与同组同学，以及做数据工程练习的自学者。典型场景：浏览器投影或笔记本上打开一个地址，先看结论，再自己改城市/年份/指标复算；也可能用手机点开。

## Product Purpose

把 12 年、5.44 亿条中国城市小时空气质量数据收束成一个可直接阅读、也可追问的单页应用：十年趋势、区域分化、数据质量、封控 DID 因果分析、单日小时曲线与未来 24h 预测。

成功标准：访问者一分钟内看懂两个可引用的结论——"2014→2026 全国 PM2.5 均值降 51%"与"封控的因果效应在单城日度均值上不可识别"——并且能自己改参数验证。

## Positioning

不是又一张空气质量热力图，而是把数据工程质量本身做成论证：逐年覆盖率衰减、缺报的三种口径、同比 DID 的失效边界都显式展示，结论始终贴着证据走。

## Operating Context

- 课程大作业交付物：报告 PDF、代码、README、AI 使用声明，截止 2027-01-03。
- 现场演示/投屏为主，笔记本本地起 FastAPI 服务，页面完全离线（无 CDN、无外部字体请求）。
- 数据只读；每一次交互都对应一个可复算的后端查询。

## Capabilities and Constraints

- 七个功能区：全国趋势、城市月度序列、城市排名、逐年覆盖率、封控 DID（单年/同比）、单日小时曲线、24h 预测。
- DuckDB 单文件库 `data/airq.duckdb`（约 1.6 GB，543,714,004 条小时观测，391 城，4567 天）。
- 前端为原生 HTML/CSS/JS，零依赖、零构建步骤，由 FastAPI 静态挂载；必须离线可用。
- 需要适配窄屏（手机可读、可操作）。

## Evidence on Hand

- `data/airq.duckdb` 与 `airq/` Python 包（解析、建库、插补、预测、DID 的全部真实结果）。
- `results/figures/*.png`、`results/tables/*.csv`：报告里引用的图表与数字。
- `docs/报告大纲.md`、`docs/API.md`、`README.md`。

## Product Principles

1. 结论先行：每个视图先给一句可以直接引用的判断，再给证据。
2. 瑕疵不隐藏：覆盖率、缺报、失效的分析都明示，不美化。
3. 数字可追溯：任何结果都能改参数复算，口径写在旁边。
4. 离线、零依赖、一个人可维护。

## Accessibility & Inclusion

中文为主；键盘可达、焦点可见；正文对比度满足 WCAG AA；尊重 `prefers-reduced-motion`。
