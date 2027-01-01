# 实践报告源文件与重建说明

- **最终 PDF**：[实践报告-李嘉雨-202325330112.pdf](../../实践报告-李嘉雨-202325330112.pdf)（29 页；正文第 4—26 页，共 23 页；封面、摘要、目录、参考文献与附录另计）
- **可编辑 DOCX**：[实践报告-李嘉雨-202325330112.docx](../../实践报告-李嘉雨-202325330112.docx)
- 题目：《中国城市空气质量时空大数据分析——基于 5.44 亿条观测的建模、评估与“岚序”值班台》
- 封面：使用课程群文件封面模板，填入姓名 **李嘉雨**、学号 **202325330112**；日期 2027 年 1 月。

## 目录

| 文件 | 用途 |
|---|---|
| `build_report.py` | 版式框架（封面、摘要、双栏目录、页眉页脚、表格/图/提示框、样式）与第 1—6 章内容；运行入口 |
| `content_part4.py` | 第 7—9 章、参考文献、附录 A（复现步骤）、附录 B（AI 使用说明） |
| `prep_assets.py` | 将 `results/figures/` 与 `docs/lanxu-*.png` 压成报告用 JPEG，生成拼图与自绘管道图 `assets/fig_pipeline.jpg` |
| `headings.json` | 68 条目录条目的标题与层级（自动从正文收集） |
| `pages.json` | 标题 → 实际页码的映射，由一次预构建的 PDF 抽取得到，用于把目录页码写入 DOCX |
| `assets/` | 报告内嵌的 16 张图（JPEG）及生成中间文件 |

## 重建

环境：Windows + Python 3.13（Anaconda），依赖见根目录 `requirements.txt`（额外用到 `python-docx`、`PyMuPDF`、`matplotlib`）。

```powershell
# 1) 从 results/figures 与 docs/ 截图重建报告图（图片未变时可跳过）
python docs\report\prep_assets.py

# 2) 构建 DOCX（读取 pages.json 写入目录页码）
python docs\report\build_report.py

# 3) 转 PDF（可用 Word“另存为 PDF”，或用任意 LibreOffice/Office 转换器）
#    本次定稿通过编辑器导出；Word 的自动分页与 LibreOffice 可能略有差异。
```

重建后核对：

1. PDF 为 29 页（封面 1、摘要 2、目录 3、正文 4—26、参考文献 27、附录 A 27—28、附录 B 29）。
2. 目录 68 条均带页码，无“—”；且正文页脚“第 N 页 / 共 29 页”正确。
3. 章节起始页：第 1 章 4、第 2 章 5、第 3 章 7、第 4 章 11、第 5 章 13、第 6 章 15、第 7 章 18、第 8 章 21、第 9 章 26、参考文献 27、附录 A 27、附录 B 29。

若重新排版导致分页变化，可按下面步骤重新生成页码映射（需装有 PyMuPDF）：

1. 先临时移走 `pages.json`（或让目录页码为空）跑 `build_report.py`，转出预构建 PDF；
2. 按 `headings.json` 的顺序在 PDF 正文页（第 4 页起）做去空白匹配，写入 `pages.json`；
3. 重新 `build_report.py` 并转 PDF；核对目录数字与页脚。

## 数据与统计口径

- 数据快照固定为 **2026-12-11**；全量 4,596 个有效日分区（5.44 亿行长表）；城市口径 334（当前快照）/ 391（历史曾出现）。
- 报告中的所有绩效数字与 `results/tables/`、`web/src/data.snapshot.json` 及 QA 日志一致；关键值：AQI 均值 54.3、超标 16 城、PM2.5 均值 37.1 µg/m³、优良率 95.2%；9 套前端 QA **592** 项、后端 pytest **72** 项全部通过。
- 报告是作者在 AI 编程助手参与下完成的课程实践成果；具体环节与估计比例见报告**附录 B**，提交前请作者本人核对、确认并手签。

## 修改内容的小提示

- 文字改动：直接编辑 `build_report.py`（ch1—6）或 `content_part4.py`（ch7—9 与附录）。
- 改一页、缩一页：正文样式集中在 `build_report.py` 的 `setup_styles`（10.0 pt / 行距 1.16）；图宽度在 `r.fig(..., width=...)`；`h1_special(fresh=False)` 表示不另起页。
- 报告没有自动 Word 域目录：目录页码来自 `pages.json`，改动正文后必须重跑两遍构建。
